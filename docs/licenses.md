# Licenses

Wake Clap's own code is MIT licensed (see [LICENSE](../LICENSE)). It ships no
third-party code, models or media: dependencies are installed by pip, and
models are downloaded to your machine on first use. Their licenses still
apply to you, and some restrict commercial use.

## Things to know

- **The default voice (`en_GB-alan-medium`) is not licensed for commercial
  use.** Its [model card](https://huggingface.co/rhasspy/piper-voices/blob/main/en/en_GB/alan/medium/MODEL_CARD)
  says the training data is "All rights reserved" (Mycroft AI). Fine for
  personal use; for anything else, pick another
  [Piper voice](https://huggingface.co/rhasspy/piper-voices) whose model
  card allows it, and set `voice` in the config file (`wake-clap voices`).
- **openWakeWord's pre-trained models, including "Hey Jarvis", are
  [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)**
  (non-commercial), per openWakeWord's README. The wake word is optional and
  off by default.
- **Piper is GPL-3.0.** Wake Clap imports it to speak. Installing both with pip
  is fine; anyone who bundles them together into one distributable (for
  example a PyInstaller build for winget) must meet the GPL for that bundle.
- **No music is included.** "Back In Black" is played from Spotify, YouTube
  or a browser, or from a copy you save yourself with `wake-clap
  download-music` for your own use (downloading is against YouTube's terms).
  `music/` and `voices/` are git-ignored, and CI checks no audio or model
  files are committed.

## Dependencies

| Package | License | Used for |
|---|---|---|
| numpy | BSD-3-Clause (and bundled MIT, Zlib, 0BSD, CC0) | audio math |
| piper-tts | GPL-3.0-or-later | reading answers aloud |
| onnxruntime | MIT | Piper, Silero VAD and wake word models |
| yt-dlp | Unlicense | entrance music from YouTube |
| pystray | LGPL-3.0 | tray icon |
| Pillow | MIT-CMU | tray icon images |
| python-xlib (Linux) | LGPL-2.1+ | tray icon on X11 |
| sounddevice (macOS, Windows) | MIT | microphone and speaker |
| pywinpty (Windows) | MIT | terminal relay |
| faster-whisper (optional) | MIT | local speech-to-text |
| ctranslate2 (optional) | MIT | Whisper inference |
| openwakeword (optional) | Apache-2.0 (code) | wake word |
| scipy, scikit-learn (optional) | BSD-3-Clause | openWakeWord |
| huggingface-hub, tokenizers, requests (optional) | Apache-2.0 | model downloads |
| tqdm (optional) | MPL-2.0 and MIT | download progress |

## Models downloaded on first use

| Model | License |
|---|---|
| Piper voice `en_GB-alan-medium` | all rights reserved, non-commercial (see above) |
| Whisper (`base.en` etc., via faster-whisper) | MIT |
| Silero VAD (bundled with faster-whisper) | MIT |
| openWakeWord models (`hey_jarvis`, melspectrogram, embedding) | CC BY-NC-SA 4.0 (embedding model based on Google's Apache-2.0 speech embedding) |

Checked December 2026. Licenses change: check the source before relying on
this for anything commercial.
