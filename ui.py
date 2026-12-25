"""調整と精度の測定の画面と、確認用の小さな窓。"""
import glob
import os
import time
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import accuracy
import language
from controller import SPEEDS
from devices import MAC, screen_width_cm, show_app, window_area
from gaze import GazeModel, steady
from language import text

BACK, WHITE, GRAY = (32, 28, 26), (245, 245, 245), (150, 150, 150)
GREEN, YELLOW, RED, BLUE = (120, 220, 120), (80, 210, 250), (90, 90, 240), (240, 190, 90)    # OpenCV の色は BGR
SPACE, ESC = 32, 27
LANGUAGE_KEYS = (ord("l"), ord("L"))
AGAIN_KEYS = (ord("r"), ord("R"))
SPEED_KEYS = [ord(str(level)) for level in SPEEDS]
# 矢印キーの番号（Windows、Linux、Mac の順）と、その向き（右、上）
ARROWS = {code: way for codes, way in (((0x260000, 65362, 63232), (0, 1)), ((0x280000, 65364, 63233), (0, -1)),
                                       ((0x250000, 65361, 63234), (-1, 0)), ((0x270000, 65363, 63235), (1, 0))) for code in codes}


@lru_cache
def _font(size):
    fonts = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    names = [os.path.join(fonts, n) for n in ("YuGothM.ttc", "meiryo.ttc", "msgothic.ttc")]
    names += glob.glob("/System/Library/Fonts/*W3.ttc")    # Mac のヒラギノ角ゴシック
    for path in names + sorted(glob.glob("/usr/share/fonts/**/ipag.ttf", recursive=True)):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


