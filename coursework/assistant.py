# -*- coding: utf-8 -*-
"""Voice-controlled movement, object recognition, and conversation for NAO."""
from __future__ import print_function

import argparse
import math
import os
import re
import sys
import threading
import time

from . import audio, checkup
from .cloud import DeepSeekChat
from .objects import ObjectRecognizer
from .robot import bgr_frame, camera_stream, make_proxy, read_path_sensors, say, sonar_reader

read_input = raw_input if sys.version_info[0] == 2 else input
clock = getattr(time, "monotonic", time.time)

ACTIONS = {
    u"前进": "forward", u"向前走": "forward", u"向前走一步": "forward",
    u"左转": "left", u"向左转": "left",
    u"右转": "right", u"向右转": "right",
    u"看一下": "look", u"看看前面": "look", u"这是什么": "look",
    u"你看到了什么": "look", u"识别物体": "look",
    u"开始自主行走": "autowalk", u"自主行走": "autowalk", u"自动走": "autowalk", u"autowalk": "autowalk",
    u"forward": "forward", u"left": "left", u"right": "right", u"look": "look",
}
SHORT_MOVES = {"forward": (0.06, 0.0), "left": (0.0, 0.16), "right": (0.0, -0.16)}
STOP_DISTANCE = 0.45
TURN_DISTANCE = 0.70
STOP = (
    u"停", u"停止", u"停下", u"停下来", u"停止移动", u"停止行走",
    u"停止自主行走", u"取消", u"stop", u"cancel",
)
DEMO = ("forward", "look", "left", "look")
MAX_ACTIONS = 6
SEPARATOR = re.compile(u"[，,、。；;]+|然后|接着|再|\\bthen\\b")
HELP = u"请说开始自主行走、开始演示，或说先前进，然后左转，再识别物体。说停止可以取消，也可以直接问我问题。"


def parse_actions(command):
    if command in (u"开始演示", u"演示", u"demo"):
        return DEMO
    if command.startswith(u"先"):
        command = command[1:]
    pieces = [piece.strip() for piece in SEPARATOR.split(command) if piece.strip()]
    actions = tuple(ACTIONS.get(piece) for piece in pieces)
    if actions and all(actions):
        return actions
    return None


class Movement(object):
    def __init__(self, motion, recognizer):
        self.motion = motion
        self.recognizer = recognizer
        self.lock = threading.Lock()

    @staticmethod
    def path_status(memory):
        distances, bumpers = read_path_sensors(memory)
        try:
            contact = tuple(float(value) for value in bumpers)
        except (TypeError, ValueError):
            return "sensor_unavailable", None
        if any(0.5 < value <= 1.0 for value in contact):
            return "contact", None
        try:
            left, right = (float(distance) for distance in distances)
        except (TypeError, ValueError):
            return "sensor_unavailable", None
        if (len(contact) != 4 or any(not 0.0 <= value <= 1.0 for value in contact)
                or any(math.isnan(value) or math.isinf(value) or value <= 0.0 for value in (left, right))):
            return "sensor_unavailable", None
        if min(left, right) <= STOP_DISTANCE:
            return "sonar_blocked", None
        return None, (left, right)

    @staticmethod
    def direction(action, distances):
        if action != "autowalk":
            return action
        left, right = distances
        if min(left, right) >= TURN_DISTANCE:
            return "forward"
        if abs(left - right) < 0.10:
            return None
        return "left" if left > right else "right"

    def step(self, action, cancelled):
        camera = make_proxy("ALVideoDevice")
        with sonar_reader() as memory, camera_stream(camera, "CourseworkWalk") as subscriber:
            awake = False
            previous_frame = None
            deadline = None
            while not cancelled.is_set():
                status, distances = self.path_status(memory)
                if status:
                    return status
                direction = self.direction(action, distances)
                if direction is None:
                    return "sonar_blocked"

                # Check a fresh camera frame before issuing each finite move.
                for _ in range(5):
                    if cancelled.is_set():
                        return "cancelled"
                    image = camera.getImageRemote(subscriber)
                    if image is not None and tuple(image[4:6]) != previous_frame:
                        break
                    cancelled.wait(0.05)
                else:
                    return "vision_unavailable"
                previous_frame = tuple(image[4:6])
                try:
                    obstacle = self.recognizer.path_obstructed(bgr_frame(image), direction)
                except Exception as error:
                    print("Vision check failed: {}".format(type(error).__name__))
                    return "vision_unavailable"
                if obstacle:
                    return "vision_blocked"
                if cancelled.is_set():
                    return "cancelled"
                if not awake:
                    self.motion.wakeUp()
                    awake = True
                    deadline = clock() + (10.0 if action == "autowalk" else 2.0)
                    continue

                # Camera inference may take time. Check the range again before moving.
                status, latest = self.path_status(memory)
                if status:
                    return status
                if clock() >= deadline:
                    return "done" if action == "autowalk" else "timed_out"
                if self.direction(action, latest) != direction:
                    continue

                status = self.move_segment(direction, memory, deadline, cancelled)
                if status == "timed_out" and action == "autowalk":
                    return "done"
                if status or action != "autowalk":
                    return status or "done"
            return "cancelled"

    def move_segment(self, direction, memory, deadline, cancelled):
        distance, angle = SHORT_MOVES[direction]
        submitted = False
        completed = False
        try:
            with self.lock:
                if cancelled.is_set():
                    return "cancelled"
                submitted = True
                move_id = self.motion.post.moveTo(distance, 0.0, angle)
            while not cancelled.is_set():
                status, _ = self.path_status(memory)
                if status:
                    return status
                if not self.motion.isRunning(move_id):
                    completed = True
                    return None
                if clock() >= deadline:
                    return "timed_out"
                cancelled.wait(0.05)
            return "cancelled"
        finally:
            if submitted and not completed:
                self.stop()

    def stop(self):
        with self.lock:
            self.motion.stopMove()


