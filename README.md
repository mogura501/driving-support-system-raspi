# 運転サポートシステム（Raspberry Pi 専用版）

**居眠り運転検知 & カウンター — Raspberry Pi 4 + 7インチタッチモニター向け**

カメラで取得した顔映像から目の開閉状態をリアルタイムに判定し、一定時間以上目を閉じた場合にアラームで警告するシステムです。  
本リポジトリは **Raspberry Pi 4 専用** に最適化されています。

> **PC版はこちら:** [driving-support-system](https://github.com/mogura501/driving-support-system)

---

## 主な機能

- **居眠り検知**: MediaPipe Face Landmarker で EAR（Eye Aspect Ratio）を算出し、1秒以上の閉眼でアラーム鳴動
- **校正（キャリブレーション）**: 個人の目の大きさに合わせた閾値自動調整
- **カウンター**: タッチ操作で数値カウント（運転業務の回数記録用）
- **シャットダウン**: タッチ操作でラズパイを安全に終了（`sudo shutdown -h now`）
- **自動起動**: セットアップスクリプトで起動時に自動実行

---

## ハードウェア要件

| 項目 | 仕様 |
|------|------|
| ボード | Raspberry Pi 4 Model B（4GB 以上推奨） |
| OS | **Raspberry Pi OS 64-bit (Bookworm)** — 下記の注意を参照 |
| モニター | 7インチタッチモニター（800×480） |
| カメラ | USB Webカメラ |
| スピーカー | USB or 3.5mm オーディオ出力 |

> **⚠️ OS バージョンに関する重要な注意**  
> 2025年12月以降、Raspberry Pi OS のデフォルトは **Trixie (Debian 13 / Python 3.13)** に変更されました。  
> しかし **mediapipe は Python 3.13 の aarch64 wheel を提供していない** ため、Trixie では動作しません。  
> 必ず **"Raspberry Pi OS (Legacy, 64-bit)" = Bookworm (Debian 12 / Python 3.11)** を使用してください。  
> ダウンロード: https://www.raspberrypi.com/software/operating-systems/ の「Legacy, 64-bit」セクション

---

## MediaPipe について

本プロジェクトでは **mediapipe==0.10.18** を使用しています。

- mediapipe 0.10.9 以降から PyPI に **aarch64（ARM 64bit）向け公式 wheel** が提供されるようになりました
- **0.10.18** は aarch64 wheel が提供されている最終バージョンです（0.10.19 以降は wheel なし）
- **対応 Python バージョン: 3.9〜3.12**（Python 3.13 の aarch64 wheel は存在しません）
- したがって **Bookworm (Python 3.11)** が必須です。Trixie (Python 3.13) では動作しません
- 2022年頃はラズパイ向けの公式 wheel が存在せず、[PINTO0309/mediapipe-bin](https://github.com/PINTO0309/mediapipe-bin) 等のサードパーティビルドが必要でしたが、現在は不要です
- Tasks API（`FaceLandmarker`, `detect_for_video`）を使用しており、旧 API（`mp.solutions.face_mesh`）は使用していません
- Google 公式の [Raspberry Pi 向けサンプル](https://github.com/google-ai-edge/mediapipe-samples/tree/main/examples/face_landmarker/raspberry_pi) も存在します

---

## セットアップ

### 1. リポジトリをクローン

```bash
git clone https://github.com/mogura501/driving-support-system-raspi.git
cd driving-support-system-raspi
```

### 2. セットアップスクリプトを実行

```bash
chmod +x setup_raspi.sh
./setup_raspi.sh
```

セットアップスクリプトが以下を自動的に行います：

1. システムパッケージの更新・インストール
2. Python 仮想環境の作成（`--system-site-packages` で apt の OpenCV を共有）
3. mediapipe==0.10.18 および依存パッケージのインストール
4. MediaPipe モデルファイル（`face_landmarker.task`）のダウンロード
5. サウンドファイル用ディレクトリの作成
6. 自動起動用デスクトップエントリの作成

### 3. 手動起動

```bash
cd driving-support-system-raspi
source venv/bin/activate
python main.py
```

---

## プロジェクト構成

```
driving-support-system-raspi/
├── main.py                  # エントリーポイント
├── config.json              # 設定ファイル
├── requirements.txt         # Python依存パッケージ
├── setup_raspi.sh           # ラズパイ用セットアップスクリプト
├── README.md
├── 要件定義書.md
├── .gitignore
├── models/
│   └── face_landmarker.task # MediaPipeモデル（セットアップ時にダウンロード）
├── sounds/                  # サウンドファイル（実行時に自動生成）
│   ├── alarm.wav
│   └── beep.wav
└── src/
    ├── __init__.py
    ├── eye_detector.py      # EAR算出・閉眼判定
    ├── alarm.py             # アラーム制御
    ├── calibration.py       # 校正機能
    ├── counter.py           # カウンター機能
    ├── camera.py            # カメラ制御（V4L2）
    ├── config.py            # 設定読み込み
    ├── sound_generator.py   # サウンドファイル自動生成
    └── gui.py               # GUI（tkinter + タッチ最適化）
```

---

## 設定ファイル（config.json）

```json
{
  "camera": {
    "device_id": 0,
    "width": 640,
    "height": 480,
    "fps": 15
  },
  "eye_detection": {
    "default_ear_threshold": 0.2,
    "closed_duration_threshold_sec": 1.0,
    "ear_smoothing_frames": 3
  },
  "calibration": {
    "countdown_sec": 3,
    "measurement_frames": 10
  },
  "alarm": {
    "sound_file": "sounds/alarm.wav",
    "beep_file": "sounds/beep.wav",
    "volume": 0.8
  },
  "ui": {
    "fullscreen": true,
    "window_width": 800,
    "window_height": 480
  }
}
```

### PC版との主な設定差異

| 項目 | PC版 | ラズパイ版 | 理由 |
|------|------|-----------|------|
| fps | 30 | 15 | CPU負荷軽減 |
| measurement_frames | 15 | 10 | 校正時間短縮 |
| fullscreen | false | true | タッチモニター用 |

---

## トラブルシューティング

### カメラが認識されない

```bash
# カメラデバイスの確認
ls /dev/video*
# V4L2 ユーティリティで確認
v4l2-ctl --list-devices
```

`config.json` の `device_id` を適切な値に変更してください。

### mediapipe のインストールに失敗する

- **Raspberry Pi OS が 64-bit であることを確認してください**（32-bit では動作しません）
  ```bash
  uname -m  # aarch64 と表示されれば OK
  ```
- **Python 3.9〜3.12 が必要です（3.13 は非対応）**
  ```bash
  python3 --version
  # Python 3.11.x と表示されれば OK (Bookworm)
  # Python 3.13.x の場合は Trixie なので Bookworm に変更が必要
  ```
- Trixie (Debian 13) を使っている場合は、Bookworm (Legacy) を再インストールしてください
  - https://www.raspberrypi.com/software/operating-systems/ → 「Legacy, 64-bit」

### フォントが表示されない

```bash
sudo apt install fonts-noto-cjk
```

### 音が鳴らない

```bash
# ALSA の確認
aplay -l
# PulseAudio の確認
pactl list sinks short
```

### パフォーマンスが低い

- `config.json` の `fps` を下げる（10〜15推奨）
- 不要なデスクトップアプリケーションを終了する
- GPU メモリ割り当てを 128MB 以上に設定：
  ```bash
  sudo raspi-config  # → Performance → GPU Memory → 128
  ```

---

## ライセンス

MIT License
