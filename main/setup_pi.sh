#!/bin/bash
# 安裝套件、建立 venv、下載模型。需要 sudo 與網路。
set -euo pipefail
cd "$(dirname "$0")"
sudo apt-get update
sudo apt-get install -y python3-venv python3-pyaudio python3-numpy python3-scipy \
  python3-requests alsa-utils
[ -d .venv ] || python3 -m venv --system-site-packages .venv
.venv/bin/pip install ai-edge-litert
mkdir -p models
get() { [ -s "models/$1" ] || { curl -fL --retry 3 -o "models/$1.part" "$2" && mv "models/$1.part" "models/$1"; }; }
get yamnet.tflite https://storage.googleapis.com/mediapipe-models/audio_classifier/yamnet/float32/latest/yamnet.tflite
get yamnet_class_map.csv https://raw.githubusercontent.com/tensorflow/models/master/research/audioset/yamnet/yamnet_class_map.csv
sha256sum models/*
.venv/bin/python classifier.py
