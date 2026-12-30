#!/bin/bash
set -eu
cd "$HOME/Library/Application Support/DragonEye Lite"
mkdir -p models
venv/bin/python -I -m pip install --only-binary=:all: pywhispercpp==1.5.1
digest=60ed5bc3dd14eea856493d334349b405782ddcaf0028d4b5df4088345fba2efe
if [[ ! -f models/ggml-base.bin ]]; then
  curl -fLsS -C - https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.bin -o models/download.part
  echo "$digest  models/download.part" | shasum -a 256 -c -
  mv models/download.part models/ggml-base.bin
fi
echo "$digest  models/ggml-base.bin" | shasum -a 256 -c -

# Silero VAD for whisper.cpp, distributed under MIT.
vad=models/ggml-silero-v6.2.0.bin
vad_digest=2aa269b785eeb53a82983a20501ddf7c1d9c48e33ab63a41391ac6c9f7fb6987
if [[ ! -f "$vad" ]]; then
  curl -fLsS "https://huggingface.co/ggml-org/whisper-vad/resolve/main/${vad##*/}" -o "$vad.part"
  echo "$vad_digest  $vad.part" | shasum -a 256 -c -
  mv "$vad.part" "$vad"
fi
echo "$vad_digest  $vad" | shasum -a 256 -c -
