# -*- coding: utf-8 -*-
from __future__ import print_function

import argparse
from collections import deque
from contextlib import contextmanager
import math
import sys
import threading
import time

from .robot import make_proxy, robot_host, robot_port


SOUND_EVENT = "ALSoundLocalization/SoundLocated"
clock = getattr(time, "monotonic", time.time)


def angle_difference(target, reference):
    return (target - reference + math.pi) % (2 * math.pi) - math.pi


class CallerDirection(object):
    """Associate fresh NAOqi sound directions with the microphone utterance."""

    def __init__(self, memory, motion):
        self.memory = memory
        self.motion = motion
        self.samples = deque(maxlen=128)
        self.lock = threading.Lock()
        try:
            self.previous_stamp = tuple(self.memory.getData(SOUND_EVENT)[0])
        except (RuntimeError, TypeError, IndexError):
            self.previous_stamp = None

    def record(self, event, received_at):
        _, angles = event[:2]
        azimuth, confidence = float(angles[0]), float(angles[2])
        if not -math.pi <= azimuth <= math.pi or not 0.55 <= confidence <= 1.0:
            return
        if len(event) >= 4 and len(event[3]) >= 6:
            head_yaw = float(event[3][5])
        else:
            head_yaw = float(self.motion.getAngles("HeadYaw", True)[0])
        robot_yaw = float(self.motion.getRobotPosition(True)[2])
        if math.isnan(head_yaw) or math.isinf(head_yaw) or math.isnan(robot_yaw) or math.isinf(robot_yaw):
            return
        heading = angle_difference(robot_yaw + head_yaw + azimuth, 0.0)
        with self.lock:
            self.samples.append((confidence, received_at, heading))

    def poll(self, stopped):
        while not stopped.is_set():
            try:
                event = self.memory.getData(SOUND_EVENT)
                stamp = tuple(event[0])
                if stamp != self.previous_stamp:
                    self.previous_stamp = stamp
                    self.record(event, clock())
            except (RuntimeError, TypeError, ValueError, IndexError):
                pass
            stopped.wait(0.05)

    def heading_between(self, start, end):
        # The name is at the start of the utterance. Ignore later sounds while speech is transcribed.
        with self.lock:
            candidates = [sample for sample in self.samples
                          if start - 0.12 <= sample[1] <= min(end, start + 1.25)]
        return max(candidates)[2] if candidates else None


@contextmanager
def caller_direction():
    try:
        locator = CallerDirection(make_proxy("ALMemory"), make_proxy("ALMotion"))
        service = make_proxy("ALSoundLocalization")
        service.subscribe("CourseworkCaller")
    except RuntimeError:
        print("Sound localization is unavailable. Wake words can still stop the robot.")
        yield None
        return
    stopped = threading.Event()
    worker = threading.Thread(target=locator.poll, args=(stopped,))
    worker.daemon = True
    worker.start()
    try:
        yield locator
    finally:
        stopped.set()
        worker.join(timeout=1.0)
        service.unsubscribe("CourseworkCaller")


class DistanceSoundTracker:
    def __init__(self, ip, port=9559):
        self.ip = ip
        self.port = port

        try:
            self.memory = make_proxy("ALMemory", ip, port)
            self.ssl = make_proxy("ALSoundLocalization", ip, port)
            self.tts = make_proxy("ALTextToSpeech", ip, port)
            self.motion = make_proxy("ALMotion", ip, port)
        except Exception as e:
            print("连接错误: %s" % e)
            sys.exit(1)

        try:
            self.tts.setLanguage("Chinese")
        except:
            pass

        # 稍微调低灵敏度
        self.sensitivity = 0.5
        self.ssl.setParameter("Sensitivity", self.sensitivity)

        self.confidence_threshold = 0.55

        # 定义能量的基准线 (需要根据实际环境调试)
        # 假设：Energy > 2.0 是贴脸拍手，Energy < 0.6 是远处声音
        self.energy_threshold_near = 1.5
        self.energy_threshold_mid = 0.6
        # 低于此值忽略（抗噪）
        self.energy_noise_floor = 0.3

    def start(self):
        print("[INFO] 初始化...")
        self.motion.setStiffnesses("Head", 0.7)
        self.motion.setAngles(["HeadYaw", "HeadPitch"], [0.0, 0.0], 0.2)
        self.ssl.subscribe("Distance_Module")

        print("[INFO] 监听中... (带距离估算)")

        try:
            while True:
                data = self.memory.getData(SOUND_EVENT)

                if data and len(data) > 1:
                    sound_info = data[1]
                    azimuth_rad = sound_info[0]
                    confidence = sound_info[2]
                    energy = sound_info[3]  # 重点关注这个能量值

                    if confidence > self.confidence_threshold and energy > self.energy_noise_floor:
                        # 1. 计算方向
                        degree = math.degrees(azimuth_rad)
                        direction_str = self.get_direction(degree)

                        # 2. 估算距离 (基于能量)
                        distance_str = self.estimate_distance(energy)

                        # 3. 组合结果
                        result_text = "%s的%s" % (distance_str, direction_str)

                        print(">>> 捕捉: %s | Energy: %.2f | Conf: %.2f" % (result_text, energy, confidence))

                        self.tts.say(result_text)
                        time.sleep(1.5)

                time.sleep(0.1)

        except KeyboardInterrupt:
            print("\n[INFO] 退出...")
        finally:
            self.stop()

    def estimate_distance(self, energy):
        """
        根据声音能量反推大概距离
        注意：这假设声源音量是恒定的（比如标准的拍手声）
        """
        if energy >= self.energy_threshold_near:
            return "很近"  # Very Close
        elif energy >= self.energy_threshold_mid:
            return "不远"  # Medium
        else:
            return "很远"  # Far

    def get_direction(self, degree):
        if -22.5 <= degree < 22.5:
            return "正前方"
        elif 67.5 <= degree < 112.5:
            return "左边"
        elif -112.5 <= degree < -67.5:
            return "右边"
        elif degree >= 157.5 or degree < -157.5:
            return "后边"
        elif 22.5 <= degree < 67.5:
            return "左前方"
        elif 112.5 <= degree < 157.5:
            return "左后方"
        elif -67.5 <= degree < -22.5:
            return "右前方"
        elif -157.5 <= degree < -112.5:
            return "右后方"
        else:
            return "方向未知"

    def stop(self):
        try:
            self.ssl.unsubscribe("Distance_Module")
        except:
            pass
        self.motion.setStiffnesses("Head", 0.0)


