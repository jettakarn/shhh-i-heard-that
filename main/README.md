# 隱私友善邊緣聲學警示系統

Raspberry Pi 5 在本機辨識聲音事件。音訊只存在 RAM，不寫檔也不外傳；對外只送事件名稱與時間。麥克風使用 HyperX QuadCast（2026-12-29 起，先前為 C270）；程式不會開啟任何鏡頭。

麥克風 → `audio.py` → `classifier.py`（YAMNet）→ `engine.py` → `push.py`，由 `monitor.py` 串接。

## 驗證狀態（2026-12-30）

| 項目 | 狀態 |
|---|---|
| 決策引擎、降頻、ring buffer、推播重試、主迴圈 | 單元測試通過（假硬體、假網路） |
| QuadCast 收音與即時分類 | 已實機驗證 |
| 模型載入（15600 / 521）、C270 收音、即時分類（講話辨識為 Speech，推論約 3 ms） | 已實機驗證 |
| Pushover L1、L2、L3 測試推播，手機收到 | 已實機驗證 |
| 真實聲音觸發（QuadCast，未開推播） | 門鈴 L1、煙霧警報 L3 皆觸發 |
| 真實聲音觸發並送出推播（QuadCast） | L1（狗吠、門鈴、嬰兒哭聲）、L3（煙霧警報）已由 Pushover 接受；L2（爆裂聲）與 L3（玻璃破碎）以手機播放音效觸發，手機皆有響鈴 |
| 開機啟動 | 已實機驗證（2026-12-30）：重開機後服務自行啟動，約 6 秒開始監聽 |
| 聲音到手機響鈴的延遲 | 已量測：狗吠音效 5 次，中位數 4.97 秒（4.35–5.61） |
| 30 分鐘連續執行（2026-12-29，未開推播、移除警笛之前的版本） | 通過：3,599 次推論、CPU 約 2.7%、最慢 3.6 ms、溢位 0 |
| 精確率與召回率：離線（未經麥克風） | 已量測，見專案的 `docs/evaluation.md` |
| 精確率與召回率：實際播放 | **未量測** |

## 接線

只需把 HyperX QuadCast 接到 USB，並確認頂部沒有觸控靜音。它是雙聲道裝置，程式取左聲道。正式系統不使用 GPIO。

## 與原始規格的差異

「持續警笛」（390、391）已於 2026-12-30 依使用者決定移除：離線量測中它的誤報最多（40 段車輛警笛誤觸發 10 段），而使用情境以家裡為主、優先避免誤報。L2 目前只剩爆裂聲。

危險事件以減少漏報為優先，依 `docs/hypotheses.md` 的驗證放寬兩條規則：尖叫由連續 2 個視窗改為 1 個；煙霧警報由連續 3 個改為 8 個視窗中有 3 個。

蜂鳴器已依使用者決定移除，只在開發時用來測試 L1 到 L3 的提示節奏，紀錄見專案的 `docs/buzzer_level_test.md`。驗收標準中的蜂鳴器項目也已由使用者移除（2026-12-30）。斷網時只會寫入 log 與 `events.csv`，現場沒有提示。

## 安裝（需要 sudo，會下載套件與模型）

    cd ~/shhh-i-heard-that
    ./setup_pi.sh

成功時會印出輸入 15600、輸出 521，並核對所有事件的類別編號。

## 執行

    .venv/bin/python -m unittest                     # 單元測試
    .venv/bin/python monitor.py --list               # 列出輸入裝置
    .venv/bin/python audio.py                        # 只看音量
    .venv/bin/python monitor.py --debug --no-push    # 即時分類
    .venv/bin/python monitor.py                      # 正式執行

自動偵測順序為 QuadCast、C270、其他 USB 麥克風；都找不到時程式會直接結束，可用 `--device 編號或名稱` 指定。

手動執行並真的推播（金鑰檔只有 root 能讀，所以需要 sudo）：

    sudo sh -c 'set -a; . /etc/shhh-i-heard-that.env; exec runuser -u pi15 --preserve-environment -- .venv/bin/python monitor.py --debug'

## Pushover 金鑰與開機啟動

金鑰只放在權限 600 的檔案，請自行編輯：

    sudo install -m 600 /dev/null /etc/shhh-i-heard-that.env
    sudo nano /etc/shhh-i-heard-that.env

內容為兩行：`PUSHOVER_USER=…` 與 `PUSHOVER_TOKEN=…`。接著：

    sudo cp deploy/shhh-i-heard-that.service /etc/systemd/system/
    sudo systemctl daemon-reload
    sudo systemctl enable --now shhh-i-heard-that
    journalctl -u shhh-i-heard-that -f

## 校正門檻

1. 執行 `monitor.py --debug --no-push`，在實際距離播放目標聲音，記下分數。
2. 再播放講話與電視，記下同類別的最高分。
3. 在 `config.toml` 把門檻設在兩者之間，然後重新啟動。

## 量測

精確率與召回率：依 `measure.py` 開頭的說明，每類與每種干擾聲各 20 次。`config.measure.toml` 把冷卻縮短為 5 秒，否則重複播放會被冷卻擋掉；校正後的門檻要同步改到這個檔案。

- **延遲**：用另一支手機錄影，同時錄到聲音與手機響鈴，從影片讀時間差。log 的「偵測後 N 秒」只含偵測到 Pushover 接受的時間。
- **CPU 與穩定性**：`timeout 1800 .venv/bin/python monitor.py --no-push`，每 5 分鐘會記錄 CPU、最慢推論與溢位次數。

## 已知限制

- 手機靠近麥克風時，通知聲可能被誤認為門鈴而再推播一次（2026-12-30 測試中發生 2 次）。請讓手機遠離麥克風。
- 冷卻結束時聲音若仍持續，會再次警示。火警持續時，每 60 多秒會多一則最高優先推播。
- 推播試 3 次仍失敗就放棄，網路恢復後不補送。
- 斷網時現場沒有任何提示，只有 log 與 `events.csv`。
- 本系統是課程專題，不能取代合格的火災警報器。
