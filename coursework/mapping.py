# -*- coding: utf-8 -*-
from __future__ import print_function

import argparse
import sys
import time
import math
import numpy as np
from .robot import make_proxy, read_sonar, robot_host, robot_port

# ================= 配置部分 =================
# --- 地图设置 ---
MAP_SIZE = 100  # 100x100 网格
RESOLUTION = 0.05  # 分辨率提高到 5cm/格，精度更好
CENTER_OFFSET = MAP_SIZE // 2

# --- 概率栅格地图参数 (0-100) ---
VAL_UNKNOWN = 50.0
VAL_OBSTACLE_INC = 20.0  # 每次检测到障碍物增加的置信度
VAL_MAX = 100.0
VAL_MIN = 0.0
THRESHOLD_OCCUPIED = 75.0  # 超过这个值认为真的是墙

# --- 机器人参数 ---
SONAR_ANGLE_LEFT = 0.52  # +30度
SONAR_ANGLE_RIGHT = -0.52  # -30度
SAFE_DIST = 0.6  # 开始避障的距离
CRITICAL_DIST = 0.25  # 危险距离(必须后退)


class NaoMapper:
    def __init__(self, ip, port):
        try:
            self.motion = make_proxy("ALMotion", ip, port)
            self.memory = make_proxy("ALMemory", ip, port)
            self.sonar = make_proxy("ALSonar", ip, port)
        except Exception as e:
            print("Could not connect to NaoQi:", e)
            sys.exit(1)

        # 初始化概率地图 (使用 float 类型以便计算累加)
        self.grid_map = np.full((MAP_SIZE, MAP_SIZE), VAL_UNKNOWN, dtype=float)

    def start_hardware(self):
        self.motion.wakeUp()
        self.sonar.subscribe("NaoMapper")
        # 强制设置刚度，防止软腿
        self.motion.setStiffnesses("Body", 1.0)
        print("Hardware ready.")

    def stop_hardware(self):
        self.motion.stopMove()
        self.sonar.unsubscribe("NaoMapper")
        self.motion.rest()
        print("Stopped.")

        # 退出前保存地图
        self.save_map()

    def get_sonar_data(self):
        # 增加容错处理
        l, r = read_sonar(self.memory)
        # 有时Nao返回None，做个保护
        return l if l else 0.0, r if r else 0.0

    def update_map_cell(self, pose_x, pose_y, pose_theta, dist, angle_offset):
        """
        更新单个声纳的数据到地图
        """
        # 过滤噪声：太远(>2m)或太近(<0.1m)通常无效
        if dist > 2.0 or dist < 0.1:
            return

        # 1. 计算障碍物全局坐标
        # 障碍物角度 = 机器人朝向 + 声纳安装角
        final_angle = pose_theta + angle_offset
        obs_x = pose_x + dist * math.cos(final_angle)
        obs_y = pose_y + dist * math.sin(final_angle)

        # 2. 转换为网格坐标
        gx = int(obs_x / RESOLUTION) + CENTER_OFFSET
        gy = int(obs_y / RESOLUTION) + CENTER_OFFSET

        # 3. 概率更新 (贝叶斯思想简化版)
        if 0 <= gx < MAP_SIZE and 0 <= gy < MAP_SIZE:
            # 增加占用概率，但不超过最大值
            self.grid_map[gx][gy] = min(VAL_MAX, self.grid_map[gx][gy] + VAL_OBSTACLE_INC)

    def save_map(self):
        """将概率地图转换为二值地图并保存"""
        print("Saving map to map.csv ...")
        # 只有概率 > 阈值 才视为障碍物(1)，否则为(0)
        binary_map = (self.grid_map > THRESHOLD_OCCUPIED).astype(int)
        np.savetxt("map_prob.csv", self.grid_map, fmt='%.1f')  # 保存概率图
        np.savetxt("map_binary.csv", binary_map, fmt='%d')  # 保存二值图

    def run_navigation_loop(self):
        print("Starting Intelligent Navigation...")
        loop_count = 0

        try:
            while True:
                start_time = time.time()

                # --- 1. 获取所有数据 (同步快照) ---
                dist_l, dist_r = self.get_sonar_data()

                # 获取位置 (使用 UseSensors=True)
                odom = self.motion.getRobotPosition(True)
                rx, ry, rtheta = odom[0], odom[1], odom[2]  # x, y, theta

                # --- 2. 更新地图 ---
                # 传入刚才获取的 rx, ry, rtheta，避免重复调用 API 造成时间差
                self.update_map_cell(rx, ry, rtheta, dist_l, SONAR_ANGLE_LEFT)
                self.update_map_cell(rx, ry, rtheta, dist_r, SONAR_ANGLE_RIGHT)

                # --- 3. 平滑运动控制逻辑 (P-Controller) ---
                vx = 0.0
                vy = 0.0
                vw = 0.0  # 角速度

                min_dist = min(dist_l, dist_r)

                if min_dist < CRITICAL_DIST:
                    # [紧急情况] 距离太近，倒车
                    print("!! Too Close: Backing up !!")
                    vx = -0.1
                    vw = 0.0
                elif min_dist < SAFE_DIST:
                    # [避障模式] 距离较近，减速并转向
                    vx = 0.05  # 保持缓慢前进

                    # 转向逻辑：利用左右差值决定转向幅度
                    # 如果左边近(dist_l小)，diff为负，向右转(vw为负) -> 正确
                    # 为了让反应更灵敏，乘以系数 1.0
                    diff = dist_l - dist_r

                    if abs(diff) < 0.1:
                        # 如果左右距离差不多且都很近，通常是面对墙，默认大幅左转
                        vw = 0.4
                    elif dist_l < dist_r:
                        vw = -0.4  # 左边有障碍，右转
                    else:
                        vw = 0.4  # 右边有障碍，左转
                else:
                    # [巡航模式] 前方空旷
                    vx = 0.15  # 正常速度
                    # 即使直走，也可以微调方向趋向于走在路中间
                    # vw = (dist_l - dist_r) * 0.1
                    vw = 0.0

                # --- 4. 执行移动 ---
                self.motion.move(vx, vy, vw)

                # --- 5. 辅助功能 ---
                loop_count += 1
                if loop_count % 50 == 0:  # 每5秒左右存一次地图，防止程序崩溃数据丢失
                    self.save_map()

                # 保持循环频率约 5Hz - 10Hz
                elapsed = time.time() - start_time
                if elapsed < 0.2:
                    time.sleep(0.2 - elapsed)

        except KeyboardInterrupt:
            print("\nInterrupted.")
        finally:
            self.stop_hardware()


def main():
    parser = argparse.ArgumentParser(description="NAO sonar occupancy mapping")
    parser.parse_args()
    nao = NaoMapper(robot_host(), robot_port())
    nao.start_hardware()
    nao.run_navigation_loop()


if __name__ == "__main__":
    main()