class Simulation(object):
    def step(self, action, cancelled):
        print("[simulation] " + action)
        return "cancelled" if cancelled.wait(0.35) else "done"

    def stop(self):
        pass

    def look(self):
        print("[simulation] look")
        return u"模拟识别结果：一把椅子。"


class Assistant(object):
    def __init__(self, movement, recognizer, chat, notify=print):
        self.movement = movement
        self.recognizer = recognizer
        self.chat = chat
        self.notify = notify
        self.lock = threading.Lock()
        self.worker = None
        self.cancelled = threading.Event()
        self.closed = False

    def reply(self, text):
        if isinstance(text, bytes):
            text = text.decode("utf-8")
        command = text.strip().rstrip(u"。！？?!，,").strip().lower()
        if command.startswith(u"请"):
            command = command[1:].strip()
        if command.endswith(u"吧"):
            command = command[:-1].strip()
        if not command or command in (u"帮助", u"help"):
            return HELP
        if command in STOP:
            try:
                self.cancel()
                return u"已停止移动，后续步骤已取消。"
            except RuntimeError:
                return u"已取消后续步骤，但无法确认机器人已停止。"

        actions = parse_actions(command)
        if actions and len(actions) > MAX_ACTIONS:
            return u"一条指令最多执行六个步骤。"
        with self.lock:
            if self.closed or (self.worker and self.worker.is_alive()):
                return u"正在执行任务，说停止可以取消。"
            if not actions and self.chat is None:
                return u"对话功能需要配置 DeepSeek API 密钥。"
            self.cancelled = threading.Event()
            self.worker = threading.Thread(target=self.execute, args=(self.cancelled, actions, text))
            self.worker.daemon = True
            self.worker.start()
        if actions:
            print(u"已接收 {} 个步骤。".format(len(actions)))
        return None

    def execute(self, cancelled, actions, text):
        try:
            if actions:
                reply = self.perform(actions, cancelled)
            else:
                reply = self.chat.reply(text)
        except Exception as error:
            print("Assistant task failed: {}".format(type(error).__name__))
            reply = (u"任务执行失败，请检查机器人连接和设备状态。" if actions
                     else u"暂时无法连接 DeepSeek，请稍后再试。")
        if reply and not cancelled.is_set():
            self.notify(reply)

    def perform(self, actions, cancelled):
        observations = []
        for action in actions:
            if cancelled.is_set():
                return None
            if action == "look":
                observations.append(self.recognizer.look())
                continue
            result = self.movement.step(action, cancelled)
            if result == "cancelled":
                return None
            if result != "done":
                reason = {
                    "contact": u"脚部保险杠检测到接触。",
                    "sonar_blocked": u"声呐检测到前方空间不足。",
                    "vision_blocked": u"摄像头在行进方向检测到物体。",
                    "sensor_unavailable": u"声呐或保险杠读数不可用。",
                    "vision_unavailable": u"摄像头画面或视觉检测不可用。",
                    "timed_out": u"短距离动作超时。",
                }[result]
                return reason + u"我已停止，剩余步骤已取消。"
        return u"操作完成。" + u"".join(observations)

    def cancel(self, close=False):
        with self.lock:
            self.closed = self.closed or close
            self.cancelled.set()
            self.movement.stop()

    def wait(self):
        with self.lock:
            worker = self.worker
        if worker:
            worker.join()


