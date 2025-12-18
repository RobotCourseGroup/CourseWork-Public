# -*- coding: utf-8 -*-
from __future__ import print_function

import argparse
import math
import time

from .robot import make_proxy


class ActionDesigner:
    """
    动作设计器类
    用于创建和执行自定义动作序列
    """

    def __init__(self, motion_proxy, posture_proxy, tts_proxy):
        self.motion = motion_proxy
        self.posture = posture_proxy
        self.tts = tts_proxy
        self.actions = []

    def add_posture(self, posture_name, speed=0.5, wait=1.0):
        """添加姿态切换动作"""
        self.actions.append({
            'type': 'posture',
            'name': posture_name,
            'speed': speed,
            'wait': wait
        })
        return self

    def add_angle(self, joint_names, angles, speed=0.3, wait=1.0):
        """添加关节角度控制"""
        self.actions.append({
            'type': 'angle',
            'joints': joint_names,
            'angles': angles,
            'speed': speed,
            'wait': wait
        })
        return self

    def add_walk(self, x, y, theta, wait=1.0):
        """添加行走动作"""
        self.actions.append({
            'type': 'walk',
            'x': x,
            'y': y,
            'theta': theta,
            'wait': wait
        })
        return self

    def add_speech(self, text, wait=1.0):
        """添加语音"""
        self.actions.append({
            'type': 'speech',
            'text': text,
            'wait': wait
        })
        return self

    def execute(self):
        """执行所有动作"""
        print("\n=== 开始执行动作序列 ===")
        print("共 {} 个动作\n".format(len(self.actions)))

        for i, action in enumerate(self.actions, 1):
            print("[{}/{}] ".format(i, len(self.actions)), end='')

            if action['type'] == 'posture':
                print("切换姿态: {}".format(action['name']))
                self.posture.goToPosture(action['name'], action['speed'])
                time.sleep(action['wait'])

            elif action['type'] == 'angle':
                print("控制关节: {}".format(action['joints']))
                self.motion.setAngles(action['joints'], action['angles'], action['speed'])
                time.sleep(action['wait'])

            elif action['type'] == 'walk':
                print("行走: x={}, y={}, theta={}".format(
                    action['x'], action['y'], action['theta']))
                self.motion.moveTo(action['x'], action['y'], action['theta'])
                time.sleep(action['wait'])

            elif action['type'] == 'speech':
                print("说话: {}".format(action['text']))
                self.tts.say(action['text'])
                time.sleep(action['wait'])

        print("\n✓ 动作序列执行完成!\n")

    def clear(self):
        """清空动作序列"""
        self.actions = []
        return self


