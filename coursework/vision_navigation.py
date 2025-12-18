# -*- coding: utf-8 -*-
from __future__ import print_function

import argparse
import time
import threading
import numpy as np
import random
from .robot import bgr_frame, make_proxy, read_sonar, robot_host, robot_port

# ================= 配置部分 =================
# 画面设置
WINDOW_SCALE = 2.0  # 放大倍数

# 运动参数 (低步频模式)
WALK_FREQUENCY = 0.6  # 步频
SPEED_FORWARD = 0.07  # 前进速度
SPEED_CRAWL = 0.02  # 蠕动速度
SPEED_BACKWARD = -0.06  # 倒车速度
MAX_TURN_SPEED = 0.20  # 转向限制（可根据需要调低到 0.15 以更稳）
ARM_PROTECT_DIST = 0.55  # 手臂收缩触发距离 (米)

RANDOM_TURN_MIN_RATIO = 3  # 最小转向强度（占 MAX_TURN_SPEED 的比例）
RANDOM_TURN_MAX_RATIO = 5  # 最大转向强度（可略超 MAX_TURN_SPEED）

# 避障与死锁
SAFE_DIST = 0.6
CRITICAL_DIST = 0.35
STUCK_LIMIT = 40

# --- 动作流程与停顿参数 ---
# [关键参数] 动作切换时的通用缓冲停顿 (约0.5秒)
ACTION_SWITCH_PAUSE = 20

BACKUP_DURATION = 40  # 后退持续帧数
POST_BACKUP_WAIT = 10  # 后退后的停顿
RANDOM_TURN_DURATION = 10  # 随机转向持续帧数
RECOVERY_PAUSE = 20  # 随机转向/大动作后的休息帧数

POST_TURN_PAUSE = 15  # 原地转向微调后的休息帧数

# 力场参数
HESITATION_FRAMES = 5
WEIGHT_VISION = 1.0
WEIGHT_SONAR = 1.2
SMOOTH_FACTOR_VX = 0.15  # 线速度平滑系数（原 SMOOTH_FACTOR）
SMOOTH_FACTOR_VW = 0.10  # 角速度用更强的平滑，减少抖动

# 额外平滑/限幅参数，针对左右晃动问题
MAX_DELTA_VW = 0.05  # 单次循环允许的最大角速度变化（限制突变）
TURN_DEADBAND = 0.05  # 小幅度角速度死区（避免微抖）
VIS_HYSTERESIS = 0.12  # 视觉方向切换滞回（避免左右来回切换）
VIS_AVG_ALPHA = 0.35  # 视觉信号 EMA 参数（越小越平滑）
SONAR_AVG_ALPHA = 0.25  # 声纳信号 EMA 参数

# 颜色阈值 (HSV) - 红色 (目标)
COLOR_RED_L1 = np.array([0, 100, 100])
COLOR_RED_H1 = np.array([10, 255, 255])
COLOR_RED_L2 = np.array([170, 100, 100])
COLOR_RED_H2 = np.array([180, 255, 255])


