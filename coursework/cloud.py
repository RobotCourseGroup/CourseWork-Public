# -*- coding: utf-8 -*-
"""Clients for the coursework cloud examples."""
from __future__ import print_function

import argparse
import datetime
import json
import os

from .robot import required_setting

FACE_URL = "https://api-cn.faceplusplus.com/facepp/v3/detect"
CHAT_URL = "https://api.deepseek.com/chat/completions"


def detect_face(image, landmarks=False):
    import requests

    fields = {
        "api_key": required_setting("FACEPP_API_KEY"),
        "api_secret": required_setting("FACEPP_API_SECRET"),
        "return_landmark": int(landmarks),
        "return_attributes": "gender,age",
    }
    response = requests.post(
        FACE_URL, data=fields, files={"image_file": ("image.jpg", image, "image/jpeg")}, timeout=15
    )
    response.raise_for_status()
    return response.json()


class DeepSeekChat(object):
    """Keep the last four completed turns in memory for one session."""

    def __init__(self):
        self.api_key = required_setting("DEEPSEEK_API_KEY")
        self.model = os.environ.get("DEEPSEEK_MODEL", "deepseek-v4-flash")
        self.history = []

    def reply(self, text):
        import requests

        current_time = datetime.datetime.now().strftime("%H:%M")
        system = {
            "role": "system",
            "content": u"你是 NAO 的语音助手。当前时间 {}。用简短、自然的中文回答。"
                       u"不要声称已经控制机器人的动作或看到了物体。".format(current_time),
        }
        user = {"role": "user", "content": text}
        payload = {
            "model": self.model,
            "messages": [system] + self.history + [user],
            "thinking": {"type": "disabled"},
            "max_tokens": 180,
        }
        headers = {"Authorization": "Bearer {}".format(self.api_key)}
        response = requests.post(CHAT_URL, headers=headers, json=payload, timeout=15)
        response.raise_for_status()
        answer = response.json()["choices"][0]["message"]["content"]
        if not answer or not answer.strip():
            raise ValueError("DeepSeek returned an empty reply.")
        answer = answer.strip()
        self.history = (self.history + [user, {"role": "assistant", "content": answer}])[-8:]
        return answer


def main():
    parser = argparse.ArgumentParser(description="Detect faces in a local image with Face++")
    parser.add_argument("image")
    args = parser.parse_args()
    with open(args.image, "rb") as image:
        result = detect_face(image, landmarks=True)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
