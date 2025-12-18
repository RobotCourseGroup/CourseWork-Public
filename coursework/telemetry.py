# -*- coding: utf-8 -*-
"""Sonar and UDP status-sharing exercises."""
from __future__ import print_function

import argparse
from contextlib import closing
import json
import socket
import time

from .robot import make_proxy, read_sonar, say, sonar_reader


def sonar_demo(peer=None, watch=False, avoid=False):
    tts = make_proxy("ALTextToSpeech", peer) if peer else None
    if tts:
        tts.setLanguage("Chinese")
    motion = make_proxy("ALMotion") if avoid else None
    with sonar_reader() as memory:
        try:
            while True:
                left, right = read_sonar(memory)
                report = u"左声纳距离 {:.2f} 米，右声纳距离 {:.2f} 米。".format(left, right)
                print(report)
                if tts:
                    say(tts, report)
                if avoid:
                    if min(left, right) <= 0.4:
                        motion.stopMove()
                        if min(left, right) <= 0.3:
                            motion.moveTo(-0.1, 0, 0)
                        motion.moveTo(0.5, 0, 0.314159)
                        return
                    motion.moveToward(0.2, 0, 0)
                elif not watch:
                    return
                time.sleep(1)
        finally:
            if motion:
                motion.stopMove()


def send_status(destination, port, robot_id):
    memory = make_proxy("ALMemory")
    with closing(socket.socket(socket.AF_INET, socket.SOCK_DGRAM)) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        while True:
            message = {
                "robot_id": robot_id,
                "ts": time.time(),
                "battery": memory.getData("Device/SubDeviceList/Battery/Charge/Sensor/Value"),
                "touched": bool(memory.getData("Device/SubDeviceList/Head/Touch/Front/Sensor/Value")),
            }
            sock.sendto(json.dumps(message).encode("utf-8"), (destination, port))
            time.sleep(0.5)


def decode_status(packet):
    value = json.loads(packet.strip(b"\x00 \r\n\t").decode("utf-8"))
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object")
    robot_id = value.get("robot_id", "Unknown")
    touched = value.get("touched", False)
    battery = value.get("battery", 0)
    if not isinstance(touched, bool):
        raise ValueError("Expected a boolean touched field")
    if isinstance(battery, bool) or not isinstance(battery, (int, float)):
        raise ValueError("Expected a numeric battery field")
    return robot_id, battery, touched


def receive_status(host, port, speak):
    tts = make_proxy("ALTextToSpeech") if speak else None
    if tts:
        tts.setLanguage("Chinese")
    last_touched = {}
    with closing(socket.socket(socket.AF_INET, socket.SOCK_DGRAM)) as sock:
        sock.bind((host, port))
        while True:
            packet, sender = sock.recvfrom(4096)
            try:
                robot_id, battery, touched = decode_status(packet)
            except ValueError:
                continue
            print(u"[{}] ID:{}  电量:{:.2f}  触摸:{}".format(sender[0], robot_id, battery, touched))
            key = sender[0], sender[1]
            if tts and touched and not last_touched.get(key):
                say(tts, u"别摸我的同伴")
            last_touched[key] = touched


def main():
    parser = argparse.ArgumentParser(description="NAO sonar and UDP telemetry")
    commands = parser.add_subparsers(dest="action")
    sonar = commands.add_parser("sonar")
    sonar.add_argument("--peer", help="Optional NAO host for speech output")
    mode = sonar.add_mutually_exclusive_group()
    mode.add_argument("--watch", action="store_true")
    mode.add_argument("--avoid", action="store_true")
    sender = commands.add_parser("send")
    sender.add_argument("--destination", default="<broadcast>")
    sender.add_argument("--port", type=int, default=9999)
    sender.add_argument("--robot-id", default="robot")
    receiver = commands.add_parser("receive")
    receiver.add_argument("--bind", default="0.0.0.0")
    receiver.add_argument("--port", type=int, default=9999)
    receiver.add_argument("--speak", action="store_true")
    args = parser.parse_args()
    try:
        if args.action == "sonar":
            sonar_demo(args.peer, args.watch, args.avoid)
        elif args.action == "send":
            send_status(args.destination, args.port, args.robot_id)
        elif args.action == "receive":
            receive_status(args.bind, args.port, args.speak)
        else:
            parser.error("choose an action")
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
