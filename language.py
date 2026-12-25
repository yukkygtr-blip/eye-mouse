"""画面に出す言葉。日本語と英語があり、L キーで切り替える。選んだ言語はファイルに残す。"""
import os
import sys

TEXTS = {
    "ja": {
        "about": "視線でカーソルを動かし、うなずきでクリックする。",
        "help_camera": "カメラの番号（既定は 0）",
        "help_calibrate": "保存した調整を使わず、調整からやり直す",
        "help_record": "調整と測定の間の計測値（数字だけ）を details.csv に残す",
        "preparing": "準備しています…",
        "cancelled": "調整を中止しました。",
        "started": "開始しました。F9 で一時停止、Ctrl+Alt でカーソルを中央へ戻し、Shift+F9 で確認画面を隠します（もう一度押すと出ます）。確認画面で 1〜9 を押すとカーソルの速さが変わり、L を押すと英語に切り替わり、Q を押すと終了します。",
        "no_camera": "カメラを開けません。次の点を確認してください。\n"
                     "  ・カメラがつながっているか\n"
                     "  ・Zoom や Teams など、ほかのアプリがカメラを使っていないか\n"
                     "  ・Windows の「設定 > プライバシーとセキュリティ > カメラ」で、デスクトップアプリに許可しているか\n"
                     "  ・カメラが複数あるときは、start.bat --camera 1 のように番号を変えてみる",
        "camera_stopped": "カメラの映像が途切れました。接続と、ほかのアプリが使っていないかを確認してください。",
        "no_model": "顔検出モデルをダウンロードできませんでした。インターネット接続を確認してください。\n（{error}）",
        "broken_model": "ダウンロードした顔検出モデルが壊れています。もう一度起動してください。",
        "cal_title": "視線の調整",
        "cal_what": "画面に出る 9 つの点を、それぞれ次の点が出るまで見つめてください（約 10 秒）。",
        "cal_how": "ふだんの姿勢で座り、頭はなるべく動かさず、次の点が出るまで見つめ続けます。",
        "cal_face": "顔が見えています",
        "cal_no_face": "顔が見えません。カメラの正面に座り、部屋を明るくしてください",
        "cal_start": "スペースキーかクリックで開始　　L: English　　Esc で中止",
        "cal_turn": "顔が見えません。カメラの正面を向いてください",
        "cal_done": "調整が終わりました",
        "cal_error": "視線のずれの目安: 画面の横幅の約 {share}%",
        "cal_good": "普通のカメラとして、想定どおりの精度です。",
        "cal_poor": "ずれが大きめです。顔に光を当て、画面から 50〜70 cm でやり直してみてください。",
        "cal_use": "スペースキーかクリックで使い始める　　R でやり直す　　Esc で中止",
        "acc_title": "精度の測定",
        "acc_what": "画面のあちこちに出る {count} 個の点を、次の点が出るまで見つめ続けてください（約 30 秒）。",
        "acc_setup": "画面までの距離: {distance:.0f} cm（↑↓ で変える）　　画面の横幅: {width:.0f} cm（←→ で変える）",
        "acc_how": "この 2 つを定規で測って合わせると、角度が正確になります。",
        "acc_used": "画面までの距離 {distance:.0f} cm、画面の横幅 {width:.0f} cm として計算",
        "acc_done": "測定が終わりました（{count} 点のうち {measured} 点を計測）",
        "acc_median": "ずれの中央値: {degrees:.1f}°（画面の上で {cm:.1f} cm）",
        "acc_p90": "90% の点は、ずれが {degrees:.1f}°（{cm:.1f} cm）以内（p90）",
        "acc_spread": "見つめている間のゆれ: {degrees:.1f}°",
        "acc_map": "白い点: 見つめた場所　　緑の線の先: 推定された場所",
        "acc_failed": "目が閉じて見える点が多く、測れませんでした。調整し直してみてください。",
        "acc_back": "スペースキーかクリックで戻る　　R でもう一度測る",
        "saved_accuracy": "結果を {file} に書き足しました。",
        "gaze": "視線で移動中",
        "fine": "微調整中（顔を少し動かす）",
        "nod": "うなずきを確認中",
        "blink": "停止中（まばたき）",
        "manual": "マウスを優先中",
        "no_face": "顔が見えません",
        "reset": "中央に戻しました",
        "paused": "一時停止中（F9 で再開）",
        "clicked": "クリックしました",
        "keys_1": "F9: 停止　Shift+F9: この窓を隠す",
        "keys_2": "Ctrl+Alt: 中央へ　C: 調整　Q: 終了",
        "keys_3": "1〜9: 速さ（いまは {speed}）　L: English",
        "keys_4": "M: 精度を測る",
    },
    "en": {
        "about": "Move the cursor with your eyes and click with a nod.",
        "help_camera": "camera number (default: 0)",
        "help_calibrate": "ignore the saved calibration and start with a new one",
        "help_record": "keep the numbers measured while calibrating and measuring in details.csv",
        "preparing": "Getting ready...",
        "cancelled": "Calibration was cancelled.",
        "started": "Started. Press F9 to pause, Ctrl+Alt to move the cursor to the center, or Shift+F9 to hide the preview window (press it again to bring it back). In the preview window, press 1-9 to set the cursor speed, L for Japanese or Q to quit.",
        "no_camera": "Cannot open the camera. Please check that:\n"
                     "  - the camera is connected\n"
                     "  - no other app, such as Zoom or Teams, is using it\n"
                     "  - desktop apps are allowed in Windows Settings > Privacy & security > Camera\n"
                     "  - the number is right, if you have several cameras (for example: start.bat --camera 1)",
        "camera_stopped": "The camera stopped sending pictures. Check its connection, and that no other app is using it.",
        "no_model": "Could not download the face detection model. Check your internet connection.\n({error})",
        "broken_model": "The downloaded face detection model is damaged. Please start the tool again.",
        "cal_title": "Calibrate your gaze",
        "cal_what": "Look at each of the 9 dots until the next one appears (about 10 seconds).",
        "cal_how": "Sit naturally, keep your head still, and look at each dot until the next.",
        "cal_face": "Your face is visible",
        "cal_no_face": "Cannot see your face. Sit in front of the camera and brighten the room",
        "cal_start": "Space or click: start    L: 日本語    Esc: cancel",
        "cal_turn": "Cannot see your face. Please face the camera",
        "cal_done": "Calibration complete",
        "cal_error": "Estimated gaze error: about {share}% of the screen width",
        "cal_good": "This is as accurate as expected for an ordinary webcam.",
        "cal_poor": "This is rather large. Try again with light on your face, 50-70 cm (20-28 in) away.",
        "cal_use": "Space or click: start using it    R: try again    Esc: cancel",
        "acc_title": "Measure the accuracy",
        "acc_what": "Look at each of the {count} dots until the next one appears (about 30 seconds).",
        "acc_setup": "Distance to the screen: {distance:.0f} cm (↑↓)    Screen width: {width:.0f} cm (←→)",
        "acc_how": "For correct angles, measure both with a ruler and set them with the arrow keys.",
        "acc_used": "Calculated for a distance of {distance:.0f} cm and a screen width of {width:.0f} cm",
        "acc_done": "Measurement complete ({measured} of {count} dots)",
        "acc_median": "Median error: {degrees:.1f}° ({cm:.1f} cm on the screen)",
        "acc_p90": "90% of the dots are within {degrees:.1f}° ({cm:.1f} cm) (p90)",
        "acc_spread": "Jitter while looking at a dot: {degrees:.1f}°",
        "acc_map": "White dots: where you looked    End of the green lines: the estimate",
        "acc_failed": "Your eyes looked closed at too many dots. Try calibrating again.",
        "acc_back": "Space or click: go back    R: measure again",
        "saved_accuracy": "The result was added to {file}.",
        "gaze": "Moving to your gaze",
        "fine": "Fine-tuning (move your head)",
        "nod": "Checking for a nod",
        "blink": "Holding (blink)",
        "manual": "Your mouse has priority",
        "no_face": "Cannot see your face",
        "reset": "Back to center",
        "paused": "Paused (F9 to resume)",
        "clicked": "Clicked",
        "keys_1": "F9: Pause   Shift+F9: Hide this window",
        "keys_2": "Ctrl+Alt: Center   C: Calibrate   Q: Quit",
        "keys_3": "1-9: Speed (now {speed})   L: 日本語",
        "keys_4": "M: Measure accuracy",
    },
}

