# -*- coding: utf-8 -*-
"""Shared runtime configuration and NAOqi helpers."""
from contextlib import contextmanager
import os
import sys
import time


def robot_host():
    return os.environ.get("NAO_HOST") or "127.0.0.1"


def robot_port():
    return int(os.environ.get("NAO_PORT", "9559"))


def required_setting(name):
    value = os.environ.get(name)
    if not value:
        raise ValueError("Set the {} environment variable first.".format(name))
    return value


def make_proxy(service, host=None, port=None):
    from naoqi import ALProxy

    return ALProxy(service, host or robot_host(), robot_port() if port is None else port)


def say(tts, text):
    if sys.version_info[0] == 2 and isinstance(text, unicode):
        text = text.encode("utf-8")
    tts.say(text)


SONAR_KEYS = tuple(
    "Device/SubDeviceList/US/{}/Sensor/Value".format(side) for side in ("Left", "Right")
)
BUMPER_KEYS = tuple(
    "Device/SubDeviceList/{}Foot/Bumper/{}/Sensor/Value".format(foot, side)
    for foot in ("L", "R") for side in ("Left", "Right")
)


def read_sonar(memory):
    return tuple(memory.getData(key) for key in SONAR_KEYS)


def read_path_sensors(memory):
    values = memory.getListData(list(SONAR_KEYS + BUMPER_KEYS))
    return values[:len(SONAR_KEYS)], values[len(SONAR_KEYS):]


@contextmanager
def sonar_reader(delay=0.25):
    sonar = make_proxy("ALSonar")
    memory = make_proxy("ALMemory")
    name = "CourseworkSonar_{}".format(os.getpid())
    sonar.subscribe(name)
    try:
        time.sleep(delay)
        yield memory
    finally:
        sonar.unsubscribe(name)


@contextmanager
def camera_stream(proxy, name="CourseworkCamera"):
    subscriber = proxy.subscribeCamera(name, 0, 1, 13, 30)
    try:
        yield subscriber
    finally:
        proxy.unsubscribe(subscriber)


def bgr_frame(image):
    import numpy as np

    width, height, raw_pixels = image[0], image[1], image[6]
    return np.frombuffer(raw_pixels, dtype=np.uint8).reshape(height, width, 3)
