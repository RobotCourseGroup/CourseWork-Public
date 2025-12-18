# -*- coding: utf-8 -*-
"""Recognize Pascal VOC object categories using MobileNet-SSD."""
from __future__ import print_function

import argparse
import os
import time

from .robot import bgr_frame, camera_stream, make_proxy

LABELS = (
    u"背景", u"飞机", u"自行车", u"鸟", u"船", u"瓶子", u"公交车", u"汽车",
    u"猫", u"椅子", u"牛", u"餐桌", u"狗", u"马", u"摩托车", u"人",
    u"盆栽", u"羊", u"沙发", u"火车", u"电视或显示器",
)


def model_path(variable, filename):
    configured = os.environ.get(variable)
    if configured:
        return configured
    local = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".models", filename)
    return local if os.path.isfile(local) else None


class ObjectRecognizer(object):
    def __init__(self, confidence=0.55):
        self.model_config = model_path("NAO_OBJECT_CONFIG", "deploy.prototxt")
        self.model_weights = model_path("NAO_OBJECT_WEIGHTS", "mobilenet_iter_73000.caffemodel")
        self.confidence = confidence
        self.network = None

    def detections(self, frame):
        import cv2

        if self.network is None:
            if not self.model_config or not self.model_weights:
                raise ValueError("Set NAO_OBJECT_CONFIG and NAO_OBJECT_WEIGHTS.")
            loader = getattr(cv2.dnn, "readNetFromCaffe", None)
            if loader is None:
                raise RuntimeError("MobileNet-SSD Caffe weights require OpenCV 4.x.")
            self.network = loader(self.model_config, self.model_weights)
        blob = cv2.dnn.blobFromImage(frame, 1.0 / 127.5, (300, 300), (127.5,) * 3)
        self.network.setInput(blob)
        for row in self.network.forward()[0, 0]:
            score = float(row[2])
            if not score >= self.confidence:
                continue
            index = int(row[1])
            if 0 < index < len(LABELS):
                yield index, score, tuple(float(value) for value in row[3:7])

    def detect(self, frame):
        best = {}
        for index, score, _ in self.detections(frame):
            best[index] = max(score, best.get(index, 0.0))
        ordered = sorted(best, key=lambda index: (-best[index], index))
        return [LABELS[index] for index in ordered[:3]]

    def path_obstructed(self, frame, direction):
        """Use bounding boxes in the lower travel corridor as a visual stop signal."""
        travel_left, travel_right = {
            "forward": (0.30, 0.70), "left": (0.0, 0.65), "right": (0.35, 1.0),
        }[direction]
        for _, _, box in self.detections(frame):
            x1, y1, x2, y2 = (min(1.0, max(0.0, value)) for value in box)
            overlap_width = min(x2, travel_right) - max(x1, travel_left)
            overlap_height = y2 - max(y1, 0.50)
            if (y2 >= 0.62 and overlap_width >= 0.05 and overlap_height >= 0.08
                    and overlap_width * overlap_height >= 0.015):
                return True
        return False

    def look(self):
        if not self.model_config or not self.model_weights:
            return u"请先配置物体识别模型。"
        camera = make_proxy("ALVideoDevice")
        with camera_stream(camera, "CourseworkObjects") as subscriber:
            for _ in range(5):
                image = camera.getImageRemote(subscriber)
                if image is not None:
                    labels = self.detect(bgr_frame(image))
                    if labels:
                        return u"我看到了{}。".format(u"、".join(labels))
                    return u"我没有识别到熟悉的物体。"
                time.sleep(0.1)
        return u"我暂时没有收到摄像头画面。"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", help="Local image to recognize without a robot")
    args = parser.parse_args()
    import cv2

    frame = cv2.imread(args.image)
    if frame is None:
        parser.error("could not open the image")
    recognizer = ObjectRecognizer()
    print(u"、".join(recognizer.detect(frame)) or u"没有识别到熟悉的物体。")


if __name__ == "__main__":
    main()
