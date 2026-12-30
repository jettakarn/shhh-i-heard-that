# 任務：在 Raspberry Pi 5 實作「隱私友善邊緣聲學警示系統」

## 背景
課程期末專題。Pi 5 在本機即時辨識聲音事件，對外只送出文字標籤：
麥克風 → 音訊擷取 → YAMNet (TFLite) → 分級決策 → 蜂鳴器（本地備援）＋ Pushover（手機通知）

若一併提供了期中簡報、`monitor.py`、`test_engine.py`，請以它們為起點。`test_engine.py` 的決策邏輯測試曾通過；收音、推論、蜂鳴器、推播**尚未在實機驗證**。本文件與簡報不一致時，以本文件為準。

## 硬體與環境
- Raspberry Pi 5，Raspberry Pi OS 64-bit
- Logitech C270 HD Webcam：**只用內建麥克風，禁止開啟鏡頭**
- 蜂鳴器：型號未知（有源/無源、高/低電位觸發、3 腳模組/裸元件都要先向我確認）
- 預設接線：I/O = GPIO17（實體腳 11）、VCC = 3.3V（腳 1）、GND（腳 6）。裸元件需電晶體驅動
- 沒有 LED、沒有其他麥克風

開始前先檢查：`cat /etc/os-release`、`python3 --version`、`uname -m`、`arecord -l`。
若你不在這台 Pi 上執行，請明說，不要宣稱已實機測試。

## 技術規格
**環境**
- venv 使用 `--system-site-packages`
- apt：python3-venv python3-pyaudio python3-numpy python3-scipy python3-requests python3-gpiozero python3-lgpio alsa-utils
- pip：ai-edge-litert（不要用 tflite-runtime）
- 模型：https://storage.googleapis.com/mediapipe-models/audio_classifier/yamnet/float32/latest/yamnet.tflite
- 類別表：https://raw.githubusercontent.com/tensorflow/models/master/research/audioset/yamnet/yamnet_class_map.csv

**音訊**
- PyAudio 非阻塞 callback ＋ ring buffer，僅存 RAM
- 48 kHz 單聲道擷取，降頻為 16 kHz float32，範圍 [-1, 1]
- 模型視窗 15600 samples（0.975 秒），每 0.5 秒推論一次
- 裝置自動偵測，並可用 `--device` 指定

**事件與門檻（門檻為起始值，需可調整）**

| 事件 | 等級 | 類別編號 | 門檻 | 連續視窗 |
|---|---|---|---|---|
| 煙霧/火警警報 | L3 | 393, 394 | 0.30 | 3 |
| 玻璃破碎 | L3 | 437 | 0.30 | 1 |
| 尖叫 | L3 | 11 | 0.40 | 2 |
| 持續警笛 | L2 | 390, 391 | 0.40 | 3 |
| 爆裂聲 | L2 | 420, 428 | 0.40 | 1 |
| 嬰兒哭聲 | L1 | 20 | 0.40 | 3 |
| 門鈴 | L1 | 349, 350 | 0.30 | 1 |
| 狗吠 | L1 | 70 | 0.40 | 2 |

**決策**
- 同組類別取最高分；未達門檻則連續計數歸零
- 冷卻（同一事件）：L3 60 秒、L2 120 秒、L1 180 秒
- 同時觸發多個事件時，蜂鳴器依最高等級

**蜂鳴器**（響秒數, 停秒數, 次數）
- L3 (0.2, 0.1, 10)、L2 (0.4, 0.3, 3)、L1 (0.1, 0.1, 1)
- 不可阻塞主迴圈
- 鳴叫期間及結束後 1 秒暫停偵測，避免聽到自己；恢復時不可把鳴叫期間的殘留音訊送進模型

**Pushover**
- L3：priority=2、retry=60、expire=600、sound=siren
- L2：priority=1
- L1：priority=0
- 背景執行緒發送，網路錯誤與 5xx 最多試 3 次，4xx 不重試
- 金鑰只從環境變數 `PUSHOVER_USER`、`PUSHOVER_TOKEN` 讀取，不得寫入程式、log 或 git

**CLI**：`--list`、`--debug`（前 3 名類別、分數、推論毫秒）、`--no-push`、`--test-buzzer`

**紀錄**：`events.csv` 只存時間、等級、事件、分數

## 限制
- 不得將音訊寫入磁碟或傳出網路
- 不做語音辨識
- 不重新訓練模型
- 需要 sudo、安裝套件、下載檔案或發送真實推播前，先告訴我
- 金鑰由我自己設定，不要在對話中向我索取

## 實作順序（每步通過再往下，並回報實際輸出）
1. 環境安裝與模型載入（確認輸入/輸出 shape 為 15600 / 521）
2. 麥克風收音（只確認音量數值，不存檔）
3. `--debug --no-push` 即時分類
4. 蜂鳴器
5. 決策引擎與單元測試
6. Pushover 推播
7. 現場校正門檻
8. 開機自動啟動（systemd，金鑰放權限 600 的 EnvironmentFile）

## 驗收標準
- 單元測試涵蓋：連續視窗、中斷歸零、冷卻、瞬間事件
- 連續執行 30 分鐘不當掉
- 各等級實際觸發一次，手機行為正確
- 量測報告：每類播 20 次目標聲音＋干擾聲（講話、電視），計算精確率與召回率；聲音發生到手機響鈴的延遲；CPU 使用率
- README：接線、安裝、執行、校正方法、已知限制

## 回報要求
區分「已實機驗證」與「未驗證」。做不到或與規格衝突時先說明，不要自行降低驗收標準。
