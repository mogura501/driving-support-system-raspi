"""カメラ制御モジュール

OpenCV VideoCapture のラッパー。（Raspberry Pi 専用版）
カメラの初期化・フレーム取得・解放を担当する。
USB カメラ（V4L2）と Pi Camera Module（Picamera2 / libcamera）の両方に対応。
"""

import threading
import time

import cv2

# Picamera2 はオプション（CSI カメラ接続時のみ使用）
try:
    from picamera2 import Picamera2

    _HAS_PICAMERA2 = True
except ImportError:
    _HAS_PICAMERA2 = False


class Camera:
    """OpenCV / Picamera2 カメラキャプチャのラッパークラス

    USB カメラの場合は従来どおり V4L2 (OpenCV) で取得する。
    V4L2 で開けない場合は Picamera2（libcamera）にフォールバックし、
    CSI 接続の Pi Camera Module を自動検出する。
    """

    def __init__(self, config):
        self.device_id = config.camera.get("device_id", 0)
        self.width = config.camera.get("width", 640)
        self.height = config.camera.get("height", 480)
        self.fps = config.camera.get("fps", 15)
        self.cap = None          # OpenCV VideoCapture（USB カメラ用）
        self._picam2 = None      # Picamera2 インスタンス（CSI カメラ用）
        self._use_picamera2 = False

    # -----------------------------------------------------------------
    # open
    # -----------------------------------------------------------------
    def open(self, timeout_sec: float = 8.0) -> bool:
        """カメラを開く。成功したら True を返す。

        1. V4L2 (OpenCV) で USB カメラを試す
        2. 失敗した場合、Picamera2 で CSI カメラを試す
        """
        # ---- 1. V4L2 (USB カメラ) ----
        if self._try_open_v4l2(timeout_sec):
            return True

        # ---- 2. Picamera2 (CSI カメラ) ----
        if self._try_open_picamera2():
            return True

        return False

    def _try_open_v4l2(self, timeout_sec: float) -> bool:
        """V4L2 / OpenCV バックエンドでカメラを開く"""
        result = [False]

        def _try_open():
            for backend in (cv2.CAP_V4L2, cv2.CAP_ANY):
                cap = cv2.VideoCapture(self.device_id, backend)
                if cap.isOpened():
                    # テストフレームを読んで本当に映像が取れるか確認
                    ret, _ = cap.read()
                    if ret:
                        self.cap = cap
                        result[0] = True
                        return
                    cap.release()
                else:
                    cap.release()

        t = threading.Thread(target=_try_open, daemon=True)
        t.start()
        t.join(timeout=timeout_sec)

        if t.is_alive():
            print("[WARN] V4L2 カメラのオープンがタイムアウトしました。")
            self.cap = None
            return False

        if not result[0]:
            print("[INFO] V4L2 で USB カメラが見つかりません。")
            return False

        # MJPG を優先（USB カメラの帯域削減・パフォーマンス向上）
        self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*'MJPG'))
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        self.cap.set(cv2.CAP_PROP_FPS, self.fps)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        actual_w = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        actual_h = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        actual_fps = self.cap.get(cv2.CAP_PROP_FPS)
        print(f"[INFO] カメラ (V4L2): {actual_w}x{actual_h} @ {actual_fps:.0f}fps")
        self._use_picamera2 = False
        return True

    def _try_open_picamera2(self) -> bool:
        """Picamera2 (libcamera) で CSI カメラを開く"""
        if not _HAS_PICAMERA2:
            print("[INFO] Picamera2 が利用できません（CSI カメラ非対応）。")
            return False

        try:
            self._picam2 = Picamera2()
            # RGB888 のバイト順は [B,G,R] = OpenCV BGR と同一（変換不要）
            # sensor output_size を 1640x1232 に指定して全画角（Full FOV）を使用
            #   IMX219 の 640x480 モードは中心クロップで画角が大幅に狭くなるため
            #   1640x1232（全センサー領域）→ ISP が 640x480 へ縮小
            cam_config = self._picam2.create_video_configuration(
                main={"size": (self.width, self.height), "format": "RGB888"},
                sensor={"output_size": (1640, 1232)},
                controls={"FrameRate": self.fps},
                buffer_count=2,
            )
            self._picam2.configure(cam_config)
            self._picam2.start()
            # AWB（自動ホワイトバランス）が安定するまで少し待つ
            time.sleep(0.5)
            self._use_picamera2 = True

            print(
                f"[INFO] カメラ (Picamera2/libcamera): "
                f"{self.width}x{self.height} @ {self.fps}fps"
                f"  [sensor: 1640x1232 Full FOV]"
            )
            return True
        except Exception as e:
            print(f"[WARN] Picamera2 でのカメラ起動に失敗: {e}")
            self._picam2 = None
            self._use_picamera2 = False
            return False

    # -----------------------------------------------------------------
    # read
    # -----------------------------------------------------------------
    def read(self):
        """フレームを1枚取得する。(success, frame) を返す"""
        if self._use_picamera2:
            return self._read_picamera2()

        if self.cap is None or not self.cap.isOpened():
            return False, None
        return self.cap.read()

    def _read_picamera2(self):
        """Picamera2 からフレームを取得する

        Picamera2 の RGB888 フォーマットは libcamera (Linux DRM) の命名規則に従い
        実際のバイト順は [B, G, R] = OpenCV の BGR と同一。
        変換不要でそのまま OpenCV パイプラインに渡せる。
        参考: https://github.com/raspberrypi/picamera2/issues/848
        """
        if self._picam2 is None:
            return False, None
        try:
            frame = self._picam2.capture_array("main")
            if frame is not None:
                # RGB888 のバイト順は [B,G,R] = BGR なので変換不要
                return True, frame
            return False, None
        except Exception:
            return False, None

    # -----------------------------------------------------------------
    # release
    # -----------------------------------------------------------------
    def release(self):
        """カメラリソースを解放する"""
        if self._picam2 is not None:
            try:
                self._picam2.stop()
                self._picam2.close()
            except Exception:
                pass
            self._picam2 = None
            self._use_picamera2 = False

        if self.cap is not None:
            self.cap.release()
            self.cap = None

    # -----------------------------------------------------------------
    # プロパティ
    # -----------------------------------------------------------------
    @property
    def is_opened(self) -> bool:
        if self._use_picamera2:
            return self._picam2 is not None
        return self.cap is not None and self.cap.isOpened()
