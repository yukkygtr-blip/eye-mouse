"""scenes.<言語>.json の原稿を合成音声で読み上げ、動画の時刻に並べて narration.<言語>.m4a に書き出す。

使い方: pip install sherpa-onnx numpy && python narration.py ja|en モデルのフォルダ [録音のフォルダ]
モデルは Supertonic 3 を sherpa-onnx 用に変換したもの。録音のフォルダに <id>.wav があれば、それを使う。
"""
import json
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

HERE, RATE, SPEAKER = Path(__file__).parent, 44100, 0


def speaker(model, lang, speed):
    import sherpa_onnx as so
    files = dict(duration_predictor="duration_predictor.onnx", text_encoder="text_encoder.onnx", vector_estimator="vector_estimator.onnx",
                 vocoder="vocoder.onnx", tts_json="tts.json", unicode_indexer="unicode_indexer.bin", voice_style="voice.bin")
    config = so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(
        supertonic=so.OfflineTtsSupertonicModelConfig(**{k: str(model / v) for k, v in files.items()}), num_threads=2))
    tts, how = so.OfflineTts(config), so.GenerationConfig()
    how.sid, how.speed, how.num_steps, how.extra = SPEAKER, speed, 12, {"lang": lang}

    def say(text):
        sound = np.array(tts.generate(text, how).samples, np.float32)
        loud = np.flatnonzero(np.abs(sound) > 0.01)
        return sound[max(0, loud[0] - 1300):loud[-1] + 3500]
    return say


def read(path):
    with wave.open(str(path)) as f:
        assert (f.getframerate(), f.getnchannels(), f.getsampwidth()) == (RATE, 1, 2), path
        return np.frombuffer(f.readframes(f.getnframes()), "<i2").astype(np.float32) / 32768


def main():
    lang, model, takes = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]) if len(sys.argv) > 3 else None
    scenes, say = json.loads((HERE / f"scenes.{lang}.json").read_text(encoding="utf-8")), None
    track, free = np.zeros(int(scenes["times"]["length"] * RATE), np.float32), 0.0
    for line in scenes["voice"]:
        take = takes / f"{line['id']}.wav" if takes else None
        if take and take.exists():
            sound = read(take)
        else:
            say = say or speaker(model, lang, scenes["speed"])
            sound = say(line["text"])
        until = line["at"] + len(sound) / RATE
        print(f"{line['id']:7s} {line['at']:5.1f} - {until:5.1f}")
        if line["at"] < free or until > scenes["times"]["length"]:
            sys.exit(f"{line['id']} が前の文か動画の終わりに重なります。scenes.{lang}.json の時刻を直してください")
        start, free = int(line["at"] * RATE), until
        track[start:start + len(sound)] += sound
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "f32le", "-ar", str(RATE), "-ac", "1", "-i", "-",
                    "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "48000", "-c:a", "aac", "-b:a", "128k", str(HERE / f"narration.{lang}.m4a")],
                   input=track.tobytes(), check=True)


if __name__ == "__main__":
    main()