class Speaker(object):
    def __init__(self, tts):
        self.tts = tts
        self.speaking = threading.Event()
        self.lock = threading.Lock()

    def __call__(self, text):
        if not text:
            return
        with self.lock:
            self.speaking.set()
            try:
                print(text)
                if self.tts:
                    say(self.tts, text)
            finally:
                self.speaking.clear()


def listen_locally(assistant, speaker):
    import speech_recognition as sr

    recognizer = sr.Recognizer()
    recognizer.operation_timeout = 5
    with sr.Microphone() as microphone:
        recognizer.adjust_for_ambient_noise(microphone, duration=0.5)
        print(HELP)
        while True:
            try:
                recording = recognizer.listen(microphone, timeout=1, phrase_time_limit=8)
                speaker(assistant.reply(recognizer.recognize_google(recording, language="zh-CN")))
            except (sr.WaitTimeoutError, sr.UnknownValueError):
                continue
            except sr.RequestError:
                print(u"语音识别服务暂不可用。")
                time.sleep(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--text", action="store_true", help="Use typed commands for testing")
    parser.add_argument("--simulate", action="store_true", help="Use the local microphone and simulate NAO hardware")
    parser.add_argument("--threshold", type=float, default=1100.0, help="NAO microphone speech threshold")
    parser.add_argument("--debug", action="store_true", help="Run the NAOqi checkup instead of voice control")
    checkup.add_arguments(parser.add_argument_group("debug checks"))
    args = parser.parse_args()
    debug_setting = os.environ.get("NAO_DEBUG", "").strip().lower()
    if debug_setting not in ("", "0", "false", "off", "no", "1", "true", "on", "yes"):
        parser.error("NAO_DEBUG must be a boolean value, such as 0 or 1.")
    if args.debug or debug_setting in ("1", "true", "on", "yes"):
        if args.simulate or args.text:
            parser.error("debug mode connects to NAO and cannot be used with --simulate or --text.")
        return checkup.run(args, parser)
    if args.walk or args.ftp_list or args.photo_output:
        parser.error("checkup options require --debug or NAO_DEBUG=1.")
    chat = DeepSeekChat() if os.environ.get("DEEPSEEK_API_KEY") else None
    if args.simulate:
        movement = recognizer = Simulation()
        tts = None
    else:
        recognizer = ObjectRecognizer()
        movement = Movement(make_proxy("ALMotion"), recognizer)
        tts = make_proxy("ALTextToSpeech")
        tts.setLanguage("Chinese")
    speaker = Speaker(tts)
    assistant = Assistant(movement, recognizer, chat, speaker)
    try:
        if args.text:
            print(HELP)
            while True:
                text = read_input("> ")
                if text.strip().lower() in ("exit", "quit"):
                    break
                speaker(assistant.reply(text))
        elif args.simulate:
            listen_locally(assistant, speaker)
        else:
            print(HELP)
            voice = argparse.Namespace(mode="assistant", output=None, threshold=args.threshold)
            audio.run(voice, assistant.reply, tts, speaker=speaker, suppress=speaker.speaking,
                      on_exit=lambda: assistant.cancel(close=True))
    except EOFError:
        if args.simulate and args.text:
            assistant.wait()
    except KeyboardInterrupt:
        pass
    finally:
        if not assistant.closed:
            assistant.cancel(close=True)


if __name__ == "__main__":
    raise SystemExit(main())