# Mac で言い方が変わる言葉
MAC_TEXTS = {
    "ja": {
        "started": "開始しました。fn+F9 で一時停止、control+option でカーソルを中央へ戻し、fn+shift+F9 で確認画面を隠します（もう一度押すと出ます）。確認画面で 1〜9 を押すとカーソルの速さが変わり、L を押すと英語に切り替わり、Q を押すと終了します。",
        "no_access": "カーソルを動かすには、Mac の許可が必要です。\n"
                     "  1. 「システム設定 > プライバシーとセキュリティ > アクセシビリティ」を開く\n"
                     "  2. 一覧の「ターミナル」をオンにする\n"
                     "  3. もう一度 start.command を開く",
        "ask_camera": "「ターミナル」がカメラを使う許可を求める画面が出たら、「許可」を押してください。",
        "no_camera": "カメラを開けません。次の点を確認してください。\n"
                     "  ・「システム設定 > プライバシーとセキュリティ > カメラ」で、「ターミナル」がオンか\n"
                     "  ・Zoom や Teams など、ほかのアプリがカメラを使っていないか\n"
                     "  ・カメラが複数あるとき（iPhone のカメラも含む）は、start.command のあとに「 --camera 1」を付けて、番号を変えてみる",
        "paused": "一時停止中（fn+F9 で再開）",
        "keys_1": "fn+F9: 停止　fn+shift+F9: 隠す",
        "keys_2": "control+option: 中央へ　C: 調整　Q: 終了",
    },
    "en": {
        "started": "Started. Press fn+F9 to pause, control+option to move the cursor to the center, or fn+shift+F9 to hide the preview window (press it again to bring it back). In the preview window, press 1-9 to set the cursor speed, L for Japanese or Q to quit.",
        "no_access": "Your Mac must allow the tool to move the cursor.\n"
                     "  1. Open System Settings > Privacy & Security > Accessibility\n"
                     "  2. Turn on Terminal in the list\n"
                     "  3. Open start.command again",
        "ask_camera": "If your Mac asks whether Terminal can use the camera, click Allow.",
        "no_camera": "Cannot open the camera. Please check that:\n"
                     "  - Terminal is on in System Settings > Privacy & Security > Camera\n"
                     "  - no other app, such as Zoom or Teams, is using it\n"
                     "  - the number is right, if you have several cameras, an iPhone included (add ' --camera 1' after start.command)",
        "paused": "Paused (fn+F9 to resume)",
        "keys_1": "fn+F9: Pause   fn+shift+F9: Hide",
        "keys_2": "control+option: Center  C: Calibrate  Q: Quit",
    },
}