class VisionThread(threading.Thread):
    def __init__(self, ip, port, mapper_instance):
        threading.Thread.__init__(self)
        self.ip = ip
        self.port = port
        self.mapper = mapper_instance
        self.running = True
        self.subscriber_id = None
        self.fps = 0.0

    def run(self):
        import cv2

        print("[Vision] Connecting to Camera...")
        try:
            cam_proxy = make_proxy("ALVideoDevice", self.ip, self.port)
            # 订阅: Top Camera (0), 320x240 (1), BGR (13), 30fps
            self.subscriber_id = cam_proxy.subscribeCamera("NV_Final_Display", 0, 1, 13, 30)
        except Exception as e:
            print("[Vision] Camera Error:", e)
            self.running = False
            return

        try:
            print("[Vision] Connected. Showing Image...")
            last_time = time.time()
            frame_count = 0

            # 启动 OpenCV 窗口线程（提高子线程显示稳定性）
            try:
                cv2.startWindowThread()
            except Exception:
                pass
            cv2.namedWindow("NAO Robot View", cv2.WINDOW_NORMAL)

            while self.running:
                # 1. 获取图像
                nao_image = cam_proxy.getImageRemote(self.subscriber_id)
                if nao_image is None:
                    time.sleep(0.01)
                    continue

                try:
                    frame = bgr_frame(nao_image)
                    img_h, img_w = frame.shape[:2]
                except (TypeError, ValueError, IndexError):
                    time.sleep(0.01)
                    continue


                # 计算FPS
                frame_count += 1
                if time.time() - last_time > 1.0:
                    self.fps = frame_count / (time.time() - last_time)
                    frame_count = 0
                    last_time = time.time()

                # 3. 视觉处理（兼容 NAO 返回 RGB 或 BGR）
                try:
                    hsv_bgr = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
                    mask_bgr = cv2.inRange(hsv_bgr, COLOR_RED_L1, COLOR_RED_H1) + cv2.inRange(hsv_bgr, COLOR_RED_L2,
                                                                                              COLOR_RED_H2)
                    count_bgr = cv2.countNonZero(mask_bgr)

                    frame_rgb = frame[:, :, ::-1].copy()
                    hsv_rgb = cv2.cvtColor(frame_rgb, cv2.COLOR_RGB2HSV)
                    mask_rgb = cv2.inRange(hsv_rgb, COLOR_RED_L1, COLOR_RED_H1) + cv2.inRange(hsv_rgb, COLOR_RED_L2,
                                                                                              COLOR_RED_H2)
                    count_rgb = cv2.countNonZero(mask_rgb)

                    if count_rgb > count_bgr:
                        mask_red = mask_rgb
                        used_color_order = "RGB"
                    else:
                        mask_red = mask_bgr
                        used_color_order = "BGR"
                except Exception as e:
                    mask_red = np.zeros((img_h, img_w), dtype=np.uint8)
                    used_color_order = "ERROR"

                # 开闭操作净化
                mask_red = cv2.erode(mask_red, None, iterations=1)
                mask_red = cv2.dilate(mask_red, None, iterations=2)

                vis_force = 0.0
                detected_obj = None

                cnts = cv2.findContours(mask_red.copy(), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                cnts = cnts[0] if len(cnts) == 2 else cnts[1]

                if len(cnts) > 0:
                    c = max(cnts, key=cv2.contourArea)
                    if cv2.contourArea(c) > 300:
                        M = cv2.moments(c)
                        if M["m00"] != 0:
                            cx = int(M["m10"] / M["m00"])
                            vis_force = -1.0 * (float(cx - img_w / 2) / (img_w / 2))
                            detected_obj = ("TARGET (RED)", (0, 0, 255), cv2.boundingRect(c))

                # 更新给主逻辑的视觉力（立即写入，主循环会做 EMA）
                self.mapper.vision_force = vis_force

                # 4. 画面绘制 (放大显示)
                big_frame = cv2.resize(frame, (0, 0), fx=WINDOW_SCALE, fy=WINDOW_SCALE)

                cx_big = int(img_w * WINDOW_SCALE / 2)
                cy_big = int(img_h * WINDOW_SCALE / 2)
                cv2.line(big_frame, (cx_big, 0), (cx_big, int(img_h * WINDOW_SCALE)), (100, 100, 100), 1)
                cv2.line(big_frame, (cx_big - 20, cy_big), (cx_big + 20, cy_big), (100, 100, 100), 1)

                if detected_obj:
                    text, color, rect = detected_obj
                    x, y, w, h = rect
                    bx, by, bw, bh = int(x * WINDOW_SCALE), int(y * WINDOW_SCALE), int(w * WINDOW_SCALE), int(
                        h * WINDOW_SCALE)
                    cv2.rectangle(big_frame, (bx, by), (bx + bw, by + bh), color, 2)
                    cv2.putText(big_frame, text, (bx, by - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)

                status = self.mapper.robot_status
                if "RECOVERING" in status:
                    cv2.putText(big_frame, "!!! BACKING UP !!!", (50, 150), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 255), 3)
                elif "SWITCH" in status:
                    cv2.putText(big_frame, "| PAUSE |", (50, 150), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (255, 255, 255), 3)
                elif "WAIT" in status:
                    cv2.putText(big_frame, "... WAITING ...", (50, 150), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255, 100, 0), 3)
                elif "Random Turn" in status:
                    cv2.putText(big_frame, "<?> RANDOM TURN <?>", (50, 150), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 255, 255),
                                2)
                elif "Resting" in status:
                    cv2.putText(big_frame, "... Stabilizing ...", (50, 150), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 0),
                                2)

                cv2.putText(big_frame, "Status: %s" % status, (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
                cv2.putText(big_frame, "FPS: %.1f" % self.fps, (int(img_w * WINDOW_SCALE) - 120, 30),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
                cv2.putText(big_frame, "ColorOrder: %s" % used_color_order, (20, 70), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                            (200, 200, 200), 1)

                if self.mapper.arms_tight_mode:
                    cv2.putText(big_frame, "ARMS: TIGHT (Safe)", (20, int(img_h * WINDOW_SCALE) - 20),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 165, 255), 2)
                else:
                    cv2.putText(big_frame, "ARMS: SWING", (20, int(img_h * WINDOW_SCALE) - 20), cv2.FONT_HERSHEY_SIMPLEX,
                                0.7, (200, 200, 200), 1)

                cv2.imshow("NAO Robot View", big_frame)
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    self.running = False
        finally:
            self.running = False
            try:
                cam_proxy.unsubscribe(self.subscriber_id)
            finally:
                cv2.destroyAllWindows()


class NaoMapper:
    def __init__(self, ip, port):
        self.ip = ip
        self.port = port
        self.motion = make_proxy("ALMotion", ip, port)
        self.memory = make_proxy("ALMemory", ip, port)
        self.sonar = make_proxy("ALSonar", ip, port)

        self.vision_force = 0.0
        self.robot_status = "Init"
        self.stuck_counter = 0

        # EMA 缓存（用于平滑视觉与声纳）
        self.vis_force_ema = 0.0
        self.sonar_force_ema = 0.0

        # --- 计时器 ---
        self.switch_pause_timer = 0
        self.pending_backup = False

        self.backup_timer = 0
        self.post_backup_pause_timer = 0
        self.random_turn_timer = 0
        self.recovery_pause_timer = 0
        self.hesitation_timer = 0

        # 运动状态
        self.last_vx = 0.0
        self.last_vw = 0.0
        self.was_turning_in_place = False
        self.turn_direction = 0

        self.arms_tight_mode = False
        self.last_arm_state = None

        # 视觉方向滞回（避免快速反向）
        self.last_vis_dir = 0

    def start_hardware(self):
        self.motion.wakeUp()
        self.sonar.subscribe("NaoMapper")
        self.motion.setStiffnesses("Body", 1.0)
        self.motion.setAngles(["LShoulderPitch", "RShoulderPitch"], [1.5, 1.5], 0.2)
        self.motion.setAngles(["LShoulderRoll", "RShoulderRoll"], [0.0, 0.0], 0.2)
        # 让头回到中间
        self.motion.setAngles(["HeadYaw", "HeadPitch"], [0.0, 0.0], 0.2)

    def stop_hardware(self):
        self.motion.stopMove()
        self.sonar.unsubscribe("NaoMapper")
        self.motion.rest()

    def run_logic(self):
        print("Starting Intelligent Navigation...")
        print("Press 'q' in the VIDEO window to stop.")

        vision_thread = VisionThread(self.ip, self.port, self)
        vision_thread.daemon = True
        vision_thread.start()

        move_config = [["Frequency", WALK_FREQUENCY]]

        try:
            while vision_thread.running:
                start_time = time.time()

                # 1. 传感器获取
                l, r = read_sonar(self.memory)
                l, r = l or 0.0, r or 0.0
                min_sonar = min(l, r)

                # 先取当前视觉原始值（VisionThread 写入）
                vis_raw = self.vision_force

                # EMA 平滑视觉信息，降低突变导致的方向翻转
                self.vis_force_ema = VIS_AVG_ALPHA * vis_raw + (1.0 - VIS_AVG_ALPHA) * self.vis_force_ema
                # 对声纳我们以 min_sonar 计算方向强度，映射到 -1..1
                sonar_strength = 0.0
                if min_sonar < SAFE_DIST:
                    strength = (SAFE_DIST - min_sonar) / SAFE_DIST
                    sonar_strength = strength if l >= r else -strength
                self.sonar_force_ema = SONAR_AVG_ALPHA * sonar_strength + (1.0 - SONAR_AVG_ALPHA) * self.sonar_force_ema

                # 使用 EMA 值作为最终输入
                vis_force = self.vis_force_ema
                sonar_force = self.sonar_force_ema

                # 2. 手臂安全逻辑
                is_in_emergency = (
                        self.backup_timer > 0 or
                        self.post_backup_pause_timer > 0 or
                        self.random_turn_timer > 0 or
                        self.switch_pause_timer > 0
                )

                should_swing = True
                if min_sonar < ARM_PROTECT_DIST or is_in_emergency:
                    should_swing = False
                    self.arms_tight_mode = True
                else:
                    self.arms_tight_mode = False

                if should_swing != self.last_arm_state:
                    self.motion.setWalkArmsEnabled(should_swing, should_swing)
                    self.last_arm_state = should_swing
                if not should_swing:
                    self.motion.setAngles(["LShoulderRoll", "RShoulderRoll"], [0.1, -0.1], 0.2)

                # 3. 导航状态机
                target_vx, target_vw = 0.0, 0.0
                is_turning_in_place = False

                # 优先级 0: 切换缓冲
                if self.switch_pause_timer > 0:
                    self.switch_pause_timer -= 1
                    self.robot_status = "SWITCH PAUSE (%d)" % self.switch_pause_timer
                    target_vx, target_vw = 0.0, 0.0
                    if self.switch_pause_timer == 0 and self.pending_backup:
                        self.backup_timer = BACKUP_DURATION
                        self.pending_backup = False
                        print(">> Pause done. Executing BACKUP.")

                elif self.backup_timer > 0:
                    self.backup_timer -= 1
                    self.robot_status = "RECOVERING (%d)" % self.backup_timer
                    target_vx = SPEED_BACKWARD
                    target_vw = 0.0
                    self.stuck_counter = 0
                    if self.backup_timer == 0:
                        self.post_backup_pause_timer = POST_BACKUP_WAIT
                        print(">> Backing done. Pause...")

                elif self.post_backup_pause_timer > 0:
                    self.post_backup_pause_timer -= 1
                    self.robot_status = "WAIT (%d)" % self.post_backup_pause_timer
                    target_vx, target_vw = 0.0, 0.0
                    if self.post_backup_pause_timer == 0:
                        self.random_turn_timer = RANDOM_TURN_DURATION
                        self.turn_direction = random.choice([-1, 1, -1, 1, -1])
                        print(">> Wait done. Start Random Turn.")

                elif self.random_turn_timer > 0:
                    self.random_turn_timer -= 1
                    self.robot_status = "Random Turn (%d)" % self.random_turn_timer
                    target_vx = 0.0

                    # 🎲 更大的随机方向与幅度
                    rand_ratio = random.uniform(RANDOM_TURN_MIN_RATIO, RANDOM_TURN_MAX_RATIO)
                    target_vw = self.turn_direction * MAX_TURN_SPEED * rand_ratio
                    if self.random_turn_timer == 0:
                        self.recovery_pause_timer = RECOVERY_PAUSE
                        print(">> Turn done. Resting...")

                elif self.recovery_pause_timer > 0:
                    self.recovery_pause_timer -= 1
                    self.robot_status = "Resting..."
                    target_vx, target_vw = 0.0, 0.0
                    self.last_vx, self.last_vw = 0.0, 0.0

                elif self.hesitation_timer > 0:
                    self.hesitation_timer -= 1
                    self.robot_status = "Hesitating..."
                    target_vx, target_vw = 0.0, 0.0

                else:
                    raw_vw = (vis_force * WEIGHT_VISION) + (sonar_force * WEIGHT_SONAR)
                    # 视觉方向滞回逻辑：仅在视觉力超过阈值时改变 last_vis_dir
                    cur_vis_dir = 0
                    if abs(vis_force) > VIS_HYSTERESIS:
                        cur_vis_dir = -1 if vis_force < 0 else 1
                    # 如果视觉方向发生大幅变化且刚好和上一方向相反，则降低目标角速度，避免来回摆动
                    sign_flip = (self.last_vis_dir != 0 and cur_vis_dir != 0 and cur_vis_dir != self.last_vis_dir)
                    self.last_vis_dir = cur_vis_dir if cur_vis_dir != 0 else self.last_vis_dir

                    if min_sonar < CRITICAL_DIST:
                        self.stuck_counter += 1
                    else:
                        self.stuck_counter = max(0, self.stuck_counter - 1)

                    if self.stuck_counter > STUCK_LIMIT:
                        print(">> Stuck detected! Preparing to backup...")
                        self.switch_pause_timer = ACTION_SWITCH_PAUSE
                        self.pending_backup = True
                        self.stuck_counter = 0
                    else:
                        if (vis_force * sonar_force < -0.01) and (abs(vis_force) > 0.2):
                            self.robot_status = "Conflict!"
                            self.hesitation_timer = HESITATION_FRAMES
                        else:
                            target_vw = max(-MAX_TURN_SPEED, min(MAX_TURN_SPEED, raw_vw))
                            target_vx = SPEED_FORWARD

                            if min_sonar < CRITICAL_DIST:
                                target_vx = 0.0
                                is_turning_in_place = True
                                self.robot_status = "Turning in Place"
                                if abs(target_vw) < 0.2:
                                    target_vw = MAX_TURN_SPEED if target_vw >= 0 else -MAX_TURN_SPEED
                            elif abs(target_vw) > 0.2:
                                target_vx = SPEED_CRAWL

                            # 如果检测到视觉方向快速翻转，衰减目标角速度
                            if sign_flip:
                                target_vw *= 0.55

                # 从前进切换到原地转向时先停顿
                if not self.was_turning_in_place and is_turning_in_place and self.last_vx > 0.01:
                    print(">> Switching to Turn-in-Place. Pausing first.")
                    self.switch_pause_timer = ACTION_SWITCH_PAUSE
                    target_vx, target_vw = 0.0, 0.0

                # 从原地转向切换到前进 -> 休息
                if self.was_turning_in_place and not is_turning_in_place and target_vx > 0:
                    self.recovery_pause_timer = POST_TURN_PAUSE
                    target_vx, target_vw = 0.0, 0.0

                self.was_turning_in_place = is_turning_in_place

                # 4. 执行移动（平滑与限幅）
                if self.recovery_pause_timer > 0 or self.post_backup_pause_timer > 0 or self.switch_pause_timer > 0:
                    final_vx, final_vw = 0.0, 0.0
                else:
                    is_emergency = (self.backup_timer > 0 or self.random_turn_timer > 0)
                    alpha_vx = 0.5 if is_emergency else SMOOTH_FACTOR_VX
                    alpha_vw = 0.5 if is_emergency else SMOOTH_FACTOR_VW

                    # 线速度平滑（EMA-like）
                    final_vx = self.last_vx * (1 - alpha_vx) + target_vx * alpha_vx

                    # 角速度：先做目标/上一值的差值限制，再做平滑
                    desired_delta_vw = target_vw - self.last_vw
                    # 限制单步变化
                    if desired_delta_vw > MAX_DELTA_VW:
                        desired_delta_vw = MAX_DELTA_VW
                    elif desired_delta_vw < -MAX_DELTA_VW:
                        desired_delta_vw = -MAX_DELTA_VW
                    pre_vw = self.last_vw + desired_delta_vw
                    # 再做平滑
                    final_vw = self.last_vw * (1 - alpha_vw) + pre_vw * alpha_vw

                # 应用死区，避免非常小的角速度引起微抖
                if abs(final_vw) < TURN_DEADBAND:
                    final_vw = 0

                # 清理非常小的线速度
                if abs(final_vx) < 0.01:
                    final_vx = 0.0
                if abs(final_vw) < 0.05:
                    final_vw = 0.0

                # 更新历史
                self.last_vx, self.last_vw = final_vx, final_vw

                # 发给运动模块
                if final_vx != 0 or final_vw != 0:
                    self.motion.move(final_vx, 0, final_vw, move_config)
                else:
                    self.motion.move(0, 0, 0)

                elapsed = time.time() - start_time
                if elapsed < 0.1: time.sleep(0.1 - elapsed)

        except KeyboardInterrupt:
            print("Stopping...")
        finally:
            vision_thread.running = False
            try:
                self.stop_hardware()
            finally:
                vision_thread.join(timeout=3.0)


def main():
    parser = argparse.ArgumentParser(description="NAO sonar and camera navigation")
    parser.parse_args()
    nao = NaoMapper(robot_host(), robot_port())
    nao.start_hardware()
    nao.run_logic()


if __name__ == "__main__":
    main()
