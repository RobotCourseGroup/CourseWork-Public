# -*- coding: utf-8 -*-
"""NAO microphone recording, speech chat, and voice-triggered face detection."""
from __future__ import print_function

import argparse
import io
import os
import sys
import threading
import time
import wave

from .cloud import DeepSeekChat, detect_face
from .robot import bgr_frame, camera_stream, make_proxy, required_setting, robot_host, robot_port, say

SAMPLE_RATE = 16000
CHANNELS = 4
SAMPLE_WIDTH = 2
clock = getattr(time, "monotonic", time.time)
MyAudioModule = None


class AudioProcessor(object):
    def configure(self, args, tts, reply_to_text=None, frame_source=None, speaker=None,
                  suppress=None, utterance_heading=None):
        self.audio_device = make_proxy("ALAudioDevice")
        self.tts = tts
        self.reply_to_text = reply_to_text
        self.frame_source = frame_source
        self.speaker = speaker
        self.suppress = suppress
        self.utterance_heading = utterance_heading
        self.speech_started = None
        self.mode = args.mode
        self.threshold = args.threshold
        self.output = args.output
        self.wav_file = None
        self.subscribed = False
        self.frames = []
        self.silent_samples = 0
        self.total_samples = 0
        self.worker = None
        self.closed = False
        self.lock = threading.Lock()

    def start(self):
        if self.output:
            self.wav_file = wave.open(self.output, "wb")
            self.wav_file.setnchannels(CHANNELS)
            self.wav_file.setsampwidth(SAMPLE_WIDTH)
            self.wav_file.setframerate(SAMPLE_RATE)
        self.audio_device.setClientPreferences(self.getName(), SAMPLE_RATE, 0, 0)
        self.audio_device.subscribe(self.getName())
        self.subscribed = True

    def stop(self):
        with self.lock:
            self.closed = True
        try:
            if self.subscribed:
                self.audio_device.unsubscribe(self.getName())
        finally:
            if self.wav_file:
                self.wav_file.close()
            if self.worker:
                self.worker.join()

    def processRemote(self, nbOfChannels, nbrOfSamplesByChannel, aTimeStamp, buffer):
        import numpy as np

        if not buffer or nbOfChannels <= 0:
            return
        with self.lock:
            if self.closed:
                return
            if self.wav_file and nbOfChannels == CHANNELS:
                self.wav_file.writeframesraw(buffer)
            samples = np.frombuffer(buffer, dtype="<i2")
            if samples.size == 0 or samples.size % nbOfChannels:
                return
            mono = samples[::nbOfChannels]
            energy = np.sqrt(np.mean(mono.astype(np.float64) ** 2))
            if self.mode == "record":
                sys.stdout.write("\rRMS: %6.1f" % energy)
                sys.stdout.flush()
                return
            if self.suppress is not None and self.suppress.is_set():
                self.frames = []
                self.silent_samples = 0
                self.total_samples = 0
                return
            if self.worker and self.worker.is_alive():
                return
            if energy >= self.threshold:
                self.silent_samples = 0
            elif self.frames:
                self.silent_samples += mono.size
            else:
                return
            if not self.frames:
                self.speech_started = clock()
            self.frames.append(mono.tobytes())
            self.total_samples += mono.size
            if self.silent_samples >= SAMPLE_RATE // 2 or self.total_samples >= 8 * SAMPLE_RATE:
                sentence = b"".join(self.frames)
                self.frames = []
                self.silent_samples = 0
                self.total_samples = 0
                heading = None
                if self.utterance_heading is not None:
                    heading = self.utterance_heading(self.speech_started, clock())
                self.worker = threading.Thread(target=self.respond, args=(sentence, heading))
                self.worker.start()

    def respond(self, audio, heading=None):
        import speech_recognition as sr

        try:
            recognizer = sr.Recognizer()
            recognizer.operation_timeout = 5
            text = recognizer.recognize_google(
                sr.AudioData(audio, SAMPLE_RATE, SAMPLE_WIDTH), language="zh-CN"
            )
            if getattr(self, "closed", False):
                return
            if self.reply_to_text is not None:
                if heading is None:
                    reply = self.reply_to_text(text)
                else:
                    reply = self.reply_to_text(text, heading)
            elif any(trigger in text for trigger in (u"我是谁", u"我是什么人")):
                reply = self.describe_face()
            else:
                reply = text
            if reply:
                speaker = getattr(self, "speaker", None)
                if speaker is None:
                    say(self.tts, reply)
                else:
                    speaker(reply)
        except sr.UnknownValueError:
            pass
        except Exception as error:
            print("Unable to complete voice request: {}".format(type(error).__name__))

    def describe_face(self):
        from PIL import Image

        frame = self.frame_source()
        if frame is None:
            return u"我看不到图像。"
        image = io.BytesIO()
        Image.fromarray(bgr_frame(frame)[:, :, ::-1]).save(image, format="JPEG")
        image.seek(0)
        faces = detect_face(image).get("faces", [])
        if not faces:
            return u"我没有检测到人脸。"
        attributes = faces[0].get("attributes", {})
        age = attributes.get("age", {}).get("value")
        return u"检测到一张人脸，估计年龄为 {} 岁。".format(age) if age is not None else u"检测到一张人脸。"


def run(args, reply_to_text=None, tts=None, speaker=None, suppress=None, on_exit=None, utterance_heading=None):
    from naoqi import ALBroker, ALModule

    class CallbackModule(ALModule, AudioProcessor):
        def processRemote(self, nbOfChannels, nbrOfSamplesByChannel, aTimeStamp, buffer):
            """Receive interleaved PCM from NAOqi."""
            AudioProcessor.processRemote(self, nbOfChannels, nbrOfSamplesByChannel, aTimeStamp, buffer)

    global MyAudioModule
    if tts is None and args.mode != "record":
        tts = make_proxy("ALTextToSpeech")
        tts.setLanguage("Chinese")
    broker = ALBroker(
        "CourseworkBroker", os.environ.get("NAO_BROKER_BIND", "0.0.0.0"),
        0, robot_host(), robot_port()
    )

    def listen(frame_source=None):
        global MyAudioModule
        MyAudioModule = CallbackModule("MyAudioModule")
        MyAudioModule.configure(args, tts, reply_to_text, frame_source, speaker, suppress,
                                utterance_heading)
        try:
            if args.mode != "record":
                import speech_recognition
            MyAudioModule.start()
            if args.mode == "assistant":
                print(u"声控已就绪。")
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            print()
        finally:
            try:
                if on_exit:
                    on_exit()
            finally:
                MyAudioModule.stop()

    try:
        if args.mode == "face":
            camera = make_proxy("ALVideoDevice")
            with camera_stream(camera, "CourseworkFace") as subscriber:
                listen(lambda: camera.getImageRemote(subscriber))
        else:
            listen()
    finally:
        broker.shutdown()
        MyAudioModule = None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("record", "chat", "face"))
    parser.add_argument("--output", help="Optionally write the raw four-channel stream to WAV")
    parser.add_argument("--threshold", type=float, default=1100.0)
    args = parser.parse_args()
    if args.mode == "record" and not args.output:
        args.output = "recording.wav"
    chat = DeepSeekChat() if args.mode == "chat" else None
    if args.mode == "face":
        required_setting("FACEPP_API_KEY")
        required_setting("FACEPP_API_SECRET")
    run(args, chat.reply if chat else None)


if __name__ == "__main__":
    main()