MAC = sys.platform == "darwin"
_current, _file = "ja", None


def system_language():
    """PC の表示言語が日本語なら "ja"、それ以外は "en"。"""
    if sys.platform == "win32":
        import ctypes
        japanese = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x11
    elif sys.platform == "darwin":
        import mac
        japanese = mac.preferred_language().startswith("ja")
    else:
        japanese = os.environ.get("LANG", "").startswith("ja")
    return "ja" if japanese else "en"


def start(file):
    """前に選んだ言語を使う。なければ PC の表示言語に合わせる。"""
    global _current, _file
    _file = file
    try:
        saved = file.read_text(encoding="ascii").strip()
    except (OSError, UnicodeDecodeError):
        saved = ""
    _current = saved if saved in TEXTS else system_language()


def switch():
    """日本語と英語を入れ替えて、次回のために残す。"""
    global _current
    _current = "en" if _current == "ja" else "ja"
    if _file is None:
        return
    try:
        _file.parent.mkdir(parents=True, exist_ok=True)
        _file.write_text(_current, encoding="ascii")
    except OSError:
        pass    # 残せなくても、今回の表示は切り替わる


def text(key, **values):
    words = MAC_TEXTS[_current].get(key) if MAC else None
    return (words or TEXTS[_current][key]).format(**values)
