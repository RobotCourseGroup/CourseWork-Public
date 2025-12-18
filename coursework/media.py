# -*- coding: utf-8 -*-
"""Camera preview, capture, and FTP transfer examples."""
from __future__ import print_function

import argparse
from contextlib import closing, contextmanager
from ftplib import FTP
import os
import time

from .robot import bgr_frame, camera_stream, make_proxy, required_setting, robot_host, say

CAMERA_DIRECTORY = "/recordings/cameras"
PHOTO_NAME = "photo1.jpg"


def capture(name):
    camera = make_proxy("ALPhotoCapture")
    directory = os.environ.get("NAO_CAMERA_DIRECTORY", "/home/nao" + CAMERA_DIRECTORY)
    return camera.takePicture(directory, name)


@contextmanager
def ftp_session():
    user = required_setting("NAO_FTP_USER")
    password = required_setting("NAO_FTP_PASSWORD")
    with closing(FTP(robot_host(), timeout=15)) as ftp:
        ftp.login(user, password)
        yield ftp


def download(remote_path, local_path):
    with ftp_session() as ftp:
        with open(local_path, "wb") as destination:
            ftp.retrbinary("RETR " + remote_path, destination.write)


def preview():
    import cv2

    proxy = make_proxy("ALVideoDevice")
    try:
        with camera_stream(proxy) as subscriber:
            while True:
                image = proxy.getImageRemote(subscriber)
                if image is not None:
                    cv2.imshow("NAO Camera", bgr_frame(image))
                else:
                    time.sleep(0.02)
                if cv2.waitKey(1) & 0xff == ord("q"):
                    break
    finally:
        cv2.destroyAllWindows()


def main():
    parser = argparse.ArgumentParser(description="NAO camera and photo transfer")
    commands = parser.add_subparsers(dest="action")
    commands.add_parser("preview")
    photo = commands.add_parser("capture")
    photo.add_argument("--name", default=PHOTO_NAME)
    copy = commands.add_parser("download")
    copy.add_argument("output")
    copy.add_argument("--remote", default=CAMERA_DIRECTORY + "/" + PHOTO_NAME)
    copy.add_argument("--speak", action="store_true")
    args = parser.parse_args()
    if args.action == "preview":
        preview()
    elif args.action == "capture":
        print(capture(args.name))
    elif args.action == "download":
        download(args.remote, args.output)
        if args.speak:
            say(make_proxy("ALTextToSpeech"), "The picture has been downloaded.")
    else:
        parser.error("choose an action")


if __name__ == "__main__":
    main()
