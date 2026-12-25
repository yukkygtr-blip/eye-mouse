import hashlib
import http.server
import socketserver
import threading

import numpy as np
import pytest

import tracker
from tracker import ensure_model, make_sample

W, H = 1280, 720
CALM = {"eyeBlinkLeft": 0.2, "eyeBlinkRight": 0.3}


def rotation(pitch=0.0, yaw=0.0):
    """MediaPipe の座標（x は画像の右、y は上、z はカメラ向き）での頭の姿勢。"""
    p, y = np.radians([pitch, -yaw])
    down = np.array([[1, 0, 0], [0, np.cos(p), -np.sin(p)], [0, np.sin(p), np.cos(p)]])
    turn = np.array([[np.cos(y), 0, np.sin(y)], [0, 1, 0], [-np.sin(y), 0, np.cos(y)]])
    m = np.eye(4)
    m[:3, :3] = turn @ down
    m[:3, 3] = (0, 0, -60)
    return m


def landmarks(iris=(0.0, 0.0)):
    """iris は、画像の右と下を正とした虹彩のずれ（目の幅に対する割合）。"""
    points = np.zeros((478, 3))
    for outer, inner, top, bottom, center, x in ((33, 133, 159, 145, 468, 560), (362, 263, 386, 374, 473, 680)):
        points[outer, :2], points[inner, :2] = (x, 300), (x + 40, 300)
        points[top, :2], points[bottom, :2] = (x + 20, 294), (x + 20, 306)
        points[center, :2] = x + 20 + 40 * iris[0], 300 + 40 * iris[1]
    points[:, :2] /= (W, H)
    return points


def sample(iris=(0, 0), **angles):
    return make_sample(landmarks(iris), rotation(**angles), CALM, W, H)


@pytest.mark.parametrize("pitch, yaw", [(0, 0), (12, 0), (-8, 0), (0, 15), (0, -15), (10, 20)])
def test_head_angles_are_positive_down_and_to_the_users_right(pitch, yaw):
    s = sample(pitch=pitch, yaw=yaw)
    assert (s.pitch, s.yaw) == pytest.approx((pitch, yaw), abs=0.5)


def test_iris_and_head_move_the_gaze_the_same_way():
    base = sample().features
    # カメラの画像は鏡ではないので、利用者の右は画像の左
    assert sample(iris=(-0.1, 0)).features[0] > base[0] + 5
    assert sample(yaw=10).features[3] > base[3] + 5
    assert sample(iris=(0, 0.1)).features[1] > base[1] + 5
    assert sample(pitch=10).features[4] > base[4] + 5
    # 目の動きと顔の向きは、互いに混ざらない
    assert sample(yaw=10, pitch=10).features[:3] == pytest.approx(base[:3])
    assert sample(iris=(-0.1, 0.1)).features[3:] == pytest.approx(base[3:])


def test_the_position_of_the_head_is_reported_as_the_user_sees_it():
    matrix = np.eye(4)
    matrix[:3, 3] = (-3, -5, -48)    # カメラの画像の左（利用者の右）、下、48 cm 先
    assert make_sample(landmarks(), matrix, CALM, W, H).head == (3, 5, 48)


def test_blink_is_the_average_of_both_eyes():
    assert sample().blink == pytest.approx(0.25)


@pytest.fixture
def server(monkeypatch):
    """body を返すサーバー。length を変えると、途中で切れたダウンロードになる。"""
    state = {"body": b"model" * 1000, "length": None, "hits": 0}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            state["hits"] += 1
            self.send_response(200)
            self.send_header("Content-Length", str(state["length"] or len(state["body"])))
            self.end_headers()
            self.wfile.write(state["body"])

        def log_message(self, *args):
            pass

    # HTTPServer は、起動時に自分の名前を調べるので、Mac では 30 秒以上かかることがある
    httpd = socketserver.TCPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    monkeypatch.setattr(tracker, "MODEL_SHA256", hashlib.sha256(state["body"]).hexdigest())
    state["url"] = f"http://127.0.0.1:{httpd.server_address[1]}/m"
    yield state
    httpd.shutdown()


def test_model_is_downloaded_once(server, tmp_path):
    path = tmp_path / "設定" / "model.task"
    ensure_model(path, server["url"])
    ensure_model(path, server["url"])
    assert path.read_bytes() == server["body"] and server["hits"] == 1


@pytest.mark.parametrize("body, length", [(b"model" * 500, 5000), (b"wrong" * 1000, None)])
def test_a_cut_off_or_wrong_download_leaves_no_file(server, tmp_path, body, length):
    server.update(body=body, length=length)
    path = tmp_path / "model.task"
    with pytest.raises(tracker.ModelError):
        ensure_model(path, server["url"])
    assert list(tmp_path.iterdir()) == []


def test_a_damaged_model_file_is_downloaded_again(server, tmp_path):
    path = tmp_path / "model.task"
    path.write_bytes(b"broken")
    ensure_model(path, server["url"])
    assert path.read_bytes() == server["body"]


def test_no_connection_is_reported(tmp_path):
    with pytest.raises(tracker.ModelError):
        ensure_model(tmp_path / "model.task", "http://127.0.0.1:9/m")