def main():
    parser = argparse.ArgumentParser(description="NAO motion exercises")
    parser.add_argument("action", choices=(
        "basic", "inspect", "head", "arms", "walk", "postures",
        "greeting", "dance", "patrol", "performance", "design",
    ))
    args = parser.parse_args()
    ALMotion = make_proxy("ALMotion")
    ALRobotPosture = make_proxy("ALRobotPosture")
    ALTextToSpeech = make_proxy("ALTextToSpeech")
    if args.action == "basic":
        ALMotion.changeAngles("HeadYaw", -0.5, 0.1)
        ALMotion.moveTo(0.5, 0.0, 0.0)
        print(ALMotion.getStiffnesses("Body"))
    elif args.action == 'inspect':
        # 唤醒机器人
        print("正在唤醒机器人...")
        ALMotion.wakeUp()
        time.sleep(2)
        print("机器人已唤醒! ")

        # 获取所有关节名称
        joint_names = ALMotion.getBodyNames("Body")
        print("机器人共有 {} 个关节:".format(len(joint_names)))
        for i, joint in enumerate(joint_names, 1):
            print("{}. {}".format(i, joint))

        # 刚度控制演示
        print("=== 刚度控制演示 ===")

        # 设置所有关节刚度为1.0 (完全刚性)
        print("\n1. 设置全身刚度为1.0... ")
        ALMotion.setStiffnesses("Body", 1.0)
        time.sleep(1)
        current_stiffness = ALMotion.getStiffnesses("Body")
        print("当前刚度:", current_stiffness[0:3], ".. .")  # 只显示前3个关节

        # 降低上半身刚度
        print("\n2. 降低头部刚度为0.3...")
        ALMotion.setStiffnesses("Head", 0.3)
        time.sleep(1)
        head_stiffness = ALMotion.getStiffnesses("Head")
        print("头部刚度:", head_stiffness)

        # 恢复全身刚度
        print("\n3. 恢复全身刚度为1.0...")
        ALMotion.setStiffnesses("Body", 1.0)
        time.sleep(1)
        print("刚度已恢复! ")
    elif args.action == 'head':
        # 头部运动控制
        print("=== 头部运动控制 ===")

        # 获取当前头部角度
        head_angles = ALMotion.getAngles("Head", True)
        print("当前头部角度:", head_angles)

        # 头部左右摆动
        print("\n开始头部左右摆动...")
        ALMotion.setAngles("HeadYaw", 0.5, 0.2)  # 向左转
        time.sleep(2)
        ALMotion.setAngles("HeadYaw", -0.5, 0.2)  # 向右转
        time.sleep(2)
        ALMotion.setAngles("HeadYaw", 0.0, 0.2)  # 回中
        time.sleep(1)

        # 头部上下点头
        print("\n开始头部上下点头... ")
        ALMotion.setAngles("HeadPitch", -0.3, 0.2)  # 抬头
        time.sleep(1.5)
        ALMotion.setAngles("HeadPitch", 0.3, 0.2)  # 低头
        time.sleep(1.5)
        ALMotion.setAngles("HeadPitch", 0.0, 0.2)  # 回中
        time.sleep(1)
        print("头部运动完成!")
    elif args.action == 'arms':
        # 右手挥手
        print("=== 右手挥手动作 ===")

        # 抬起右手
        print("抬起右手...")
        ALMotion.setAngles("RShoulderPitch", -1.0, 0.3)  # 肩部前伸
        ALMotion.setAngles("RShoulderRoll", -0.3, 0.3)  # 肩部外展
        time.sleep(2)

        # 挥手动作(重复3次)
        print("开始挥手... ")
        for i in range(3):
            ALMotion.setAngles("RElbowRoll", 1.5, 0.5)  # 弯曲肘部
            time.sleep(0.5)
            ALMotion.setAngles("RElbowRoll", 0.5, 0.5)  # 伸直肘部
            time.sleep(0.5)

        # 放下右手
        print("放下右手...")
        ALMotion.setAngles(["RShoulderPitch", "RShoulderRoll", "RElbowRoll"],
                           [1.5, 0.1, 0.0], 0.3)
        time.sleep(2)
        print("挥手动作完成!")
    elif args.action == 'walk':
        # 行走控制演示
        print("=== 行走控制演示 ===")

        # 确保机器人处于站立状态
        print("切换到站立姿态...")
        ALRobotPosture.goToPosture("Stand", 0.5)
        time.sleep(1)

        # 1. 向前行走
        print("\n1.  向前行走0.3米...")
        ALMotion.moveTo(0.3, 0.0, 0.0)
        print("前进完成!")
        time.sleep(1)

        # 2. 向后行走
        print("\n2. 向后行走0.2米...")
        ALMotion.moveTo(-0.2, 0.0, 0.0)
        print("后退完成!")
        time.sleep(1)

        # 3. 原地左转90度
        print("\n3. 原地左转90度...")

        ALMotion.moveTo(0.0, 0.0, math.pi / 2)
        print("转向完成!")
        time.sleep(1)

        # 4. 圆弧行走
        print("\n4.  圆弧行走... ")
        ALMotion.moveTo(0.3, 0.0, math.pi / 4)  # 前进0.3米同时转45度
        print("圆弧行走完成! ")
        time.sleep(1)

        # 使用moveToward进行连续运动控制
        print("\n=== 连续运动控制 ===")

        # 边走边转
        print("开始边走边转(持续3秒)...")
        ALMotion.moveToward(0.3, 0.0, 0.2)  # 以30%速度前进,同时慢慢左转
        time.sleep(3)
        ALMotion.stopMove()
        print("运动停止!")
    elif args.action == 'postures':
        # 查看所有可用姿态
        print("=== 可用姿态列表 ===")
        postures = ALRobotPosture.getPostureList()
        for i, posture in enumerate(postures, 1):
            print("{}. {}".format(i, posture))

        # 获取当前姿态
        current_posture = ALRobotPosture.getPosture()
        print("\n当前姿态: {}".format(current_posture))

        # 姿态切换演示
        print("\n=== 姿态切换演示 ===")

        posture_sequence = [
            ("Stand", "站立"),
            ("Crouch", "蹲下"),
            ("Sit", "坐下"),
            ("Stand", "站立"),
            ("StandInit", "初始站姿")
        ]

        for posture, description in posture_sequence:
            print("\n切换到: {}.. .".format(description))
            result = ALRobotPosture.goToPosture(posture, 0.5)
            if result:
                print("✓ 姿态切换成功!")
            else:
                print("✗ 姿态切换失败!")
            time.sleep(2)

        # 调整步态配置
        print("=== 步态参数调整 ===")

        # 启用移动配置
        ALMotion.moveInit()

        # 不同速度的行走测试
        speeds = [
            (0.3, "慢速"),
            (0.6, "中速"),
            (0.9, "快速")
        ]

        print("\n站立准备...")
        ALRobotPosture.goToPosture("Stand", 0.5)
        time.sleep(1)

        for speed, description in speeds:
            print("\n{} 行走 (速度: {}).. .".format(description, speed))
            ALMotion.moveToward(speed, 0.0, 0.0)
            time.sleep(2)
            ALMotion.stopMove()
            time.sleep(1)

        print("\n步态测试完成!")

        # 站立姿态的细微调整
        print("=== 站立姿态微调 ===")

        # 回到标准站姿
        ALRobotPosture.goToPosture("Stand", 0.5)
        time.sleep(1)

        # 调整重心 - 向前倾
        print("\n1. 身体向前倾... ")
        ALMotion.setAngles(["LHipPitch", "RHipPitch"], [-0.3, -0.3], 0.1)
        time.sleep(2)

        # 恢复直立
        print("\n2. 恢复直立...")
        ALMotion.setAngles(["LHipPitch", "RHipPitch"], [0.0, 0.0], 0.1)
        time.sleep(2)

        # 双手叉腰姿态
        print("\n3. 双手叉腰...")
        ALMotion.setAngles(
            ["LShoulderPitch", "LShoulderRoll", "LElbowRoll",
             "RShoulderPitch", "RShoulderRoll", "RElbowRoll"],
            [0.8, 0.3, -1.0, 0.8, -0.3, 1.0],
            0.2
        )
        time.sleep(2)

        # 恢复自然下垂
        print("\n4. 恢复自然姿态...")
        ALRobotPosture.goToPosture("Stand", 0.3)
        time.sleep(1)
        print("姿态调整完成!")
    elif args.action == 'greeting':
        def greeting_action():
            """
            打招呼动作:
            1.  点头
            2. 挥手
            3. 说话
            """
            print("=== 执行打招呼动作 ===")

            # 确保站立
            ALRobotPosture.goToPosture("Stand", 0.5)
            time.sleep(1)

            # 1. 点头致意
            print("\n步骤1: 点头致意...")
            for _ in range(2):
                ALMotion.setAngles("HeadPitch", 0.3, 0.3)
                time.sleep(0.5)
                ALMotion.setAngles("HeadPitch", 0.0, 0.3)
                time.sleep(0.5)

            # 2.  抬起右手
            print("\n步骤2: 抬起右手...")
            ALMotion.post.setAngles(["RShoulderPitch", "RShoulderRoll", "RElbowRoll"],
                                    [-1.0, -0.3, 0.5], 0.3)

            # 3. 同时说话
            print("\n步骤3: 问候... ")
            ALTextToSpeech.post.say("Hello!  Nice to meet you!")

            # 4. 挥手
            print("\n步骤4: 挥手... ")
            time.sleep(1)
            for _ in range(3):
                ALMotion.setAngles("RElbowRoll", 1.5, 0.5)
                time.sleep(0.4)
                ALMotion.setAngles("RElbowRoll", 0.5, 0.5)
                time.sleep(0.4)

            # 5. 放下手
            print("\n步骤5: 恢复姿态...")
            ALMotion.setAngles(["RShoulderPitch", "RShoulderRoll", "RElbowRoll"],
                               [1.5, 0.1, 0.0], 0.3)
            time.sleep(2)

            print("\n✓ 打招呼动作完成!")


        # 执行动作
        greeting_action()
    elif args.action == 'dance':
        def simple_dance():
            """
            简单舞蹈动作:
            1. 左右摇摆
            2. 转圈
            3. 挥动双臂
            """
            print("=== 执行舞蹈动作 ===")

            # 准备姿态
            ALRobotPosture.goToPosture("Stand", 0.5)
            time.sleep(1)

            # 1. 左右摇摆身体
            print("\n步骤1: 左右摇摆... ")
            for _ in range(3):
                # 向左倾
                ALMotion.setAngles(["LHipRoll", "RHipRoll"], [0.2, 0.2], 0.3)
                time.sleep(0.8)
                # 向右倾
                ALMotion.setAngles(["LHipRoll", "RHipRoll"], [-0.2, -0.2], 0.3)
                time.sleep(0.8)
            # 回中
            ALMotion.setAngles(["LHipRoll", "RHipRoll"], [0.0, 0.0], 0.3)
            time.sleep(0.5)

            # 2. 原地转圈
            print("\n步骤2: 原地转圈...")
            ALMotion.moveTo(0.0, 0.0, math.pi)  # 转180度
            time.sleep(1)

            # 3. 挥动双臂
            print("\n步骤3: 挥动双臂...")
            # 抬起双臂
            ALMotion.setAngles(
                ["LShoulderPitch", "LShoulderRoll",
                 "RShoulderPitch", "RShoulderRoll"],
                [-1.0, 0.3, -1.0, -0.3],
                0.3
            )
            time.sleep(1.5)

            # 上下挥动
            for _ in range(3):
                ALMotion.setAngles(
                    ["LShoulderPitch", "RShoulderPitch"],
                    [-0.5, -0.5],
                    0.5
                )
                time.sleep(0.5)
                ALMotion.setAngles(
                    ["LShoulderPitch", "RShoulderPitch"],
                    [-1.5, -1.5],
                    0.5
                )
                time.sleep(0.5)

            # 4. 恢复姿态
            print("\n步骤4: 恢复姿态...")
            ALRobotPosture.goToPosture("Stand", 0.5)
            time.sleep(1)

            print("\n✓ 舞蹈动作完成!")


        # 执行舞蹈
        simple_dance()
    elif args.action == 'patrol':
        def patrol_sequence():
            """
            巡逻动作序列:
            1. 前进并左右观察
            2. 转向
            3. 继续前进
            4. 返回起点
            """
            print("=== 执行巡逻序列 ===")

            ALRobotPosture.goToPosture("Stand", 0.5)
            time.sleep(1)

            # 1. 前进并观察
            print("\n步骤1: 前进并左右观察...")
            # 开始前进
            ALMotion.post.moveTo(0.5, 0.0, 0.0)
            # 同时左右转头观察
            time.sleep(0.5)
            ALMotion.setAngles("HeadYaw", 0.5, 0.2)  # 看左边
            time.sleep(1.5)
            ALMotion.setAngles("HeadYaw", -0.5, 0.2)  # 看右边
            time.sleep(1.5)
            ALMotion.setAngles("HeadYaw", 0.0, 0.2)  # 看前方
            time.sleep(1)

            # 2. 左转90度
            print("\n步骤2: 左转90度... ")
            ALMotion.moveTo(0.0, 0.0, math.pi / 2)
            time.sleep(1)

            # 3. 继续前进
            print("\n步骤3: 继续前进...")
            ALMotion.moveTo(0.5, 0.0, 0.0)
            time.sleep(1)

            # 4. 转向并返回
            print("\n步骤4: 转向180度...")
            ALMotion.moveTo(0.0, 0.0, math.pi)
            time.sleep(1)

            print("\n步骤5: 返回起点...")
            ALMotion.moveTo(0.5, 0.0, 0.0)
            time.sleep(1)

            # 最后转回原方向
            ALMotion.moveTo(0.0, 0.0, math.pi / 2)
            time.sleep(1)

            print("\n✓ 巡逻序列完成!")


        # 执行巡逻
        patrol_sequence()
    elif args.action == 'performance':
        print("\n" + "=" * 50)
        print("     NAO机器人表演开始!")
        print("=" * 50 + "\n")

        # 开场白
        ALTextToSpeech.say("Hello everyone!  Let me show you what I can do!")
        time.sleep(1)

        # 第一幕: 打招呼
        print("\n【第一幕】打招呼")
        ALRobotPosture.goToPosture("Stand", 0.5)
        time.sleep(0.5)
        # 鞠躬
        ALMotion.setAngles(["HeadPitch", "LHipPitch", "RHipPitch"],
                           [0.3, -0.5, -0.5], 0.2)
        time.sleep(2)
        ALRobotPosture.goToPosture("Stand", 0.3)
        time.sleep(1)

        # 第二幕: 展示灵活性
        print("\n【第二幕】展示灵活性")
        ALTextToSpeech.post.say("Watch my movements!")
        # 抬起左腿
        ALMotion.setAngles(["LHipPitch", "LKneePitch"], [-0.5, 1.0], 0.2)
        time.sleep(2)
        ALRobotPosture.goToPosture("Stand", 0.3)
        time.sleep(1)

        # 第三幕: 走一个方形
        print("\n【第三幕】方形行走")
        ALTextToSpeech.post.say("Now I will walk in a square!")

        time.sleep(1)
        for i in range(4):
            print("  边 {}/4".format(i + 1))
            ALMotion.moveTo(0.3, 0.0, 0.0)  # 前进
            time.sleep(0.5)
            ALMotion.moveTo(0.0, 0.0, math.pi / 2)  # 左转90度
            time.sleep(0.5)

        # 第四幕: 姿态变换
        print("\n【第四幕】姿态变换")
        ALTextToSpeech.post.say("I can also change postures!")
        time.sleep(1)
        # 坐下
        ALRobotPosture.goToPosture("Sit", 0.5)
        time.sleep(2)
        # 挥手
        ALMotion.setAngles(["RShoulderPitch", "RElbowRoll"], [-1.0, 1.5], 0.3)
        time.sleep(1)
        for _ in range(2):
            ALMotion.setAngles("RElbowRoll", 0.5, 0.5)
            time.sleep(0.4)
            ALMotion.setAngles("RElbowRoll", 1.5, 0.5)
            time.sleep(0.4)
        # 站起来
        ALRobotPosture.goToPosture("Stand", 0.5)
        time.sleep(1)

        # 第五幕: 结束致谢
        print("\n【第五幕】结束致谢")
        ALTextToSpeech.post.say("Thank you for watching!")
        time.sleep(0.5)
        # 鞠躬致谢
        ALMotion.setAngles(["HeadPitch", "LHipPitch", "RHipPitch"],
                           [0.5, -0.8, -0.8], 0.2)
        time.sleep(2)
        ALRobotPosture.goToPosture("Stand", 0.3)
        time.sleep(1)

        print("\n" + "=" * 50)
        print("     表演结束!")
        print("=" * 50 + "\n")

        # 让机器人进入休息状态
        print("\n=== 实验结束,机器人进入休息状态 ===")
        ALTextToSpeech.say("I am going to rest now.  Goodbye!")
        time.sleep(2)

        # 回到坐姿
        ALRobotPosture.goToPosture("Sit", 0.5)
        time.sleep(2)

        # 降低刚度
        ALMotion.setStiffnesses("Body", 0.0)
        print("\n✓ 机器人已休息,刚度已释放")
        print("✓ 实验安全结束! ")
    elif args.action == 'design':
        designer = ActionDesigner(ALMotion, ALRobotPosture, ALTextToSpeech)
        # 示例1: 创建问候序列
        print("创建自定义问候序列...\n")

        designer.clear() \
            .add_posture("Stand", speed=0.5, wait=1.0) \
            .add_speech("Hello!  I am NAO robot!", wait=2.0) \
            .add_angle("HeadPitch", 0.3, speed=0.3, wait=0.5) \
            .add_angle("HeadPitch", 0.0, speed=0.3, wait=0.5) \
            .add_angle(["RShoulderPitch", "RElbowRoll"], [-1.0, 1.5], speed=0.3, wait=1.0) \
            .add_speech("Nice to meet you!", wait=1.0) \
            .add_posture("Stand", speed=0.3, wait=1.0)

        # 执行序列
        designer.execute()

        # 示例2: 创建巡逻序列
        print("创建自定义巡逻序列... \n")

        designer.clear() \
            .add_posture("Stand", speed=0.5, wait=1.0) \
            .add_speech("Starting patrol!", wait=1.0) \
            .add_walk(0.5, 0.0, 0.0, wait = 1.0) \
            .add_angle("HeadYaw", 0.5, speed=0.2, wait=1.0) \
            .add_angle("HeadYaw", -0.5, speed=0.2, wait = 1.0) \
            .add_angle("HeadYaw", 0.0, speed=0.2, wait=0.5) \
            .add_walk(0.0, 0.0, math.pi / 2, wait=1.0) \
            .add_walk(0.5, 0.0, 0.0, wait=1.0) \
            .add_speech("Patrol complete!", wait=1.0) \
            .add_posture("Sit", speed=0.5, wait=1.0)

        # 执行序列
        designer.execute()



if __name__ == "__main__":
    main()
