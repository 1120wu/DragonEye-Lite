#!/bin/bash
set -eu
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
support="$HOME/Library/Application Support/DragonEye Lite"
echo "将通过 Homebrew 配置 Python 3.13、FFmpeg，并在独立环境安装 yt-dlp。语音模型单独安装。"
if ! command -v brew >/dev/null; then
  echo "请先从 https://brew.sh 安装 Homebrew，再运行此脚本。"
  exit 1
fi
if ! command -v python3.13 >/dev/null; then brew install python@3.13; fi
if ! command -v ffmpeg >/dev/null || ! command -v ffprobe >/dev/null; then brew install ffmpeg; fi
mkdir -p "$support"
python3.13 -I -m venv "$support/venv"
"$support/venv/bin/python" -I -m pip install --only-binary=:all: -r share-requirements.txt
echo "基础环境已就绪。请打开 DragonEye Lite.app。"
