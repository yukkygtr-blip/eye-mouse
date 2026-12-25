# Eye Mouse

[日本語](README.md)

A tool for Windows and Mac that tracks your eyes with your computer's webcam to move the mouse cursor, and clicks when you nod.

Requirements: Windows 10 or 11 (64-bit), or a Mac with Apple silicon (M1 or later) and macOS 13 or later. Intel Macs are not supported.

The Mac version is experimental. Its cursor, clicks, keys and windows pass automated tests on macOS 15, but it has not yet been tried with a real camera and face.

**[Demo video (1:06, narrated, with captions)](demo/eye_mouse_demo_en.mp4)**

## Getting started

On the GitHub page, choose Code > Download ZIP, and extract the ZIP before you begin.

### Windows

1. Install [Python 3.10 or later (64-bit)](https://www.python.org/downloads/). In the installer, tick "Add python.exe to PATH".
2. Double-click `start.bat`. If you see "Windows protected your PC", choose More info > Run anyway. The first time, it downloads what it needs, including the face detection model (internet connection required).
3. To calibrate your gaze, look at each of the 9 dots until the next one appears (about 10 seconds). The result is saved, so next time the tool starts right away.

### Mac

1. Install [Python 3.10 or later](https://www.python.org/downloads/).
2. Open Terminal, type `bash ` (with a space at the end), drag `start.command` into the Terminal window, and press Return. The first time, it downloads what it needs, including the face detection model (internet connection required).
3. When your Mac asks for permission, turn on Terminal under both Accessibility and Camera in System Settings > Privacy & Security. Then repeat step 2.
4. Look at the 9 dots to calibrate, just as on Windows.

Turning on Accessibility also lets other programs you run in Terminal control your Mac. You can turn it off again when you are not using the tool. You can close the Terminal window that remains after you quit.

### Controls

The tool uses English or Japanese to match your system language. Press L on the calibration start screen or in the preview window to switch. Your choice is remembered.

| To do this | Do this |
|---|---|
| Move the cursor a long way | Look where you want to go |
| Fine-tune the position | Keep looking there, and turn your head slightly toward it |
| Left-click | Nod lightly once, as if saying "yes" (tilt your head down, then straight back up) |
| Move the cursor to the center of the screen | Press only Ctrl and Alt together, then let go (works in any app) |
| Pause or resume | F9 (works in any app) |
| Hide or show the preview window (the small one at the bottom right) | Shift+F9 (works in any app) |
| Recalibrate | Click the preview window, then press C |
| Measure the accuracy | Click the preview window, then press M |
| Change the cursor speed | Click the preview window, then press 1 (slow) to 9 (fast). The default is 5 |
| Switch between English and Japanese | Click the preview window, then press L |
| Quit | Click the preview window, then press Q (on Windows, you can also close it with the X button) |

On a Mac, use control for Ctrl and option for Alt. On a MacBook, hold fn while pressing F9 (fn+F9, fn+shift+F9).

- The click lands where the cursor was **just before you started to nod**. Nodding twice in a row still makes a single click.
- Use Ctrl+Alt when you lose sight of the cursor. Afterwards, it stays there while you look at the center, and moves again when you look elsewhere. This does not correct a gaze offset. To fix that, press C to recalibrate.
- While the preview window is hidden, moving with your eyes and clicking with a nod still work. To use keys such as C or Q, show the window first. The window is always visible when the tool starts.
- The cursor speed applies both to moving with your eyes and to fine-tuning with your head. Your choice is remembered.
- When you move your regular mouse, it takes priority and the tool rests for 1 second.

## Measuring the accuracy

Click the preview window and press M to measure how far off the gaze estimate is (about 30 seconds).

1. Set the distance from your eyes to the screen (↑↓) and the width of the screen (←→) to the values you measure with a ruler. The width starts with the value your computer reports, which can be wrong.
2. Press Space, and look at each of the 24 dots until the next one appears. If you look away early, that time is left out automatically.
3. The result appears. The error of each dot is calculated as an angle seen from your eyes and in cm on the screen. You see the median and the p90 (90% of the dots are within this error).

- This measures only the gaze estimate. In use, you can correct what remains with your head.
- The dots are not the 9 calibration dots. Their places and order change every time.
- Each result is added as a line to `accuracy.csv` in the `.eye_mouse` folder, with the time since calibration. Measure again later to see when you need to recalibrate.
- If you start the tool with `start.bat --record`, the numbers measured while you calibrate and measure (eye positions, eyelid opening, head direction and so on, but no pictures) are also kept, in `details.csv`. Use this to find out why the estimate is off.

## Troubleshooting

- **The cursor is far off**: Light your face from the front, sit 50–70 cm (20–28 in) from the screen, and recalibrate. Do the same after moving your seat or the camera.
- **Nods are missed, or clicks happen by themselves**: Change `nod_depth` (how deep, in degrees) and `nod_speed` (how fast) in `config.py`. Smaller values respond more easily. Larger values cause fewer false clicks. A very brief glance down at the keyboard (about 0.6 seconds) can count as a nod. Setting `nod_hold` to 0.35 makes this rarer, but slow nods are then missed more often.
- **The cursor is too fast or too slow**: Click the preview window and press 1 to 9. To change only the fine-tuning speed, change `head_gain` in `config.py`.
- **The cursor is restless**: Increase `jump_radius` in `config.py`.
- **The wrong camera is used**: Give its number, for example `start.bat --camera 1`. On a Mac, add ` --camera 1` before you press Return in step 2 of Getting started. A Mac may pick the camera of a nearby iPhone.
- **It does not work in certain apps**: Windows does not let the tool control apps that run as administrator.

## Limitations

- The gaze estimate is not exact. In the author's setup (one person, 45 cm from the screen), the median error in two measurements right after calibrating was 2–3 cm (0.8–1.2 in), and 90% of the dots were within 4–6 cm (1.6–2.4 in). It grows over time and when you sit differently, so press C to recalibrate when you notice it. To check your own setup, see "Measuring the accuracy" above. For small buttons, fine-tune with your head.
- Only the main monitor is supported. Right-click, double-click, drag and scroll are not available.

## Privacy

Camera images are processed only on your PC. They are never saved or sent. The tool uses the internet only for the first-time download.

MediaPipe, which detects your face, is fixed at version 0.10.32. **Please do not update it**: versions 1.0 and later send usage data to Google.

The only things saved are your calibration, your accuracy results, your language and speed choices, the face detection model and, only if you use `--record`, the measured numbers. They are all in the `.eye_mouse` folder in your home folder (on Windows, `C:\Users\<your name>\.eye_mouse`).

## Development

```
pip install -r requirements.txt pytest
python -m pytest
```

To rebuild the demo video (requires Node.js, Playwright and ffmpeg):

```
cd demo
npm install
python timeline.py en
npm run render en
```

The cursor motion in the video is computed by the tool's own controller (`controller.py`).

Use `ja` instead of `en` for the Japanese version. Scene times and narration are in `demo/scenes.en.json` and `demo/scenes.ja.json`, and
on-screen text is in `demo/words.js`. If you change the narration, first rebuild the voice with `python narration.py en MODEL_FOLDER`.
The voice is synthetic, made with [Supertonic 3](https://huggingface.co/Supertone/supertonic-3) (model under the OpenRAIL-M license)
running on sherpa-onnx. The model is not included in this repository.

## License

[MIT License](LICENSE). You may modify, redistribute and use it commercially. It comes with no warranty.
