# shhh-i-heard-that

[English](README.md)

[安裝](#安裝) • [使用](#使用) • [結果](#結果) • [限制](#限制) • [LLM 政策](#llm-政策)

![Raspberry Pi 5](https://img.shields.io/badge/Raspberry_Pi-5-c51a4a.svg?style=flat-square&logo=raspberrypi&logoColor=white)
![Python 3](https://img.shields.io/badge/Python-3-blue.svg?style=flat-square&logo=python&logoColor=white)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg?style=flat-square)

隱私友善邊緣聲學警示系統。Raspberry Pi 5 聽到煙霧警報、玻璃破碎、尖叫等聲音時，會通知手機，而聲音本身不會離開 Pi。

```mermaid
flowchart LR
    A[USB 麥克風] --> B[Pi 上的 YAMNet] --> C[門檻、視窗數、冷卻] --> D[Pushover] --> E[手機]
```

---

### 目錄

- [介紹](#介紹)
- [功能](#功能)
- [需求](#需求)
- [安裝](#安裝)
- [使用](#使用)
- [結果](#結果)
- [限制](#限制)
- [專案結構](#專案結構)
- [LLM 政策](#llm-政策)
- [授權](#授權)

# 介紹

警報要有人聽到才有用。本專案在 Pi 上用預訓練模型 [YAMNet](https://github.com/tensorflow/models/tree/master/research/audioset/yamnet) 辨識聲音，再透過 [Pushover](https://pushover.net/) 送出一行文字。

音訊只留在記憶體，不寫入磁碟、不外傳，也不做語音辨識。事件名稱和時間會經過 Pushover。

這是 CS349 AIoT 的課程專題（第 15 組），不能取代合格的火災警報器。

# 功能

| 等級 | 聲音 | 手機通知 |
|------|------|----------|
| L3 | 煙霧或火警警報、玻璃破碎、尖叫 | 警笛聲，每 60 秒重複，直到按下確認，最久 10 分鐘 |
| L2 | 爆裂聲 | 高優先通知 |
| L1 | 嬰兒哭聲、門鈴、狗吠 | 一般通知 |

- 每 0.5 秒辨識一段 0.975 秒的聲音，在 Pi 5 上約 3 毫秒。
- 每種事件有各自的門檻、達標視窗數和冷卻時間。
- 斷網時仍會偵測，並記錄到 `events.csv`；送不出去的通知不會補送。
- 以 systemd 服務在開機時自動啟動。

# 需求

- Raspberry Pi 5 與 Raspberry Pi OS 64-bit（在 Debian 13 測試）
- USB 麥克風（用 HyperX QuadCast 和 Logitech C270 測試）
- Pushover 帳號，用來收通知

# 安裝

在 Pi 上執行。安裝腳本會使用 `sudo`，並下載套件和模型。

```sh
git clone https://github.com/jettakarn/shhh-i-heard-that.git
cd shhh-i-heard-that/main
./setup_pi.sh
```

要收通知，請把 `PUSHOVER_USER=…` 和 `PUSHOVER_TOKEN=…` 寫進只有 root 能讀的檔案：

```sh
sudo install -m 600 /dev/null /etc/shhh-i-heard-that.env
sudo nano /etc/shhh-i-heard-that.env
```

要開機自動啟動，先把 `deploy/shhh-i-heard-that.service` 裡的 `User`、`WorkingDirectory`、`ExecStart` 改成你的使用者和資料夾，再執行：

```sh
sudo cp deploy/shhh-i-heard-that.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now shhh-i-heard-that
```

# 使用

在 `main/` 執行。服務和手動執行都需要麥克風，所以要先停止服務。

| 指令 | 作用 |
|------|------|
| `.venv/bin/python monitor.py --list` | 列出麥克風 |
| `.venv/bin/python monitor.py --debug --no-push` | 顯示即時辨識結果，不送通知 |
| `.venv/bin/python -m unittest` | 執行單元測試 |
| `journalctl -u shhh-i-heard-that -f` | 查看服務紀錄 |

門檻和冷卻時間在 `main/config.toml`。校正與量測步驟見 [main/README.md](main/README.md)。

# 結果

把音效檔直接送進系統的召回率，沒有經過喇叭和麥克風：

| 聲音 | 偵測到 |
|------|--------|
| 狗吠 | 18/20 |
| 嬰兒哭聲 | 14/18 |
| 玻璃破碎 | 15/20 |
| 爆裂聲 | 14/20 |
| 煙霧或火警警報 | 5/8 |
| 尖叫 | 10/20 |
| 門鈴 | 7/20 |

- **聲音到手機響鈴：** 中位數 4.97 秒（4.35 到 5.61 秒）。同一段狗吠音效播放 6 次，偵測到 5 次。
- **在家試跑：** 10.65 小時沒有觸發，大多是安靜的夜間。時間太短，還不能推估長期誤報率。

以上是音效，並非真實事件，樣本也少，結果可能有偏差。方法與錯誤分析見 [docs/evaluation.md](docs/evaluation.md)。

# 限制

- 8 段台灣的火警與出口燈音效只偵測到 1 段。很多是語音廣播，模型只會聽成講話。
- 手機在麥克風附近響時，可能被誤認成門鈴。請讓手機遠離麥克風。
- 碰撞餐具的聲音可能被誤認成玻璃破碎。
- 真實事件的召回率和斷網時的行為還沒有實測。

# 專案結構

| 路徑 | 內容 |
|------|------|
| `main/` | 在 Pi 上執行的程式與單元測試 |
| `evaluation/` | 量測工具與結果 |
| `docs/` | 規格、評估與假設 |

測試音檔授權不一，部分禁止商業使用，所以沒有放進來。ESC-50、FSD50K 和 Wikimedia Commons 的來源列在 `evaluation/audio/` 和 `evaluation/audio_validation/` 的 `sources.csv`。分數檔有附上，不需要音檔就能重做規則比較，但需要 `numpy` 和 `setup_pi.sh` 下載的類別表：

```sh
python3 evaluation/ablation.py evaluation/results/scores.npz
```

# LLM 政策

這個 repo 使用 AI 開發。程式、量測工具、文件和這份 README 由 AI 程式助理撰寫，再由維護者審閱後保留。

歡迎 AI 輔助的貢獻。請在 pull request 中說明，讓改動小到可以審閱，並自己回答相關問題。

# 授權

[MIT](LICENSE)。YAMNet 與測試音檔依其各自的授權。
