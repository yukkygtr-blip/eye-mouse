"""調整できる値をここにまとめる。角度は度、時間は秒、「幅」は画面の横幅に対する割合。"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    # --- 視線での移動 ---
    gaze_min_cutoff: float = 0.8      # 小さいほど揺れにくく、遅れやすい
    gaze_beta: float = 0.004          # 大きいほど、素早い視線の移動に遅れず付いていく
    jump_radius: float = 0.12         # 視線がこれ以上離れたら、カーソルを視線の位置へ移す（幅）
    jump_hold: float = 0.10           # 離れた状態がこの時間続いたら移す
    jump_per_degree: float = 0.05     # 顔を動かすと視線の推定も少しずれる。1 度あたり、ここまでは無視する（幅）
    settle_radius: float = 0.02       # 視線の動きがこれより小さくなったら、微調整に切り替える（幅）
    settle_max: float = 0.8           # 落ち着かなくても、この時間で微調整に切り替える
    glide_time: float = 0.06          # カーソルの動きのなめらかさ。速さが 5 のときの値

    # --- カーソルの速さ（確認画面で 1〜9 を押して選ぶ。5 が標準） ---
    speed_step: float = 1.35          # 1 段階ごとに、速さがこの倍率で変わる

    # --- 顔の動きでの微調整 ---
    head_gain: float = 0.02           # 顔を 1 度動かしたときの移動量（幅）。速さが 5 のときの値
    head_min_cutoff: float = 1.0
    head_beta: float = 0.05

    # --- うなずきでのクリック ---
    nod_depth: float = 4.0            # この角度以上、下を向いたらうなずきとみなす
    nod_max_depth: float = 35.0
    nod_start_depth: float = 2.0      # うなずきの疑いを持ち、カーソルを止める角度
    nod_speed: float = 15.0           # うなずきとみなす速さ（度／秒）
    nod_max_time: float = 1.2         # 下を向き始めてから戻るまでの上限
    nod_hold: float = 0.5             # いちばん下を向いてから、この時間戻らなければ、うなずきではない
    nod_return: float = 0.4           # 深さのこの割合まで戻ったら、うなずき完了
    nod_rest: float = 0.8             # クリック後、次のうなずきを受け付けるまでの時間
    click_lookback: float = 0.10      # うなずき開始の、さらにこの時間だけ前の位置をクリックする

    # --- カーソルを止める場面 ---
    after_blink: float = 0.12         # まばたきのあと、動き出すまでの時間
    after_nod: float = 0.25           # うなずきのあと、動き出すまでの時間
    reset_hold: float = 1.0           # Ctrl+Alt で中央に戻したあと、目が中央に移るのを待つ時間
    manual_hold: float = 1.0          # 普通のマウスを動かしたあと、休む時間
    manual_distance: int = 3          # これ以上ずれたら、普通のマウスが動いたとみなす（px）
    face_lost: float = 0.3            # 顔がこの時間見えなければ、見失ったとみなす
