#!/bin/bash
set -e
cd "$(dirname "$0")"

# Find Python 3.10+ (required by kokoro-onnx)
PY_BIN=""
for candidate in python3.12 python3.11 python3.10 /opt/homebrew/bin/python3.12 /opt/homebrew/bin/python3.11; do
  if command -v "$candidate" >/dev/null 2>&1; then
    PY_BIN="$(command -v "$candidate")"
    break
  fi
done

if [ -z "$PY_BIN" ]; then
  if command -v brew >/dev/null 2>&1; then
    echo "Installing Python 3.12 via Homebrew (required for Kokoro TTS)..."
    brew install python@3.12
    PY_BIN="/opt/homebrew/bin/python3.12"
  else
    echo "Please install Python 3.11 or 3.12 first (e.g. brew install python@3.12)."
    exit 1
  fi
fi

if [ ! -d ".venv-kokoro" ]; then
  echo "Creating virtual environment .venv-kokoro with $PY_BIN..."
  "$PY_BIN" -m venv .venv-kokoro
fi

source .venv-kokoro/bin/activate
pip install --upgrade pip
pip install kokoro-onnx soundfile

echo "Generating Kokoro TTS audio for all dictation passages..."
python generate_kokoro_audio.py
