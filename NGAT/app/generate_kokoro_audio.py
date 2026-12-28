#!/usr/bin/env python3
"""
Generate high-quality Kokoro TTS dictation audio files for all passages in dictation_passages.json.
Outputs WAV files to app/audio/ (full paragraph + individual sentences) so dictation.html plays offline.
"""

import json
import re
import urllib.request
from pathlib import Path

import soundfile as sf
from kokoro_onnx import Kokoro

APP_DIR = Path(__file__).resolve().parent
PASSAGES_FILE = APP_DIR / "dictation_passages.json"
MODELS_DIR = APP_DIR / ".kokoro-models"
AUDIO_DIR = APP_DIR / "audio"

MODEL_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx"
VOICES_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin"

VOICE = "af_heart"  # Warm, clear American English voice ideal for kids
BASE_SPEED = 0.92


def ensure_file(url: str, dest: Path):
    if dest.exists() and dest.stat().st_size > 1000:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {dest.name}...")
    urllib.request.urlretrieve(url, str(dest))
    print(f"Saved {dest.name}")


def split_sentences(text: str) -> list[str]:
    parts = re.findall(r'[^.!?]+[.!?]+(?:\s*"|\s*”)?', text)
    return [p.strip() for p in parts] if parts else [text.strip()]


def main():
    model_path = MODELS_DIR / "kokoro-v1.0.onnx"
    voices_path = MODELS_DIR / "voices-v1.0.bin"
    ensure_file(MODEL_URL, model_path)
    ensure_file(VOICES_URL, voices_path)

    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    passages = json.loads(PASSAGES_FILE.read_text(encoding="utf-8"))

    print(f"Loading Kokoro model (voice={VOICE})...")
    kokoro = Kokoro(str(model_path), str(voices_path))

    for p in passages:
        pid = p["id"]
        text = p["text"]
        full_wav = AUDIO_DIR / f"{pid}_full.wav"
        if not full_wav.exists():
            print(f"Generating {full_wav.name} ({p['title']})...")
            samples, sr = kokoro.create(text, voice=VOICE, speed=BASE_SPEED, lang="en-us")
            sf.write(str(full_wav), samples, sr)

        for idx, sent in enumerate(split_sentences(text), start=1):
            sent_wav = AUDIO_DIR / f"{pid}_s{idx}.wav"
            if not sent_wav.exists():
                print(f"  Generating {sent_wav.name}...")
                samples, sr = kokoro.create(sent, voice=VOICE, speed=BASE_SPEED, lang="en-us")
                sf.write(str(sent_wav), samples, sr)

    print(f"\nDone! All Kokoro dictation audio files are ready in {AUDIO_DIR}")


if __name__ == "__main__":
    main()