@lru_cache(maxsize=128)
def _text_mask(words, size):
    left, top, right, bottom = _font(size).getbbox(words)
    mask = Image.new("L", (max(1, right), bottom + size // 4))
    ImageDraw.Draw(mask).text((0, 0), words, fill=255, font=_font(size))
    return np.asarray(mask, np.float32)[:, :, None] / 255


def draw_text(image, words, x, y, size, color=WHITE, center=False):
    """OpenCV の文字描画は日本語に対応しないため、Pillow で描いて重ねる。"""
    mask = _text_mask(words, size)
    if center:
        x -= mask.shape[1] // 2
    x, y = max(0, int(x)), max(0, int(y))
    mask = mask[:image.shape[0] - y, :image.shape[1] - x]
    area = image[y:y + mask.shape[0], x:x + mask.shape[1]]
    area[:] = (area * (1 - mask) + np.array(color, np.float32) * mask).astype(np.uint8)


def _close_window(name):
    try:
        cv2.destroyWindow(name)
    except cv2.error:
        pass    # 利用者が × で閉じた窓は、もうない
    cv2.waitKey(1)


def _closed(name):
    """利用者が × で窓を閉じたか。Mac の窓には × がなく、しまっただけでも「見えない」と報告される。"""
    return not MAC and cv2.getWindowProperty(name, cv2.WND_PROP_VISIBLE) < 1


def _camera_view(frame, sample, width):
    """鏡のように左右を反転した、小さな映像。"""
    height = round(frame.shape[0] * width / frame.shape[1])
    view = cv2.resize(frame, (width, height), interpolation=cv2.INTER_AREA)[:, ::-1].copy()
    if sample is not None:
        for x, y in sample.eye_points * (width / frame.shape[1]):
            cv2.circle(view, (int(width - 1 - x), int(y)), 1, GREEN, -1, cv2.LINE_AA)
    return view


class _DotScreen:
    """全画面に点を 1 つずつ出し、それを見つめている間の計測値を集める。"""

    MOVE_TIME = 0.5     # 点が移ってから、計測を始めるまで
    LOOK_TIME = 0.45    # 続けて見つめている時間がこれだけたまったら、次の点へ進む。長く待つと、目が点から離れてしまう
    GIVE_UP = 2.0       # たまらなくても、点が移ってからこの時間で進む
    ENOUGH = 8          # 1 つの点に必要な、見つめている間の計測の数

    def __init__(self, camera, tracker, screen, recorder=None):
        self.recorder = recorder
        self.camera, self.tracker = camera, tracker
        self.screen = screen
        self.left, self.top, self.width, self.height = 0, 0, *screen
        self.size = max(18, self.height // 36)
        self.clicked = False
        self.arrow = (0, 0)
        cv2.namedWindow(self.WINDOW, cv2.WINDOW_NORMAL)
        # 全画面は窓のあるモニターで開くため、先に主モニターへ移しておく
        cv2.moveWindow(self.WINDOW, 0, 0)
        cv2.resizeWindow(self.WINDOW, self.width, self.height)
        cv2.setWindowProperty(self.WINDOW, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
        if not MAC:    # Mac の全画面は専用の画面になるので、いらない
            cv2.setWindowProperty(self.WINDOW, cv2.WND_PROP_TOPMOST, 1)
        cv2.setMouseCallback(self.WINDOW, self._on_mouse)

    def _on_mouse(self, event, *_):
        self.clicked = self.clicked or event == cv2.EVENT_LBUTTONUP

    def fit(self):
        """窓が実際に表示されている範囲に合わせる。画面に切り欠きのある Mac では、全画面でも上端まで届かない。"""
        left, top, width, height = area = window_area(self.WINDOW, self.screen)
        # Mac の全画面は、窓が広がりながら動いて切り替わる。途中の位置は使わない
        settled = (width >= 0.8 * self.screen[0] and height >= 0.8 * self.screen[1] and left >= 0 and top >= 0
                   and left + width <= self.screen[0] and top + height <= self.screen[1])
        self.left, self.top, self.width, self.height = area if settled else (0, 0, *self.screen)

    def on_screen(self, point):
        return point[0] + self.left, point[1] + self.top

    def canvas(self):
        return np.full((self.height, self.width, 3), BACK, np.uint8)

    def measure(self):
        frame, t = self.camera.read(), time.monotonic()
        return frame, self.tracker.process(frame, t), t

    def show(self, image):
        """押されたキーを返す。クリックはスペースキーと同じ扱い。窓を閉じたら中止とみなす。"""
        cv2.imshow(self.WINDOW, image)
        code = cv2.waitKeyEx(1)
        self.arrow = ARROWS.get(code) or ARROWS.get(code & 0xFFFF) or (0, 0)    # Linux では、上の桁に修飾キーが入る
        key = 0 if any(self.arrow) else code & 0xFF
        if self.clicked:
            self.clicked, key = False, SPACE
        if _closed(self.WINDOW):
            return ESC
        return key

    def lines(self, image, top, lines):
        for i, (words, color) in enumerate(lines):
            draw_text(image, words, self.width // 2, top + int(i * self.size * 1.8), self.size, color, center=True)

    def introduce(self):
        while True:
            frame, sample, _ = self.measure()
            self.fit()
            image = self.canvas()
            self.lines(image, int(self.height * 0.12), self.opening())
            view = _camera_view(frame, sample, min(480, self.width // 3))
            x, y = (self.width - view.shape[1]) // 2, int(self.height * 0.36)
            view = view[:self.height - y]
            image[y:y + view.shape[0], x:x + view.shape[1]] = view
            found = sample is not None
            self.lines(image, int(self.height * 0.80), [
                (text("cal_face" if found else "cal_no_face"), GREEN if found else RED),
                (text("cal_start"), WHITE if found else GRAY),
            ])
            key = self.show(image)
            if key == ESC:
                return False
            if key in LANGUAGE_KEYS:
                language.switch()
            if key == SPACE and found:
                return True
            self.adjust(*self.arrow)

    def adjust(self, right, up):
        """最初の画面で矢印キーが押されたとき。"""

    def watch(self, point):
        """1 つの点を見つめてもらい、その間の計測値とまばたきの値を返す。中止なら None。"""
        features, blink, times, elapsed, last = [], [], [], 0.0, None
        looking, looked = slice(0, 0), 0.0
        while (looked < self.LOOK_TIME and elapsed < self.GIVE_UP) or looking.stop - looking.start < self.ENOUGH:
            _, sample, t = self.measure()
            if sample is not None and last is not None:
                elapsed += min(t - last, 0.2)    # 顔が見えない間は、時間を進めない
                if self.recorder:
                    self.recorder.add(self.KIND, self.on_screen(point), elapsed, sample)
                if elapsed >= self.MOVE_TIME:
                    features.append(sample.features)
                    blink.append(sample.blink)
                    times.append(elapsed)
                    looking = steady(features)
                    looked = times[looking.stop - 1] - times[looking.start]
            last = t if sample is not None else None
            image = self.canvas()
            center = tuple(int(v) for v in point)
            progress = min(1.0, looked / self.LOOK_TIME)
            radius = int(self.height * (0.035 - 0.02 * progress))
            cv2.circle(image, center, radius, YELLOW if progress == 0 else GREEN, 3, cv2.LINE_AA)
            cv2.circle(image, center, 6, WHITE, -1, cv2.LINE_AA)
            if sample is None:
                self.lines(image, int(self.height * 0.62), [(text("cal_turn"), RED)])
            if self.show(image) == ESC:
                return None
        return features[looking], blink[looking]

    def collect(self, count):
        """点を順に見つめてもらい、点ごとの (画面での位置, 計測値, まばたきの値) を返す。中止なら None。"""
        seen = []
        try:
            for i in range(count):
                self.fit()
                point = self.points()[i]
                watched = self.watch(point)
                if watched is None:
                    return None
                seen.append((self.on_screen(point), *watched))
            return seen
        finally:
            if self.recorder:
                self.recorder.save()

    def answer(self, image, choices):
        """結果の画面を出したまま、choices のどれかのキーが押されるのを待つ。"""
        while True:
            self.camera.read()    # 古い映像をためない
            key = self.show(image)
            if key in choices:
                return key


class _CalibrationScreen(_DotScreen):
    WINDOW, KIND = "Eye Mouse - Calibration", "calibration"
    MARGIN = 0.08       # 点を置く位置の、画面の端からの割合

    def opening(self):
        return [(text("cal_title"), WHITE), (text("cal_what"), WHITE), (text("cal_how"), GRAY)]

    def points(self):
        near, far = self.MARGIN, 1 - self.MARGIN
        rows = [[(x, y) for x in (near, 0.5, far)] for y in (near, 0.5, far)]
        rows[1].reverse()    # 視線の移動が短くなるよう、折り返しながら進む
        return [(x * self.width, y * self.height) for row in rows for x, y in row]

    def confirm(self, model):
        """結果を示す。True = 使う、False = やり直す、None = 中止。"""
        share = model.error / self.screen[0]
        good = share < 0.12
        image = self.canvas()
        self.lines(image, int(self.height * 0.36), [
            (text("cal_done"), WHITE),
            (text("cal_error", share=round(share * 100)), GREEN if good else YELLOW),
            (text("cal_good" if good else "cal_poor"), GRAY),
            (text("cal_use"), WHITE),
        ])
        return {SPACE: True, ESC: None}.get(self.answer(image, (SPACE, ESC, *AGAIN_KEYS)), False)

    def run(self):
        while self.introduce():
            seen = self.collect(9)
            if seen is None:
                return None
            model = GazeModel.fit(*zip(*seen), self.screen, screen_width_cm())
            answer = self.confirm(model)
            if answer is None:
                return None
            if answer:
                return model
        return None


def calibrate(camera, tracker, screen, recorder=None):
    """9 点を見つめてもらって、視線の推定を調整する。中止されたら None。"""
    window = _CalibrationScreen(camera, tracker, screen, recorder)
    try:
        return window.run()
    finally:
        _close_window(window.WINDOW)


class _AccuracyScreen(_DotScreen):
    WINDOW, KIND = "Eye Mouse - Accuracy", "accuracy"
    DISTANCE, SCREEN_WIDTH = 60, 34.0    # 最初に示す値（cm）。横幅は、OS に聞いてもわからないときだけ使う

    def __init__(self, camera, tracker, screen, model, recorder=None):
        super().__init__(camera, tracker, screen, recorder)
        self.model = model
        self.distance, self.cm = self.DISTANCE, screen_width_cm() or self.SCREEN_WIDTH
        self.spots = []

    def opening(self):
        return [(text("acc_title"), WHITE), (text("acc_what", count=accuracy.COUNT), WHITE),
                (text("acc_setup", distance=self.distance, width=self.cm), YELLOW), (text("acc_how"), GRAY)]

    def adjust(self, right, up):
        self.distance = min(200, max(20, self.distance + up))
        self.cm = min(300, max(10, self.cm + right))

    def points(self):
        return [(x * self.width, y * self.height) for x, y in self.spots]

    def explain(self, result, setup):
        """結果を示す。もう一度測るなら True。"""
        image = self.canvas()
        if result is None:
            self.lines(image, int(self.height * 0.40), [(text("acc_failed"), YELLOW), (text("acc_back"), WHITE)])
        else:
            self.lines(image, int(self.height * 0.05), [
                (text("acc_done", count=result.shown, measured=result.measured), WHITE),
                (text("acc_median", degrees=result.median_deg, cm=result.median_cm), GREEN),
                (text("acc_p90", degrees=result.p90_deg, cm=result.p90_cm), GREEN),
                (text("acc_spread", degrees=result.spread_deg), GRAY),
                (text("acc_used", distance=setup.distance, width=setup.width), GRAY),
            ])
            self.draw_map(image, result.dots)
            self.lines(image, int(self.height * 0.88), [(text("acc_map"), GRAY), (text("acc_back"), WHITE)])
        return self.answer(image, (SPACE, ESC, *AGAIN_KEYS)) in AGAIN_KEYS

    def draw_map(self, image, dots):
        """画面を小さくした図に、見つめた場所と推定された場所を描く。"""
        height = int(self.height * 0.50)
        scale = height / self.screen[1]
        left, top = (self.width - int(self.screen[0] * scale)) // 2, int(self.height * 0.35)
        cv2.rectangle(image, (left, top), (self.width - left, top + height), GRAY, 1)
        for target, guess in dots:
            (x, y), end = ((int(left + p[0] * scale), int(top + p[1] * scale)) for p in (target, guess))
            cv2.line(image, (x, y), end, GREEN, 2, cv2.LINE_AA)
            cv2.circle(image, (x, y), 5, WHITE, -1, cv2.LINE_AA)

    def run(self, done):
        while self.introduce():
            setup = accuracy.Setup(self.screen, self.distance, self.cm)
            self.spots = accuracy.spots(np.random.default_rng())
            seen = self.collect(accuracy.COUNT)
            if seen is None:
                return None
            result = accuracy.summarize(
                [(spot, [self.model.predict(f) for f in features], [self.model.eyes_closed(*pair) for pair in zip(features, blink)])
                 for spot, features, blink in seen], setup)
            if result is not None:
                done(result, setup)
            if not self.explain(result, setup):
                return result and (result, setup)
        return None


def measure_accuracy(camera, tracker, screen, model, done, recorder=None):
    """24 の点を見つめてもらって、視線の推定のずれを測る。測れるたびに done(結果, 条件) を呼ぶ。"""
    window = _AccuracyScreen(camera, tracker, screen, model, recorder)
    try:
        return window.run(done)
    finally:
        _close_window(window.WINDOW)


class Preview:
    WINDOW = "Eye Mouse"
    WIDTH = 360
    BAR = 128
    COLORS = {"gaze": GREEN, "fine": GREEN, "nod": YELLOW, "blink": GRAY, "manual": BLUE, "no_face": RED,
              "reset": GREEN, "paused": YELLOW, "clicked": YELLOW}

    def __init__(self, screen):
        self._screen = screen
        self._opened = False
        self._hidden = False
        self._clicked_at = float("-inf")

    def toggle(self):
        """窓を隠す。隠れていれば、また出す。"""
        self._hidden = not self._hidden
        if self._hidden:
            self.close()
        show_app(not self._hidden)

    def show(self, frame, sample, mode, clicked, t, speed):
        """押されたキーの意味を "" / "quit" / "calibrate" / "accuracy" / "language" / "1"〜"9"（速さ）で返す。"""
        if self._hidden:
            cv2.waitKey(1)    # 窓がなくても OS からの連絡には応える。放っておくと「応答なし」とみなされる
            return ""
        if self._opened and _closed(self.WINDOW):
            return "quit"
        view = _camera_view(frame, sample, self.WIDTH)
        image = np.vstack([view, np.full((self.BAR, self.WIDTH, 3), BACK, np.uint8)])
        if clicked:
            self._clicked_at = t
        state = "clicked" if t - self._clicked_at < 0.5 else mode
        draw_text(image, text(state), 10, view.shape[0] + 6, 18, self.COLORS[state])
        draw_text(image, text("keys_1"), 10, view.shape[0] + 36, 14, GRAY)
        draw_text(image, text("keys_2"), 10, view.shape[0] + 58, 14, GRAY)
        draw_text(image, text("keys_3", speed=speed), 10, view.shape[0] + 80, 14, GRAY)
        draw_text(image, text("keys_4"), 10, view.shape[0] + 102, 14, GRAY)
        if not self._opened:
            cv2.namedWindow(self.WINDOW, cv2.WINDOW_AUTOSIZE | cv2.WINDOW_GUI_NORMAL)
            cv2.moveWindow(self.WINDOW, self._screen[0] - self.WIDTH - 30, self._screen[1] - image.shape[0] - 120)
            cv2.setWindowProperty(self.WINDOW, cv2.WND_PROP_TOPMOST, 1)
            self._opened = True
        cv2.imshow(self.WINDOW, image)
        key = cv2.waitKey(1) & 0xFF
        if key in (ESC, ord("q"), ord("Q")):
            return "quit"
        if key in LANGUAGE_KEYS:
            return "language"
        if key in SPEED_KEYS:
            return chr(key)
        if key in (ord("m"), ord("M")):
            return "accuracy"
        return "calibrate" if key in (ord("c"), ord("C")) else ""

    def close(self):
        if self._opened:
            _close_window(self.WINDOW)
            self._opened = False
