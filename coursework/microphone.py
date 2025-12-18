# -*- coding: utf-8 -*-
from __future__ import print_function

import argparse
import sys
import time

def listen_and_recognize(recognizer, source):
    """执行一次听写和识别。"""
    import speech_recognition as sr

    print(u"正在监听环境音...")
    try:
        # timeout=5: 如果5秒没声音就不听了，防止卡死
        # phrase_time_limit=3: 每次只听3秒，加快唤醒词检测速度
        audio = recognizer.listen(source, timeout=5, phrase_time_limit=3)
    except sr.WaitTimeoutError:
        return None

    try:
        # 使用 Google 识别
        text = recognizer.recognize_google(audio, language='zh-CN')
        print(u"收到语音: " + text)
        return text
    except sr.UnknownValueError:
        # 听不清或全是噪音
        return None
    except sr.RequestError as e:
        print(u"网络/API错误: " + type(e).__name__)
        return None


def main():
    parser = argparse.ArgumentParser(description="Local microphone wake-word demo")
    parser.add_argument("--wake-word", default=u"你好机器人")
    wake_word = parser.parse_args().wake_word
    if isinstance(wake_word, bytes):
        wake_word = wake_word.decode(sys.stdin.encoding or "utf-8")
    import speech_recognition as sr

    r = sr.Recognizer()
    # 调整麦克风灵敏度
    with sr.Microphone() as source:
        print(u"正在校准麦克风噪音，请安静...")
        r.adjust_for_ambient_noise(source)

        print(u"\n=== 系统就绪，请说唤醒词：“%s” ===" % wake_word)

        while True:
            # === 阶段1：唤醒检测 ===
            text = listen_and_recognize(r, source)

            if text and wake_word in text:
                print(u"\n>>> 唤醒成功！请下达指令...")

                # 这里可以加一个提示音，比如 playsound('ding.mp3')

                # === 阶段2：执行指令 ===
                # 再次监听，这次时间可以长一点
                print(u"（等待指令中...）")
                try:
                    audio_cmd = r.listen(source, timeout=10, phrase_time_limit=10)
                    command = r.recognize_google(audio_cmd, language='zh-CN')

                    print(u"执行指令: " + command)

                    # 在这里处理具体业务逻辑
                    if u"前进" in command:
                        print(u"机器正在前进...")
                    elif u"停止" in command:
                        print(u"机器停止。")
                    else:
                        print(u"未定义的指令。")

                except sr.UnknownValueError:
                    print(u"未听到指令，返回待机模式。")
                except sr.WaitTimeoutError:
                    print(u"指令输入超时，返回待机模式。")

                print(u"\n=== 返回待机模式，监听唤醒词... ===")

            # 简单的延时，防止CPU占用过高
            time.sleep(0.1)


if __name__ == "__main__":
    main()
