# shhh-i-heard-that

[繁體中文](README.zh-TW.md)

[Install](#install) • [Usage](#usage) • [Results](#results) • [Limitations](#limitations) • [LLM policy](#llm-policy)

![Raspberry Pi 5](https://img.shields.io/badge/Raspberry_Pi-5-c51a4a.svg?style=flat-square&logo=raspberrypi&logoColor=white)
![Python 3](https://img.shields.io/badge/Python-3-blue.svg?style=flat-square&logo=python&logoColor=white)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg?style=flat-square)

A Raspberry Pi 5 that listens for smoke alarms, breaking glass, screams and a few everyday sounds, then notifies your phone. The audio never leaves the Pi.

```mermaid
flowchart LR
    A[USB microphone] --> B[YAMNet on the Pi] --> C[Threshold, windows, cooldown] --> D[Pushover] --> E[Phone]
```

---

### Table of Contents

- [Introduction](#introduction)
- [Features](#features)
- [Prerequisites](#prerequisites)
- [Install](#install)
- [Usage](#usage)
- [Results](#results)
- [Limitations](#limitations)
- [Project structure](#project-structure)
- [LLM policy](#llm-policy)
- [License](#license)

# Introduction

An alarm only helps if someone hears it. This project recognises sounds on the Pi itself with [YAMNet](https://github.com/tensorflow/models/tree/master/research/audioset/yamnet), a pretrained model, and sends a line of text through [Pushover](https://pushover.net/).

Audio stays in memory. It is not written to disk, not sent anywhere, and there is no speech recognition. The event name and time do pass through Pushover.

This is a course project for CS349 AIoT (Group 15). It does not replace a certified smoke or fire alarm.

# Features

| Level | Sounds | Phone notification |
|-------|--------|--------------------|
| L3 | Smoke or fire alarm, breaking glass, scream | Siren, repeated every 60 seconds until confirmed, for up to 10 minutes |
| L2 | Explosion | High priority |
| L1 | Baby crying, doorbell, dog bark | Normal |

- A 0.975 second window is classified every 0.5 seconds, in about 3 ms on a Pi 5.
- Each event has its own threshold, number of matching windows, and cooldown.
- Detection continues without a network and is logged to `events.csv`. Notifications that fail are not sent later.
- A systemd service starts it at boot.

# Prerequisites

- Raspberry Pi 5 with Raspberry Pi OS 64-bit (tested on Debian 13)
- A USB microphone (tested with HyperX QuadCast and Logitech C270)
- A Pushover account, for notifications

# Install

On the Pi. The setup script uses `sudo` and downloads packages and the model.

```sh
git clone https://github.com/jettakarn/shhh-i-heard-that.git
cd shhh-i-heard-that/main
./setup_pi.sh
```

For notifications, put `PUSHOVER_USER=…` and `PUSHOVER_TOKEN=…` in a file only root can read:

```sh
sudo install -m 600 /dev/null /etc/shhh-i-heard-that.env
sudo nano /etc/shhh-i-heard-that.env
```

To start at boot, first change `User`, `WorkingDirectory` and `ExecStart` in `deploy/shhh-i-heard-that.service` to match your user and folder. Then:

```sh
sudo cp deploy/shhh-i-heard-that.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now shhh-i-heard-that
```

# Usage

Run these in `main/`. Stop the service first if it is running, since both need the microphone.

| Command | Effect |
|---------|--------|
| `.venv/bin/python monitor.py --list` | List microphones |
| `.venv/bin/python monitor.py --debug --no-push` | Show live classifications, send nothing |
| `.venv/bin/python -m unittest` | Run the unit tests |
| `journalctl -u shhh-i-heard-that -f` | Follow the service log |

Thresholds and cooldowns are in `main/config.toml`. Calibration and measurement steps are in [main/README.md](main/README.md) (Chinese).

# Results

Recall on sound files fed directly to the system, without a speaker or microphone:

| Sound | Detected |
|-------|----------|
| Dog bark | 18/20 |
| Baby crying | 14/18 |
| Breaking glass | 15/20 |
| Explosion | 14/20 |
| Smoke or fire alarm | 5/8 |
| Scream | 10/20 |
| Doorbell | 7/20 |

- **Sound to phone ringing:** median 4.97 seconds (4.35 to 5.61), from 5 detections in 6 plays of one dog bark clip.
- **At home:** 10.65 hours with no alerts, mostly on a quiet night. That is too short to estimate a long-term false alarm rate.

These are recordings, not real events, and the samples are small, so results may be biased. Methods and error analysis are in [docs/evaluation.md](docs/evaluation.md) (Chinese).

# Limitations

- Only 1 of 8 Taiwanese fire alarm and exit light recordings was detected. Many are spoken announcements, which the model hears as speech.
- A phone ringing near the microphone can be mistaken for a doorbell. Keep it away from the microphone.
- Clattering dishes can be mistaken for breaking glass.
- Recall with real events, and behaviour during a network outage, have not been measured.

# Project structure

| Path | Contents |
|------|----------|
| `main/` | The program that runs on the Pi, with unit tests |
| `evaluation/` | Measurement tools and results |
| `docs/` | Specification, evaluation and hypotheses (Chinese) |

The test audio is not included because its licenses vary and some are non-commercial. The ESC-50, FSD50K and Wikimedia Commons sources are listed in `sources.csv` under `evaluation/audio/` and `evaluation/audio_validation/`. The scores are included, so the rule comparison can be repeated without the audio. It needs `numpy` and the class map that `setup_pi.sh` downloads:

```sh
python3 evaluation/ablation.py evaluation/results/scores.npz
```

# LLM policy

This repository was developed with AI. The program, evaluation tools, documents and this README were written with an AI coding assistant, then reviewed and kept by the maintainer.

AI-assisted contributions are fine. Say so in the pull request, keep the change small enough to review, and answer questions about it yourself.

# License

[MIT](LICENSE). YAMNet and the test audio keep their own licenses.
