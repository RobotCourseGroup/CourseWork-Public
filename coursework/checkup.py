"""Check SDK service connectivity and optionally exercise robot hardware."""
from __future__ import print_function

import argparse
import os
import time

from .media import CAMERA_DIRECTORY, PHOTO_NAME, capture, download, ftp_session
from .robot import make_proxy, required_setting, robot_host, robot_port

SERVICES = (
    "ALMotion", "ALRobotPosture", "ALTextToSpeech", "ALAudioDevice", "ALAudioPlayer",
    "ALAudioRecorder", "ALSoundDetection", "ALSoundLocalization", "ALSpeechRecognition",
    "ALAnimatedSpeech", "ALPhotoCapture", "ALVideoDevice", "ALVideoRecorder",
    "ALRedBallDetection", "ALVisionRecognition", "ALLocalization", "ALMemory", "ALSonar",
)


def add_arguments(parser):
    parser.add_argument("--walk", action="store_true", help="Run a short motion test")
    parser.add_argument("--ftp-list", action="store_true")
    parser.add_argument("--photo-output", help="Capture a photo, then download it to this path")


def run(args, parser):
    host = robot_host()
    try:
        port = robot_port()
        if not 1 <= port <= 65535:
            raise ValueError("NAO_PORT must be between 1 and 65535.")
        if args.ftp_list or args.photo_output:
            required_setting("NAO_FTP_USER")
            required_setting("NAO_FTP_PASSWORD")
    except ValueError as error:
        parser.error(str(error))

    print("Checking NAOqi at {}:{}".format(host, port))
    proxies = {}
    for name in SERVICES:
        try:
            proxies[name] = make_proxy(name, host, port)
        except ImportError:
            parser.exit(1, "NAOqi Python SDK is unavailable in this interpreter.\n")
        except RuntimeError as error:
            print("{}: {}".format(name, error))
        else:
            print("{}: OK".format(name))

    if args.walk:
        if "ALMotion" not in proxies or "ALRobotPosture" not in proxies:
            parser.exit(1, "The walk check requires ALMotion and ALRobotPosture.\n")
        motion = proxies["ALMotion"]
        posture = proxies["ALRobotPosture"]
        motion.wakeUp()
        try:
            posture.goToPosture("Stand", 1.0)
            time.sleep(3)
            motion.moveTo(0.5, 0.0, 0.0)
        finally:
            motion.stopMove()
            motion.rest()
    if args.ftp_list:
        with ftp_session() as ftp:
            ftp.dir()
    if args.photo_output:
        if "ALPhotoCapture" not in proxies:
            parser.exit(1, "The photo check requires ALPhotoCapture.\n")
        capture(PHOTO_NAME)
        directory = os.environ.get("NAO_FTP_CAMERA_DIRECTORY", CAMERA_DIRECTORY)
        download(directory.rstrip("/") + "/" + PHOTO_NAME, args.photo_output)
    return 0 if len(proxies) == len(SERVICES) else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_arguments(parser)
    return run(parser.parse_args(), parser)


if __name__ == "__main__":
    raise SystemExit(main())
