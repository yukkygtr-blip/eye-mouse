"""カメラ、マウス、キーボード、画面。OS ごとに違う部分は、windows.py と mac.py にある。"""
import sys
import time

import cv2

from language import text

WINDOWS, MAC = sys.platform == "win32", sys.platform == "darwin"
if MAC:
    from mac import (Hotkeys, Pointer, may_control, screen_size, screen_width_cm, show_app, stay_awake, use_real_pixels,
                     wait_for_camera, window_area)
else:
    from windows import (Hotkeys, Pointer, may_control, screen_size, screen_width_cm, show_app, stay_awake, use_real_pixels,
                         wait_for_camera, window_area)


class CameraError(Exception):
    pass


class AccessError(Exception):
    pass


class Camera:
    PATIENCE = 2.0    # 映像がこの時間届かなければ、途切れたとみなす

    def __init__(self, index):
        self._capture = self._open(index)
        if not self._capture.isOpened() and wait_for_camera():
            self._capture = self._open(index)
        self._capture.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        self._capture.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        self._capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        self._capture.set(cv2.CAP_PROP_FPS, 30)
        self._capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        if not self._capture.isOpened():
            raise CameraError(text("no_camera"))

    @staticmethod
    def _open(index):
        return cv2.VideoCapture(index, cv2.CAP_DSHOW if WINDOWS else cv2.CAP_AVFOUNDATION if MAC else cv2.CAP_ANY)

    def read(self):
        limit = time.monotonic() + self.PATIENCE
        while time.monotonic() < limit:
            ok, frame = self._capture.read()
            if ok and frame is not None:
                return frame
            time.sleep(0.03)
        raise CameraError(text("camera_stopped"))

    def close(self):
        self._capture.release()
