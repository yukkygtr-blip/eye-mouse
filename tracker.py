"""カメラの映像から、視線の推定に使う値と頭の角度を測る。処理はすべて PC の中で行う。"""
import hashlib
import math
import os
import ssl
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from language import text

MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/face_landmarker/"
             "face_landmarker/float16/1/face_landmarker.task")
MODEL_SHA256 = "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff"

# 画像の左側・右側にある目の、目尻と目頭（画像の左から右の順）、上まぶた、下まぶた、虹彩の中心
EYES = ((33, 133, 159, 145, 468), (362, 263, 386, 374, 473))
IRIS_REACH = 0.4    # 眼球の半径 ÷ 目の幅。虹彩のずれを目の角度に直すときに使う


class ModelError(Exception):
    pass


@dataclass(frozen=True)
class FaceSample:
    features: np.ndarray    # 視線の先（右・下、cm）と、目の開き
    yaw: float              # 頭の向き。利用者の右が正（度）
    pitch: float            # 頭の向き。下が正（度）
    blink: float            # 0 = 開いている、1 = 閉じている
    eye_points: np.ndarray  # 確認画面に描く点（px）
    head: tuple = (0.0, 0.0, 0.0)    # カメラから見た頭の位置（右・下・距離、cm）


def make_sample(landmarks, matrix, shapes, width, height):
    points = np.asarray(landmarks, float)[:, :2] * (width, height)
    matrix = np.asarray(matrix, float)
    # カメラの画像は鏡ではないので、利用者の右は画像の左（x の負の側）になる
    forward = matrix[:3, 2]
    yaw = -math.atan2(forward[0], forward[2])
    pitch = math.asin(float(np.clip(-forward[1], -1, 1)))
    right, down, distance = -matrix[0, 3], -matrix[1, 3], abs(matrix[2, 3])

    shifts, openings = [], []
    for start, end, top, bottom, iris in EYES:
        axis = points[end] - points[start]
        size = np.linalg.norm(axis) + 1e-9
        axis = axis / size
        offset = points[iris] - (points[start] + points[end]) / 2
        shifts.append((-(offset @ axis) / size, (offset @ (-axis[1], axis[0])) / size))
        openings.append(np.linalg.norm(points[top] - points[bottom]) / size)
    eye_right, eye_down = np.arcsin(np.clip(np.mean(shifts, axis=0) / IRIS_REACH, -0.95, 0.95))

    def reach(angle):
        return distance * math.tan(np.clip(angle, -1.2, 1.2))

    features = np.array([
        right + reach(yaw + eye_right),
        down + reach(pitch + eye_down),
        np.mean(openings),
    ])
    return FaceSample(features, math.degrees(yaw), math.degrees(pitch),
                      (shapes["eyeBlinkLeft"] + shapes["eyeBlinkRight"]) / 2, points[[i for eye in EYES for i in eye]],
                      (right, down, distance))


def _certificates():
    """Mac 版の Python は、通信相手を確かめるための証明書を持っていないことがあるので、certifi のものを使う。"""
    if sys.platform != "darwin":
        return None
    import certifi
    return ssl.create_default_context(cafile=certifi.where())


def ensure_model(path, url=MODEL_URL):
    """顔検出モデルを用意する。正しいファイルが既にあれば通信しない。"""
    path = Path(path)
    if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == MODEL_SHA256:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with urllib.request.urlopen(url, timeout=30, context=_certificates()) as response:
            data = response.read()
    except Exception as error:
        raise ModelError(text("no_model", error=error)) from error
    if hashlib.sha256(data).hexdigest() != MODEL_SHA256:
        raise ModelError(text("broken_model"))
    temporary = path.with_suffix(".tmp")
    temporary.write_bytes(data)
    os.replace(temporary, path)


class FaceTracker:
    def __init__(self, model_path):
        import mediapipe as mp
        from mediapipe.tasks.python import BaseOptions, vision
        self._mp = mp
        # パスで渡すと、日本語のユーザー名を含むフォルダで開けないことがあるため、中身を渡す
        self._landmarker = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_buffer=Path(model_path).read_bytes()),
            running_mode=vision.RunningMode.VIDEO, num_faces=1,
            output_face_blendshapes=True, output_facial_transformation_matrixes=True))
        self._stamp = -1

    def process(self, frame_bgr, t):
        height, width = frame_bgr.shape[:2]
        rgb = np.ascontiguousarray(frame_bgr[:, :, ::-1])
        self._stamp = max(self._stamp + 1, int(t * 1000))    # 時刻は必ず増えていなければならない
        result = self._landmarker.detect_for_video(
            self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb), self._stamp)
        if not result.face_landmarks:
            return None
        landmarks = [(p.x, p.y, p.z) for p in result.face_landmarks[0]]
        shapes = {c.category_name: c.score for c in result.face_blendshapes[0]}
        return make_sample(landmarks, result.facial_transformation_matrixes[0], shapes, width, height)

    def close(self):
        self._landmarker.close()