class SoundTracker:
    def __init__(self, ip, port=9559):
        self.ip = ip
        self.port = port

        # 初始化代理
        try:
            self.memory = make_proxy("ALMemory", ip, port)
            self.motion = make_proxy("ALMotion", ip, port)
            self.ssl = make_proxy("ALSoundLocalization", ip, port)
            self.leds = make_proxy("ALLeds", ip, port)
            self.tts = make_proxy("ALTextToSpeech", ip, port)
        except Exception as e:
            print("连接错误: %s" % e)
            sys.exit(1)

        # 阈值设置
        self.confidence_threshold = 0.5  # 置信度 (0-1)，越高越准，但也越难触发
        self.sensitivity = 0.9  # 麦克风灵敏度 (0-1)

    def start_tracking(self):
        print("[INFO] 初始化...")

        # 1. 设置刚度 (让马达通电)
        self.motion.setStiffnesses("Head", 1.0)
        # 让头回到中间
        self.motion.setAngles(["HeadYaw", "HeadPitch"], [0.0, 0.0], 0.2)

        # 2. 配置声源定位参数
        self.ssl.setParameter("Sensitivity", self.sensitivity)
        self.ssl.subscribe("SoundTracker_Module")

        print("[INFO] 开始监听... (按 Ctrl+C 退出)")
        print("[INFO] 请在机器人周围拍手或说话")

        try:
            while True:
                # 3. 从 ALMemory 读取最新的定位数据
                # 数据键: "ALSoundLocalization/SoundLocated"
                data = self.memory.getData(SOUND_EVENT)

                """
                data 的结构通常如下:
                [
                  timestamp,   # 时间戳
                  [ azimuth, elevation, confidence, energy ],  # 核心数据
                  ...          # 可能有后续数据（旧版兼容）
                ]
                """

                if data and len(data) > 1:
                    sound_info = data[1]
                    azimuth = sound_info[0]  # 水平角度 (弧度): 正=左, 负=右
                    elevation = sound_info[1]  # 垂直角度 (弧度): 正=下, 负=上 (注意Nao的坐标系)
                    confidence = sound_info[2]  # 置信度
                    energy = sound_info[3]  # 能量

                    # 4. 过滤噪音
                    if confidence > self.confidence_threshold:
                        print("检测到声源! Azimuth: %.2f, Conf: %.2f" % (azimuth, confidence))

                        # 5. 执行动作：转头看向声源
                        # 使用 setAngles (非阻塞) 或 angleInterpolationWithSpeed (阻塞)
                        # 注意：Nao 转头有极限 (约 +/- 2.08 弧度)

                        # 简单限制一下角度，防止报错
                        target_yaw = azimuth
                        target_pitch = elevation

                        # 动作执行 (速度设为 0.2，太快会产生电机噪音干扰识别)
                        self.motion.setAngles("HeadYaw", target_yaw, 0.2)
                        self.motion.setAngles("HeadPitch", target_pitch, 0.15)

                        # 视觉反馈：让眼睛闪一下
                        self.leds.fadeRGB("FaceLeds", 0x0000FF, 0.1)  # 蓝色

                        # 为了避免机器人自己的电机声被当成声源，稍微停顿一下
                        time.sleep(1.0)
                        self.leds.fadeRGB("FaceLeds", 0xFFFFFF, 0.5)  # 变回白色

                time.sleep(0.1)  # 循环间隔，避免 CPU 占用过高

        except KeyboardInterrupt:
            print("\n[INFO] 停止中...")
        finally:
            self.stop_tracking()

    def stop_tracking(self):
        # 取消订阅
        try:
            self.ssl.unsubscribe("SoundTracker_Module")
        except:
            pass

        # 放松电机，防止过热
        self.motion.setStiffnesses("Head", 0.0)
        print("[INFO] 程序已退出")


def main():
    parser = argparse.ArgumentParser(description="NAO sound localization")
    parser.add_argument("mode", choices=("direction", "tracking"))
    args = parser.parse_args()
    if args.mode == "direction":
        DistanceSoundTracker(robot_host(), robot_port()).start()
    else:
        SoundTracker(robot_host(), robot_port()).start_tracking()


if __name__ == "__main__":
    main()
