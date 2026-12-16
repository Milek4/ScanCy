# MIŁEK 2026

import asyncio
import json
import math
import os
import subprocess
import sys
import threading
import traceback
import urllib.parse
import urllib.request
from pathlib import Path

from PyQt6.QtCore import Qt, QRectF, QPoint, QTimer, QDateTime, QThread, pyqtSignal, QUrl
from PyQt6.QtGui import (
    QColor, QFont, QPainter, QPen, QBrush, QPixmap, QImage,
    QLinearGradient, QPainterPath, QTransform, QDesktopServices
)
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
    QLabel, QPushButton, QFrame, QFileDialog, QSizePolicy,
    QStackedWidget, QLineEdit, QScrollArea, QCheckBox, QSlider, QComboBox
)

_OCR_LOCK = threading.Lock()
_SHARED_OCR = None


def _hook(exc_type, exc_value, exc_tb):
    print(f"[ScanCy][ERR-SYS-01] Nieobsłużony wyjątek: {exc_type.__name__}: {exc_value}")
    sys.__excepthook__(exc_type, exc_value, exc_tb)

sys.excepthook = _hook



# CZYTANIE TABLIC PARAMETRY
os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
os.environ.setdefault("FLAGS_use_mkldnn", "0")
os.environ.setdefault("FLAGS_enable_pir_in_executor", "0")


####################################### DOMYSLNE WARTOSCI

DB_CONNECTED = True
GEOC_MIN_DISTANCE_KM = 1.17
LIVE_SCAN_INTERVAL_MS = 600
REPLAY_DURATION_PRESETS = (15, 30, 60, 90, 120)
UNKNOWN_VALUE = "Nie rozpoznano"

STRONA_URL = "https://milek4.github.io/ScanCy/#home"
PATH = Path.home() / "Documents" / "ScanCy"
SETTINGS_FILE_PATH = PATH / "settings.json"
SUPABASE_URL = "https://ntifdhyqshnffdyfsvcb.supabase.co"
SUPABASE_ANON_KEY = "sb_publishable_GlQOBqXsoTRf8yJpk6CxXQ_tz78qA3I"

### na przyszłość - funkcja do liczenia róznicy w dystansach (czy przemiescił się o te 1.17 km)
def Calculate_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


GLOBAL_QSS = """
    QMainWindow, QWidget {
        background-color: #181b20;
        color: #f0f6fc;
        font-family: 'Segoe UI', Arial, sans-serif;
    }
    #LeftSidebar, #CenterPanel, #RightSidebar {
        background-color: #181b20;
        border: none;
    }
    #ContentCard {
        background-color: #242933;
        border: 1px solid #2f3540;
        border-radius: 10px;
    }
    #DarkInput {
        background-color: #181b20;
        border: 1px solid #2f3540;
        border-radius: 6px;
        padding: 0 12px;
        color: #f0f6fc;
        font-size: 14.5px;
    }
    #DarkInput:focus {
        border: 1px solid #4d94db;
    }
    #DarkCombo {
        background-color: #181b20;
        border: 1px solid #2f3540;
        border-radius: 6px;
        padding: 0 12px;
        color: #f0f6fc;
        font-size: 14px;
        font-weight: 600;
    }
    #DarkCombo:hover {
        border: 1px solid #4d94db;
    }
    #DarkCombo QAbstractItemView {
        background-color: #242933;
        color: #f0f6fc;
        selection-background-color: #3a6bc4;
        border: 1px solid #2f3540;
    }
    #VolumeSlider::groove:horizontal {
        height: 6px;
        background: #181b20;
        border: 1px solid #2f3540;
        border-radius: 3px;
    }
    #VolumeSlider::sub-page:horizontal {
        background: #4d94db;
        border-radius: 3px;
    }
    #VolumeSlider::handle:horizontal {
        background: #f0f6fc;
        border: 2px solid #4d94db;
        width: 16px;
        height: 16px;
        margin: -6px 0;
        border-radius: 9px;
    }
    #NavButton, #NavButtonBottom {
        text-align: left;
        padding: 9px 4px;
        border: none;
        font-size: 21.5px;
        font-weight: 600;
        color: #d8dee6;
        background-color: transparent;
    }
    #NavButton:hover, #NavButtonBottom:hover {
        color: #ffffff;
    }
    #NavButton[active="true"], #NavButtonBottom[active="true"] {
        background-color: #262a31;
        color: #ffffff;
        font-weight: 700;
        border-bottom: 2px solid #9aa2ae;
    }
    #StatusBanner {
        font-size: 22px;
        font-weight: 800;
        color: #ffffff;
        letter-spacing: 0.4px;
    }
    #ClockLabel {
        font-size: 21px;
        font-weight: 700;
        color: #ffffff;
    }
    #AlertBox {
        background-color: rgba(155, 42, 42, 0.24);
        border: none;
        border-radius: 3px;
    }
    #ProbLabel {
        color: #ff3b3b;
        font-size: 17.5px;
        font-weight: 800;
        background: transparent;
    }
    #PoliceAlertLabel {
        color: #ffffff;
        font-size: 15px;
        font-weight: 700;
        background: transparent;
    }
    #SectionTitle {
        font-size: 17.5px;
        font-weight: 700;
        color: #ffffff;
    }
    #BtnGreen {
        background-color: #469444;
        color: #ffffff;
        font-weight: 700;
        font-size: 13.5px;
        border-radius: 7px;
        border: none;
        padding: 0 6px;
    }
    #BtnGreen:hover { background-color: #51a64f; }

    #BtnGray {
        background-color: #6c717a;
        color: #ffffff;
        font-weight: 700;
        font-size: 13.5px;
        border-radius: 7px;
        border: none;
        padding: 0 6px;
    }
    #BtnGray:hover { background-color: #7b818c; }

    #BtnYellow {
        background-color: #e5be3b;
        color: #181b20;
        font-weight: 800;
        font-size: 13.5px;
        border-radius: 7px;
        border: none;
        padding: 0 6px;
    }
    #BtnYellow:hover { background-color: #f0c946; }

    #BtnBlue {
        background-color: #3a6bc4;
        color: #ffffff;
        font-weight: 700;
        font-size: 13.5px;
        border-radius: 7px;
        border: none;
        padding: 0 6px;
    }
    #BtnBlue:hover { background-color: #467ad6; }

    #BtnRed {
        background-color: #cc3b3b;
        color: #ffffff;
        font-weight: 700;
        font-size: 13.5px;
        border-radius: 7px;
        border: none;
        padding: 0 6px;
    }
    #BtnRed:hover { background-color: #de4747; }

    #BtnReplayDuration {
        background-color: #2563eb;
        color: #ffffff;
        font-size: 16px;
        font-weight: 800;
        letter-spacing: 0.5px;
        border: 2px solid #60a5fa;
        border-radius: 8px;
        padding: 0 12px;
    }
    #BtnReplayDuration:hover {
        background-color: #3b82f6;
        border: 2px solid #93c5fd;
    }
    #BtnReplayDuration:pressed {
        background-color: #1d4ed8;
        border: 2px solid #3b82f6;
    }
    
    #DarkCombo QAbstractItemView,
    QComboBoxPrivateContainer {
        background-color: #242933;
        color: #f0f6fc;
        selection-background-color: #3a6bc4;
        selection-color: #ffffff;
        border: 1px solid #4d94db;
        outline: 0;
    }
    #DarkCombo QAbstractItemView::item {
        background-color: #242933;
        color: #f0f6fc;
        padding: 6px 12px;
        min-height: 26px;
    }
    #DarkCombo QAbstractItemView::item:hover,
    #DarkCombo QAbstractItemView::item:selected {
        background-color: #3a6bc4;
        color: #ffffff;
    }
"""


################################################################################################
################################################################################################
################################################################################################

### lokalizacja z win
class LocationWorker(QThread):
    # (available, lat, lon, accuracy, locality, geocoded_fresh)
    location_updated = pyqtSignal(bool, float, float, float, str, bool)

    _winrt_checked = False
    _winrt_geolocator = None
    _winrt_status = None

    def __init__(
        self,
        last_lat: float | None = None,
        last_lon: float | None = None,
        cached_locality: str | None = None,
        min_distance_km: float = GEOC_MIN_DISTANCE_KM,
        parent=None
    ):
        super().__init__(parent)
        self.last_lat = last_lat
        self.last_lon = last_lon
        self.cached_locality = cached_locality
        self.min_distance_km = min_distance_km

    def run(self):
        result = self._try_winrt_location()
        if result is None:
            result = self._try_windows_native_watcher()

        if result is None or not result[0]:
            self.location_updated.emit(False, 0.0, 0.0, 0.0, "", False)
            return

        # szerokosc, dlug, błąd_pomiar
        _, lat, lon, acc = result

        need_geocode = (
            not self.cached_locality
            or self.last_lat is None
            or self.last_lon is None
            or Calculate_km(self.last_lat, self.last_lon, lat, lon) >= self.min_distance_km
        )

        if not need_geocode:
            self.location_updated.emit(True, lat, lon, acc, self.cached_locality or "", False)
            return

        fetched_locality = self._reverse_geocode_locality(lat, lon)
        if fetched_locality:
            self.location_updated.emit(True, lat, lon, acc, fetched_locality, True)
        else:
            self.location_updated.emit(True, lat, lon, acc, self.cached_locality or "", False)

    @staticmethod
    def _reverse_geocode_locality(lat: float, lon: float) -> str | None:
        params = urllib.parse.urlencode({
            "format": "jsonv2",
            "lat": f"{lat:.6f}",
            "lon": f"{lon:.6f}",
            "accept-language": "pl"
        })
        url = f"https://nominatim.openstreetmap.org/reverse?{params}"
        req = urllib.request.Request(url, headers={"User-Agent": "ScanCyDesktopApp/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=3.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            addr = data.get("address", {})
            place = (
                addr.get("city")
                or addr.get("town")
                or addr.get("village")
                or addr.get("municipality")
                or addr.get("hamlet")
                or data.get("name")
            )
            if place:
                return str(place).strip()
        except Exception:
            pass
        return None

    @classmethod
    def _ensure_winrt_modules(cls):
        if cls._winrt_checked:
            return
        cls._winrt_checked = True
        try:
            from winrt.windows.devices.geolocation import Geolocator as _Geo, GeolocationAccessStatus as _Status
            cls._winrt_geolocator, cls._winrt_status = _Geo, _Status
        except ImportError:
            try:
                from winsdk.windows.devices.geolocation import Geolocator as _Geo, GeolocationAccessStatus as _Status
                cls._winrt_geolocator, cls._winrt_status = _Geo, _Status
            except ImportError:
                pass

    def _try_winrt_location(self):
        self._ensure_winrt_modules()
        Geolocator = self._winrt_geolocator
        GeolocationAccessStatus = self._winrt_status
        if Geolocator is None or GeolocationAccessStatus is None:
            return None

        async def fetch():
            access = await Geolocator.request_access_async()
            if access != GeolocationAccessStatus.ALLOWED:
                return (False, 0.0, 0.0, 0.0)

            locator = Geolocator()
            pos = await locator.get_geoposition_async()
            coord = pos.coordinate
            return (
                True,
                float(coord.point.position.latitude),
                float(coord.point.position.longitude),
                float(coord.accuracy),
            )

        try:
            return asyncio.run(fetch())
        except Exception:
            return (False, 0.0, 0.0, 0.0)

    @staticmethod
    def _try_windows_native_watcher():
        if sys.platform != "win32":
            return (False, 0.0, 0.0, 0.0)

        ps_script = (
            "Add-Type -AssemblyName System.Device; "
            "$w = New-Object System.Device.Location.GeoCoordinateWatcher([System.Device.Location.GeoPositionAccuracy]::Default); "
            "$null = $w.TryStart($false, [TimeSpan]::FromMilliseconds(4000)); "
            "$c = $w.Position.Location; "
            "if (-not $c.IsUnknown) { "
            "  Write-Output ($c.Latitude.ToString([System.Globalization.CultureInfo]::InvariantCulture) + ';' + "
            "                $c.Longitude.ToString([System.Globalization.CultureInfo]::InvariantCulture) + ';' + "
            "                $c.HorizontalAccuracy.ToString([System.Globalization.CultureInfo]::InvariantCulture)) "
            "}; "
            "$w.Stop()"
        )
        try:
            creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
                capture_output=True,
                text=True,
                timeout=7,
                creationflags=creation_flags
            )
            out = (proc.stdout or "").strip()
            if out and ";" in out:
                parts = out.split(";")
                lat = float(parts[0])
                lon = float(parts[1])
                acc = float(parts[2]) if len(parts) > 2 else 0.0
                return (True, lat, lon, acc)
        except Exception:
            pass

        return (False, 0.0, 0.0, 0.0)

# on off switch
class ToggleSwitch(QCheckBox):
    def __init__(self, checked: bool = False, parent=None):
        super().__init__(parent)
        self.setChecked(checked)
        self.setFixedSize(52, 28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def hitButton(self, pos: QPoint) -> bool:
        return self.contentsRect().contains(pos)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = float(self.width()), float(self.height())
        track_rect = QRectF(1.0, 1.0, w - 2.0, h - 2.0)

        if self.isChecked():
            track_color = QColor("#469444")
            border_color = QColor("#57b055")
            knob_x = w - h + 3.0
        else:
            track_color = QColor("#181b20")
            border_color = QColor("#3a414f")
            knob_x = 3.0

        painter.setPen(QPen(border_color, 1.5))
        painter.setBrush(track_color)
        painter.drawRoundedRect(track_rect, h / 2.0, h / 2.0)

        knob_d = h - 6.0
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#f0f6fc"))
        painter.drawEllipse(QRectF(knob_x, 3.0, knob_d, knob_d))

# ULTRA SPECJALISTYCZNY I FANTASTYCZNE TABLICE
class LicensePlateWidget(QWidget):
    _EU_STAR_OFFSETS = tuple(
        (5.8 * math.cos(i * (2.0 * math.pi / 12.0)), 5.8 * math.sin(i * (2.0 * math.pi / 12.0)))
        for i in range(12)
    )

    def __init__(self, plate_text: str = "XX XXXX", parent=None):
        super().__init__(parent)
        self.plate_text = (plate_text or "").strip().upper()
        self.setFixedHeight(58)
        self.setMinimumWidth(220)

    def set_plate(self, text: str):
        normalized = (text or "").strip().upper()
        if normalized == self.plate_text:
            return
        self.plate_text = normalized
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = float(self.width()), float(self.height())

        outer_path = QPainterPath()
        outer_path.addRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), 6.0, 6.0)
        painter.fillPath(outer_path, QColor("#d5dae0"))

        rect = QRectF(2.5, 2.5, w - 5.0, h - 5.0)
        grad = QLinearGradient(0, 0, 0, h)
        grad.setColorAt(0.0, QColor("#eef1f4"))
        grad.setColorAt(0.5, QColor("#e6e9ed"))
        grad.setColorAt(1.0, QColor("#dde1e6"))

        path = QPainterPath()
        path.addRoundedRect(rect, 4.5, 4.5)
        painter.fillPath(path, QBrush(grad))

        painter.setPen(QPen(QColor("#141619"), 2.2))
        painter.drawPath(path)

        eu_width = 27.0
        painter.save()
        painter.setClipPath(path)
        painter.fillRect(QRectF(2.5, 2.5, eu_width, h - 5.0), QColor("#0052b4"))

        painter.setPen(QPen(QColor("#ffd426"), 1.35))
        cx, cy = 2.5 + eu_width / 2.0, 17.5
        for dx, dy in self._EU_STAR_OFFSETS:
            painter.drawPoint(QPoint(int(cx + dx), int(cy + dy)))

        painter.setPen(QColor("#ffffff"))
        painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        painter.drawText(QRectF(2.5, 29.0, eu_width, 20.0), Qt.AlignmentFlag.AlignCenter, "PL")
        painter.restore()

        text = self.plate_text
        if not text:
            return

        base_font = QFont("Bahnschrift", 30, QFont.Weight.DemiBold)
        base_font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)

        inner_h = h - 9.0
        target_char_h = inner_h * 0.78
        width_ratio = 0.84

        glyph_paths = []
        gap_weights = []

        for i, ch in enumerate(text):
            if ch == " ":
                continue

            raw_path = QPainterPath()
            raw_path.addText(0, 0, base_font, ch)
            br = raw_path.boundingRect()

            if br.height() > 0 and br.width() > 0:
                scale_y = target_char_h / br.height()
                scale_x = scale_y * width_ratio

                transform = QTransform()
                transform.scale(scale_x, scale_y)
                transform.translate(-br.left(), -br.top())
                glyph_paths.append(transform.map(raw_path))

                has_space_after = (i + 1 < len(text) and text[i + 1] == " ")
                gap_weights.append(2.7 if has_space_after else 1.0)

        if not glyph_paths:
            return

        if len(gap_weights) >= len(glyph_paths):
            gap_weights = gap_weights[: max(0, len(glyph_paths) - 1)]

        left_pad = 2.5 + eu_width + 11.0
        right_pad = w - 12.0
        available_w = max(20.0, right_pad - left_pad)

        total_glyphs_w = sum(p.boundingRect().width() for p in glyph_paths)
        total_weight = sum(gap_weights)

        horiz_fit = 1.0
        min_gap_total = total_weight * 4.5
        if total_glyphs_w + min_gap_total > available_w:
            horiz_fit = max(0.65, (available_w - min_gap_total) / total_glyphs_w)
            total_glyphs_w *= horiz_fit

        unit_gap = max(2.0, (available_w - total_glyphs_w) / total_weight) if total_weight > 0 else 0.0
        cursor_x = left_pad
        top_y = (h - target_char_h) / 2.0

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#111317"))

        for idx, g_path in enumerate(glyph_paths):
            fit_transform = QTransform()
            fit_transform.translate(cursor_x, top_y)
            fit_transform.scale(horiz_fit, 1.0)
            painter.drawPath(fit_transform.map(g_path))

            cursor_x += g_path.boundingRect().width() * horiz_fit
            if idx < len(gap_weights):
                cursor_x += gap_weights[idx] * unit_gap


# SKANOWANIE OBRAZU
class ScannerViewport(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.pixmap: QPixmap | None = None
        self.status_message = ""
        self._is_live_video = False
        self._scaled_cache: tuple[int, int, int, QPixmap] | None = None

        self.setMinimumSize(720, 420)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAcceptDrops(True)

    def load_image(self, path: str):
        pm = QPixmap(path)
        if not pm.isNull():
            self.pixmap = pm
            self.status_message = ""
            self._is_live_video = False
            self._scaled_cache = None
            self.update()
            return pm
        return None

    def set_frame(self, image: QImage):
        if image is not None and not image.isNull():
            self.pixmap = QPixmap.fromImage(image)
            self.status_message = ""
            self._is_live_video = True
            self._scaled_cache = None
            self.update()

    def clear_with_message(self, message: str = ""):
        self.pixmap = None
        self.status_message = message
        self._is_live_video = False
        self._scaled_cache = None
        self.update()


    def paintEvent(self, event):
        painter = QPainter(self)
        w, h = self.width(), self.height()

        if self.pixmap:
            if self._is_live_video:
                # skalowanie filmu - 30 FPS
                scaled = self.pixmap.scaled(
                    w, h,
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.FastTransformation
                )
            else:
                # skalowanie zdj
                key = self.pixmap.cacheKey()
                if self._scaled_cache and self._scaled_cache[:3] == (key, w, h):
                    scaled = self._scaled_cache[3]
                else:
                    scaled = self.pixmap.scaled(
                        w, h,
                        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                        Qt.TransformationMode.SmoothTransformation
                    )
                    self._scaled_cache = (key, w, h, scaled)

            sx = (scaled.width() - w) // 2
            sy = (scaled.height() - h) // 2
            painter.drawPixmap(0, 0, scaled, sx, sy, w, h)
        else:
            painter.fillRect(0, 0, w, h, QColor("#242933"))
            if self.status_message:
                painter.setPen(QColor("#8b949e"))
                painter.setFont(QFont("Segoe UI", 15, QFont.Weight.DemiBold))
                painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.status_message)



# PRZECHWYTYWANIE Z KAMERY
class CameraWorker(QThread):
    frame_ready = pyqtSignal(QImage)
    camera_error = pyqtSignal(str)

    def __init__(self, prefer_usb: bool = True, parent=None):
        super().__init__(parent)
        self.prefer_usb = prefer_usb
        self._running = True

    def stop(self):
        self._running = False

    def run(self):
        try:
            import cv2
        except ImportError:
            self.camera_error.emit("Brak biblioteki OpenCV (uruchom: pip install opencv-python)")
            return

        indices = (1, 0) if self.prefer_usb else (0, 1)
        cap = None
        opened_index = -1

        for idx in indices:
            if not self._running:
                return
            backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
            candidate = cv2.VideoCapture(idx, backend)
            if not candidate.isOpened():
                candidate.release()
                candidate = cv2.VideoCapture(idx)

            if candidate.isOpened():
                candidate.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                candidate.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
                candidate.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
                ret, test_frame = candidate.read()
                if ret and test_frame is not None and test_frame.size > 0:
                    cap = candidate
                    opened_index = idx
                    break
            candidate.release()

        if cap is None:
            cam_label = "USB" if self.prefer_usb else "wbudowanej"
            self.camera_error.emit(f"Nie wykryto aktywnej kamerki {cam_label}")
            return

        print(f"[ScanCy] Połączono z kamerką (indeks {opened_index})")

        try:
            while self._running:
                ret, frame = cap.read()
                if not ret or frame is None:
                    self.msleep(20)
                    continue

                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                h, w, ch = rgb.shape
                qimg = QImage(rgb.data, w, h, ch * w, QImage.Format.Format_RGB888).copy()
                self.frame_ready.emit(qimg)
                self.msleep(30)
        finally:
            cap.release()
            print(f"[ScanCy] Zwolniono kamerkę (indeks {opened_index})")


def get_shared_ocr():
    global _SHARED_OCR
    with _OCR_LOCK:
        if _SHARED_OCR is None:
            import time
            t0 = time.perf_counter()

            from paddleocr import PaddleOCR
            threads = min(8, os.cpu_count() or 4)

            # 1. Próba na karcie graficznej (NVIDIA CUDA)
            try:
                import paddle
                if paddle.is_compiled_with_cuda() and paddle.device.cuda.device_count() > 0:
                    _SHARED_OCR = PaddleOCR(
                        device="gpu:0",
                        text_det_limit_side_len=960,
                        use_doc_orientation_classify=False,
                        use_doc_unwarping=False,
                        use_textline_orientation=False,
                        lang="en"
                    )
                    print(f"[ScanCy] Model OCR rozgrzany w {time.perf_counter() - t0:.2f}s | Tryb: GPU (CUDA)")
                    return _SHARED_OCR
            except Exception as gpu_err:
                print(f"[ScanCy] GPU niedostępne ({gpu_err}), przełączam na CPU...")

            # 2. Automatyczny fallback na CPU
            try:
                import paddle
                if hasattr(paddle, "set_flags"):
                    paddle.set_flags({"FLAGS_use_mkldnn": 0, "FLAGS_enable_pir_in_executor": 0})
            except Exception:
                pass

            try:
                _SHARED_OCR = PaddleOCR(
                    device="cpu",
                    text_det_limit_side_len=800,
                    cpu_threads=threads,
                    use_doc_orientation_classify=False,
                    use_doc_unwarping=False,
                    use_textline_orientation=False,
                    enable_mkldnn=False,
                    lang="en"
                )
            except TypeError:
                _SHARED_OCR = PaddleOCR(
                    use_doc_orientation_classify=False,
                    use_doc_unwarping=False,
                    use_textline_orientation=False,
                    enable_mkldnn=False,
                    lang="en"
                )

            print(f"[ScanCy] Model OCR rozgrzany w {time.perf_counter() - t0:.2f}s | Tryb: CPU ({threads} wątków)")
    return _SHARED_OCR

# czytanie tablic z obrazu - PaddleOCR
class PlateReaderWorker(QThread):
    plate_read = pyqtSignal(str, int)

    def __init__(self, pixmap: QPixmap, parent=None):
        super().__init__(parent)
        self.pixmap = pixmap

    def run(self):
        if self.pixmap is None or self.pixmap.isNull():
            return

        plate_formatted, prob = self._extract_plate_from_pixmap(self.pixmap)
        if plate_formatted:
            self.plate_read.emit(plate_formatted, prob)

    @staticmethod
    def _pixmap_to_rgb_array(pixmap: QPixmap, max_width: int = 1152):
        import numpy as np

        pm = pixmap
        if pm.width() > max_width:
            pm = pm.scaledToWidth(max_width, Qt.TransformationMode.FastTransformation)

        img = pm.toImage().convertToFormat(QImage.Format.Format_RGB888)
        w, h = img.width(), img.height()
        if w <= 0 or h <= 0:
            return None

        ptr = img.bits()
        ptr.setsize(h * img.bytesPerLine())
        arr = np.frombuffer(ptr, dtype=np.uint8).reshape((h, img.bytesPerLine()))

        # Odcina górne 15% (niebo), zachowując pełną ostrość tablicy
        crop_top = int(h * 0.15)
        return arr[crop_top:, : w * 3].reshape((h - crop_top, w, 3)).copy()

    def _extract_plate_from_pixmap(self, pixmap: QPixmap) -> tuple[str, int]:
        import time

        rgb = self._pixmap_to_rgb_array(pixmap)
        if rgb is None:
            return "", 0

        ocr = get_shared_ocr()
        candidates: list[tuple[str, float]] = []

        try:
            t0 = time.perf_counter()
            if hasattr(ocr, "predict"):
                outputs = ocr.predict(rgb)
                for item in outputs or []:
                    res = item.get("res", item) if isinstance(item, dict) else getattr(item, "res", item)
                    if isinstance(res, dict):
                        texts = res.get("rec_texts") or []
                        scores = res.get("rec_scores") or [0.8] * len(texts)
                        for t, s in zip(texts, scores):
                            if t:
                                candidates.append((str(t), float(s)))
            else:
                res = ocr.ocr(rgb, cls=False)
                for block in res or []:
                    for line in block or []:
                        if len(line) >= 2 and isinstance(line[1], (list, tuple)) and len(line[1]) >= 2:
                            candidates.append((str(line[1][0]), float(line[1][1])))
            elapsed = time.perf_counter() - t0
        except Exception as e:
            print(f"[ScanCy] Błąd PaddleOCR: {e}")
            traceback.print_exc()
            return "", 0

        best_plate = ""
        best_score = -1.0

        for raw_txt, score in candidates:
            formatted = self._format_polish_plate(raw_txt)
            compact = formatted.replace(" ", "")

            if not (6 <= len(compact) <= 8):
                continue
            if not compact[:2].isalpha() or "Q" in compact:
                continue
            if sum(c.isdigit() for c in compact) < 2:
                continue

            if score > best_score:
                best_score = score
                best_plate = formatted

        if not best_plate:
            return "", 0

        prob = max(1, min(99, int(round(best_score * 100))))
        print(f"[ScanCy] OCR ({elapsed:.2f}s) -> Wybrana tablica: {best_plate} ({prob}%)")
        return best_plate, prob


    # problemy z 0 i O
    @staticmethod
    def _normalize_o_zero_in_plate(raw_clean: str) -> str:
        if not raw_clean:
            return raw_clean

        chars = list(raw_clean)

        if len(chars) >= 3 and chars[0].isalpha() and chars[1] == "0":
            chars[1] = "O"

        if (
            len(chars) >= 4
            and chars[0].isalpha()
            and chars[1].isalpha()
            and chars[2] == "0"
            and all(c.isdigit() or c == "O" for c in chars[3:])
        ):
            chars[2] = "O"

        prefix_end = 0
        while prefix_end < len(chars) and prefix_end < 3 and chars[prefix_end].isalpha():
            prefix_end += 1

        for i in range(prefix_end, len(chars)):
            if chars[i] == "O":
                prev_is_digit = (i > prefix_end and chars[i - 1].isdigit())
                next_is_digit = (i + 1 < len(chars) and chars[i + 1].isdigit())
                if prev_is_digit or next_is_digit:
                    chars[i] = "0"

        return "".join(chars)


    @classmethod
    def _format_polish_plate(cls, raw_text: str) -> str:
        if not raw_text:
            return ""
        cleaned = "".join(ch for ch in raw_text.upper() if ch.isalnum())
        cleaned = cls._normalize_o_zero_in_plate(cleaned)
        if len(cleaned) < 4:
            return cleaned

        if len(cleaned) >= 3 and cleaned[:3].isalpha() and len(cleaned) in (7, 8):
            return f"{cleaned[:3]} {cleaned[3:]}"
        if len(cleaned) >= 2 and cleaned[:2].isalpha():
            return f"{cleaned[:2]} {cleaned[2:]}"
        return cleaned



# połaczenie z bazą i sprawdzanie
class PlateDbCheckWorker(QThread):
    # (plate_display, status_kategorii, marka, model, rok, kolor)
    # "POLICJA" | "SKRADZIONY" | "BRAK" | "BLAD"
    db_checked = pyqtSignal(str, str, str, str, str, str)

    def __init__(self, plate_display: str, parent=None):
        super().__init__(parent)
        self.plate_display = plate_display

    @staticmethod
    def _norm_key(text: str) -> str:
        cleaned = "".join(ch for ch in (text or "").upper() if ch.isalnum())
        return cleaned.replace("O", "0")

    def _query_table(self, table_name: str, plate_compact: str) -> dict | None:
        variants = {
            plate_compact,
            plate_compact.replace("0", "O"),
            plate_compact.replace("O", "0"),
        }
        if len(plate_compact) >= 4:
            for split_idx in (2, 3):
                spaced = f"{plate_compact[:split_idx]} {plate_compact[split_idx:]}"
                variants.add(spaced)
                variants.add(spaced.replace("0", "O"))
                variants.add(spaced.replace("O", "0"))

        or_clauses = ",".join(f"rejestracja.ilike.{v}" for v in sorted(variants))
        query = urllib.parse.urlencode({
            "or": f"({or_clauses})",
            "select": "*",
            "limit": "5"
        })
        url = f"{SUPABASE_URL}/rest/v1/{table_name}?{query}"

        headers = {
            "apikey": SUPABASE_ANON_KEY,
            "Accept": "application/json",
        }
        if SUPABASE_ANON_KEY.startswith("eyJ"):
            headers["Authorization"] = f"Bearer {SUPABASE_ANON_KEY}"

        req = urllib.request.Request(url, headers=headers, method="GET")
        with urllib.request.urlopen(req, timeout=4.0) as resp:
            rows = json.loads(resp.read().decode("utf-8"))
            if isinstance(rows, list):
                target_norm = self._norm_key(plate_compact)
                for row in rows:
                    db_plate = str(row.get("rejestracja") or "")
                    if self._norm_key(db_plate) == target_norm:
                        return row
        return None

    def _emit_match(self, category: str, row: dict):
        self.db_checked.emit(
            self.plate_display,
            category,
            str(row.get("marka") or UNKNOWN_VALUE),
            str(row.get("model") or UNKNOWN_VALUE),
            str(row.get("rok") or row.get("rok_produkcji") or UNKNOWN_VALUE),
            str(row.get("kolor") or UNKNOWN_VALUE),
        )

    def run(self):
        plate_compact = "".join(ch for ch in (self.plate_display or "").upper() if ch.isalnum())
        if not plate_compact or plate_compact == "X":
            return

        try:
            police_row = self._query_table("radiowozy", plate_compact)
            if police_row is not None:
                self._emit_match("POLICJA", police_row)
                return

            stolen_row = self._query_table("skradzione", plate_compact)
            if stolen_row is not None:
                self._emit_match("SKRADZIONY", stolen_row)
                return

            self.db_checked.emit(
                self.plate_display, "BRAK",
                UNKNOWN_VALUE, UNKNOWN_VALUE, UNKNOWN_VALUE, UNKNOWN_VALUE
            )
        except Exception as e:
            print(f"[ScanCy] Błąd zapytania do Supabase ({plate_compact}): {e}")
            self.db_checked.emit(
                self.plate_display, "BLAD",
                UNKNOWN_VALUE, UNKNOWN_VALUE, UNKNOWN_VALUE, UNKNOWN_VALUE
            )



class Strona_TuSieRemontuje(QWidget):
    def __init__(self, section_name: str, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 16, 24, 24)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        card = QFrame()
        card.setObjectName("ContentCard")
        card.setMinimumWidth(520)
        card.setMaximumWidth(680)

        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(36, 40, 36, 40)
        card_layout.setSpacing(14)
        card_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        badge = QLabel(section_name.upper())
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setStyleSheet(
            "color: #4d94db; font-size: 14px; font-weight: 800; "
            "letter-spacing: 1.5px; background: transparent;"
        )
        card_layout.addWidget(badge)

        msg = QLabel("Trwają prace, obserwuj naszą stronę, by zobaczyć wszystkie aktualizacje!")
        msg.setAlignment(Qt.AlignmentFlag.AlignCenter)
        msg.setWordWrap(True)
        msg.setStyleSheet(
            "color: #f0f6fc; font-size: 20px; font-weight: 600; "
            "line-height: 1.4; background: transparent;"
        )
        card_layout.addWidget(msg)

        layout.addWidget(card)


class Strona_Konto(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 16, 24, 24)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        card = QFrame()
        card.setObjectName("ContentCard")
        card.setFixedWidth(430)

        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(32, 34, 32, 34)
        card_layout.setSpacing(14)

        title = QLabel("KONTO SCANCY")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("color: #ffffff; font-size: 22px; font-weight: 800; background: transparent;")
        card_layout.addWidget(title)

        subtitle = QLabel("Zaloguj się, aby synchronizować zgłoszenia i alerty")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setWordWrap(True)
        subtitle.setStyleSheet("color: #8b949e; font-size: 13.5px; background: transparent; margin-bottom: 6px;")
        card_layout.addWidget(subtitle)

        lbl_login = QLabel("Login")
        lbl_login.setStyleSheet("color: #d8dee6; font-size: 14px; font-weight: 600; background: transparent;")
        card_layout.addWidget(lbl_login)

        self.input_login = QLineEdit()
        self.input_login.setObjectName("DarkInput")
        self.input_login.setPlaceholderText("Wpisz login lub adres e-mail")
        self.input_login.setFixedHeight(42)
        card_layout.addWidget(self.input_login)

        lbl_pass = QLabel("Hasło")
        lbl_pass.setStyleSheet("color: #d8dee6; font-size: 14px; font-weight: 600; background: transparent;")
        card_layout.addWidget(lbl_pass)

        self.input_password = QLineEdit()
        self.input_password.setObjectName("DarkInput")
        self.input_password.setPlaceholderText("Wpisz hasło")
        self.input_password.setEchoMode(QLineEdit.EchoMode.Password)
        self.input_password.setFixedHeight(42)
        self.input_password.returnPressed.connect(self.handle_login)
        card_layout.addWidget(self.input_password)

        card_layout.addSpacing(6)

        self.btn_login = QPushButton("ZALOGUJ SIĘ")
        self.btn_login.setObjectName("BtnBlue")
        self.btn_login.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_login.setFixedHeight(44)
        self.btn_login.setStyleSheet("font-size: 15px; font-weight: 700; border-radius: 7px;")
        self.btn_login.clicked.connect(self.handle_login)
        card_layout.addWidget(self.btn_login)

        self.status_label = QLabel("")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet("color: #ff3b3b; font-size: 14px; font-weight: 700; background: transparent;")
        card_layout.addWidget(self.status_label)

        layout.addWidget(card)

    def handle_login(self):
        self.status_label.setText("Nieprawidłowy login lub hasło.")


class Strona_Settings(QWidget):

    def __init__(self, db_connected: bool = DB_CONNECTED, on_settings_changed=None, on_pick_image_file=None, parent=None):
        super().__init__(parent)
        self.on_settings_changed = on_settings_changed
        self.on_pick_image_file = on_pick_image_file
        self._suppress_file_dialog = True

        self.db_connected: bool = db_connected
        self.input_source: str = "Kamerka wbudowana"
        self.replay_duration: int = 60
        self.mute_alerts: bool = False
        self.share_location: bool = True
        self.alert_volume: int = 80

        self.wczytaj_settings()

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(14, 6, 16, 16)
        outer_layout.setSpacing(12)

        header_row = QHBoxLayout()
        title = QLabel("USTAWIENIA SYSTEMU")
        title.setStyleSheet("color: #ffffff; font-size: 20px; font-weight: 800;")
        header_row.addWidget(title)
        header_row.addStretch()
        outer_layout.addLayout(header_row)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("background: transparent;")

        scroll_content = QWidget()
        scroll_content.setStyleSheet("background: transparent;")
        self.sections_layout = QVBoxLayout(scroll_content)
        self.sections_layout.setContentsMargins(0, 0, 4, 0)
        self.sections_layout.setSpacing(14)

        # SEKCJA: SKANER I ŹRÓDŁO OBRAZU
        self.sec_scanner = self.create_section("SKANER I ŹRÓDŁO OBRAZU")

        valid_sources = ["Kamerka wbudowana", "Kamerka USB", "Plik (Zdjęcie)"]
        if self.input_source not in valid_sources:
            self.input_source = valid_sources[0]

        self.combo_source = QComboBox()
        self.combo_source.setObjectName("DarkCombo")
        self.combo_source.addItems(valid_sources)
        self.combo_source.setCurrentText(self.input_source)
        self.combo_source.setFixedSize(220, 38)
        self.combo_source.currentTextChanged.connect(self._on_source_changed)
        self._suppress_file_dialog = False

        popup_view=self.combo_source.view()
        popup_view.setAutoFillBackground(True)
        popup_container=popup_view.parentWidget()
        if popup_container is not None:
            popup_container.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
            popup_container.setAutoFillBackground(True)
            popup_container.setStyleSheet("background-color: #242933; border: 1px solid #4d94db;")

        self.add_setting_row(
            self.sec_scanner,
            "Tryb wejścia obrazu",
            "Wybierz źródło obrazu przekazywanego do analizy w zakładce Skaner",
            self.combo_source
        )

        self.btn_replay_duration = QPushButton(f"{self.replay_duration} sekund")
        self.btn_replay_duration.setObjectName("BtnReplayDuration")
        self.btn_replay_duration.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_replay_duration.setFixedSize(220, 42)
        self.btn_replay_duration.clicked.connect(self._on_replay_duration_clicked)

        self.add_setting_row(
            self.sec_scanner,
            "Długość zapisywanej powtórki",
            "Kliknij, aby przełączyć czas nagrania wstecz (15 s / 30 s / 60 s / 90 s / 120 s)",
            self.btn_replay_duration
        )

        # SEKCJA: BAZA DANYCH I POŁĄCZENIE
        self.sec_database = self.create_section("BAZA DANYCH I POŁĄCZENIE")

        self.lbl_db_status = QLabel()
        self.update_db_status_badge()

        self.add_setting_row(self.sec_database, "Status połączenia z bazą", "", self.lbl_db_status)

        # SEKCJA: ALERTY, LOKALIZACJA I DŹWIĘK
        self.sec_alerts = self.create_section("ALERTY, LOKALIZACJA I DŹWIĘK")

        self.toggle_mute = ToggleSwitch(checked=self.mute_alerts)
        self.toggle_mute.toggled.connect(self._on_mute_toggled)
        self.add_setting_row(
            self.sec_alerts,
            "Wycisz alerty",
            "Wyłącza sygnały dźwiękowe podczas wykrycia pojazdu z bazy",
            self.toggle_mute
        )

        self.toggle_location = ToggleSwitch(checked=self.share_location)
        self.toggle_location.toggled.connect(self._on_location_toggled)
        self.add_setting_row(
            self.sec_alerts,
            "Udostępniaj lokalizację",
            "Pobiera lokalizację urządzenia z systemu Windows i dołącza ją do zgłoszeń",
            self.toggle_location
        )

        volume_container = QWidget()
        volume_container.setStyleSheet("background: transparent;")
        volume_layout = QHBoxLayout(volume_container)
        volume_layout.setContentsMargins(0, 0, 0, 0)
        volume_layout.setSpacing(12)

        self.slider_volume = QSlider(Qt.Orientation.Horizontal)
        self.slider_volume.setObjectName("VolumeSlider")
        self.slider_volume.setRange(0, 100)
        self.slider_volume.setValue(self.alert_volume)
        self.slider_volume.setFixedWidth(180)
        self.slider_volume.valueChanged.connect(self._on_volume_changed)

        self.lbl_volume_value = QLabel(f"{self.alert_volume}%")
        self.lbl_volume_value.setFixedWidth(48)
        self.lbl_volume_value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.lbl_volume_value.setStyleSheet("color: #f0f6fc; font-size: 14.5px; font-weight: 700; background: transparent;")

        volume_layout.addWidget(self.slider_volume)
        volume_layout.addWidget(self.lbl_volume_value)

        self.add_setting_row(
            self.sec_alerts,
            "Głośność alertów",
            "Poziom głośności powiadomień ostrzegawczych (0% – 100%)",
            volume_container
        )

        self.sections_layout.addStretch()
        scroll.setWidget(scroll_content)
        outer_layout.addWidget(scroll, stretch=1)

        footer_row = QHBoxLayout()

        self.btn_website = QPushButton("STRONA SCANCY")
        self.btn_website.setObjectName("BtnBlue")
        self.btn_website.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_website.setFixedSize(190, 42)
        self.btn_website.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(STRONA_URL)))

        self.save_feedback_label = QLabel("")
        self.save_feedback_label.setStyleSheet("color: #1aff4d; font-size: 13.5px; font-weight: 600;")

        self.btn_reset = QPushButton("PRZYWRÓĆ DOMYŚLNE")
        self.btn_reset.setObjectName("BtnGray")
        self.btn_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_reset.setFixedSize(190, 42)
        self.btn_reset.clicked.connect(self.reset_defaults)

        self.btn_save = QPushButton("ZAPISZ USTAWIENIA")
        self.btn_save.setObjectName("BtnGreen")
        self.btn_save.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_save.setFixedSize(190, 42)
        self.btn_save.clicked.connect(self.save_settings)

        footer_row.addWidget(self.btn_website)
        footer_row.addSpacing(12)
        footer_row.addWidget(self.save_feedback_label)
        footer_row.addStretch()
        footer_row.addWidget(self.btn_reset)
        footer_row.addSpacing(8)
        footer_row.addWidget(self.btn_save)
        outer_layout.addLayout(footer_row)

    def _emit_live_change(self):
        if callable(self.on_settings_changed):
            self.on_settings_changed(self.get_settings_dict())

    def _on_source_changed(self, value: str):
        self.input_source = value
        self._emit_live_change()
        if value == "Plik (Zdjęcie)" and not self._suppress_file_dialog and callable(self.on_pick_image_file):
            self.on_pick_image_file()

    def _on_replay_duration_clicked(self):
        if self.replay_duration in REPLAY_DURATION_PRESETS:
            next_idx = (REPLAY_DURATION_PRESETS.index(self.replay_duration) + 1) % len(REPLAY_DURATION_PRESETS)
            self.replay_duration = REPLAY_DURATION_PRESETS[next_idx]
        else:
            self.replay_duration = 60

        self.btn_replay_duration.setText(f"{self.replay_duration} sekund")
        self._emit_live_change()

    def _on_mute_toggled(self, checked: bool):
        self.mute_alerts = checked
        self._emit_live_change()

    def _on_location_toggled(self, checked: bool):
        self.share_location = checked
        self._emit_live_change()

    def _on_volume_changed(self, value: int):
        self.alert_volume = value
        self.lbl_volume_value.setText(f"{value}%")
        self._emit_live_change()

    def set_db_connected(self, connected: bool):
        self.db_connected = connected
        self.update_db_status_badge()

    def update_db_status_badge(self):
        if self.db_connected:
            self.lbl_db_status.setText("●  POŁĄCZONO")
            self.lbl_db_status.setStyleSheet(
                "color: #1aff4d; font-size: 14px; font-weight: 800; "
                "background-color: rgba(26, 255, 77, 0.10); border: 1px solid rgba(26, 255, 77, 0.35); "
                "border-radius: 6px; padding: 6px 14px;"
            )
        else:
            self.lbl_db_status.setText("●  BRAK POŁĄCZENIA")
            self.lbl_db_status.setStyleSheet(
                "color: #ff3b3b; font-size: 14px; font-weight: 800; "
                "background-color: rgba(255, 59, 59, 0.12); border: 1px solid rgba(255, 59, 59, 0.35); "
                "border-radius: 6px; padding: 6px 14px;"
            )

    def get_settings_dict(self) -> dict:
        return {
            "input_source": self.input_source,
            "replay_duration": self.replay_duration,
            "mute_alerts": self.mute_alerts,
            "share_location": self.share_location,
            "alert_volume": self.alert_volume,
        }

    def wczytaj_settings(self):
        try:
            PATH.mkdir(parents=True, exist_ok=True)
            if SETTINGS_FILE_PATH.exists():
                with open(SETTINGS_FILE_PATH, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self.input_source = str(data.get("input_source", self.input_source))
                self.replay_duration = int(data.get("replay_duration", self.replay_duration))
                self.mute_alerts = bool(data.get("mute_alerts", self.mute_alerts))
                self.share_location = bool(data.get("share_location", self.share_location))
                self.alert_volume = int(data.get("alert_volume", self.alert_volume))
            else:
                self._write_json_file()
        except Exception as e:
            print(f"[ScanCy] Błąd odczytu ustawień: {e}")

    def _write_json_file(self):
        PATH.mkdir(parents=True, exist_ok=True)
        with open(SETTINGS_FILE_PATH, "w", encoding="utf-8") as f:
            json.dump(self.get_settings_dict(), f, indent=4, ensure_ascii=False)

    def save_settings(self):
        try:
            self._write_json_file()
            self._emit_live_change()
            self.save_feedback_label.setStyleSheet("color: #1aff4d; font-size: 13.5px; font-weight: 600;")
            self.save_feedback_label.setText(f"Zapisano ustawienia w: {SETTINGS_FILE_PATH}")
            QTimer.singleShot(4000, lambda: self.save_feedback_label.setText(""))
        except Exception as e:
            self.save_feedback_label.setStyleSheet("color: #ff3b3b; font-size: 13.5px; font-weight: 600;")
            self.save_feedback_label.setText(f"Błąd zapisu: {e}")

    def reset_defaults(self):
        self._suppress_file_dialog = True
        self.input_source = "Kamerka wbudowana"
        self.replay_duration = 60
        self.mute_alerts = False
        self.share_location = True
        self.alert_volume = 80

        self.combo_source.setCurrentText(self.input_source)
        self.btn_replay_duration.setText(f"{self.replay_duration} sekund")
        self.toggle_mute.setChecked(self.mute_alerts)
        self.toggle_location.setChecked(self.share_location)
        self.slider_volume.setValue(self.alert_volume)
        self._suppress_file_dialog = False

        self.save_settings()
        self.save_feedback_label.setText("Przywrócono domyślne ustawienia i zapisano w Dokumenty/ScanCy.")

    def create_section(self, title_text: str):
        card = QFrame()
        card.setObjectName("ContentCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(20, 16, 20, 16)
        card_layout.setSpacing(10)

        sec_title = QLabel(title_text)
        sec_title.setStyleSheet("color: #4d94db; font-size: 15px; font-weight: 800; background: transparent;")
        card_layout.addWidget(sec_title)

        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFixedHeight(1)
        line.setStyleSheet("background-color: #2f3540; border: none;")
        card_layout.addWidget(line)

        self.sections_layout.addWidget(card)
        return card_layout

    def add_setting_row(self, section_layout: QVBoxLayout, name: str, description: str, control: QWidget):
        row = QHBoxLayout()
        row.setContentsMargins(0, 6, 0, 6)
        row.setSpacing(12)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)

        lbl_name = QLabel(name)
        lbl_name.setStyleSheet("color: #f0f6fc; font-size: 15px; font-weight: 600; background: transparent;")
        text_col.addWidget(lbl_name)

        if description:
            lbl_desc = QLabel(description)
            lbl_desc.setStyleSheet("color: #8b949e; font-size: 13px; background: transparent;")
            text_col.addWidget(lbl_desc)

        row.addLayout(text_col, stretch=1)
        row.addWidget(control)

        section_layout.addLayout(row)



class ScanCyMainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ScanCy")
        self.resize(1480, 810)
        self.setMinimumSize(1300, 700)

        # Zmienne globalne aplikacji
        self.db_connected = DB_CONNECTED
        self.replay_duration = 60
        self.mute_alerts = False
        self.share_location = True
        self.alert_volume = 80
        self.input_source = "Plik (Zdjęcie)"

        # Zmienne lokalizacji (odświeżanie co 1,17 km)
        self.current_lat: float | None = None
        self.current_lon: float | None = None
        self.location_accuracy: float | None = None
        self.location_available: bool = False
        self.current_locality: str | None = None
        self._last_geocoded_lat: float | None = None
        self._last_geocoded_lon: float | None = None
        self._location_worker: LocationWorker | None = None
        self._location_initialized: bool = False

        self._plate_worker: PlateReaderWorker | None = None
        self._camera_worker: CameraWorker | None = None
        self._is_live_scanning: bool = False
        self._live_scan_timer = QTimer(self)
        self._live_scan_timer.setInterval(LIVE_SCAN_INTERVAL_MS)
        self._live_scan_timer.timeout.connect(self._process_next_camera_frame)

        self._db_worker: PlateDbCheckWorker | None = None
        self._last_checked_plate: str = ""
        self._last_ui_signature: tuple | None = None

        self.setStyleSheet(GLOBAL_QSS)

        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QHBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 1. LEWY PANEL NAWIGACYJNY
        left_sidebar = QFrame()
        left_sidebar.setObjectName("LeftSidebar")
        left_sidebar.setFixedWidth(225)
        left_layout = QVBoxLayout(left_sidebar)
        left_layout.setContentsMargins(12, 12, 8, 20)
        left_layout.setSpacing(10)

        logo_label = QLabel(
            '<span style="color:#2d63a8; font-weight:800;">Scan</span>'
            '<span style="color:#4d94db; font-weight:800;">Cy</span>'
        )
        logo_label.setFont(QFont("Segoe UI", 32, QFont.Weight.Bold))
        logo_label.setContentsMargins(2, 0, 0, 20)
        left_layout.addWidget(logo_label)

        self.nav_buttons = []

        top_nav_items = (
            ("SKANER", "skaner", True),
            ("HISTORIA", "historia", False),
            ("BAZA OTOCZENIA", "baza", False),
            ("ALERTY", "alerty", False),
            ("WIADOMOŚCI", "wiadomosci", False),
        )
        for text, page_key, active in top_nav_items:
            btn = QPushButton(text)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setProperty("active", active)
            btn.setObjectName("NavButton")
            btn.clicked.connect(lambda checked, b=btn, k=page_key: self.switch_page(b, k))
            left_layout.addWidget(btn)
            self.nav_buttons.append(btn)

        left_layout.addStretch()

        bottom_nav_items = (
            ("KONTO", "konto", False),
            ("USTAWIENIA", "ustawienia", False),
        )
        for text, page_key, active in bottom_nav_items:
            btn = QPushButton(text)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setProperty("active", active)
            btn.setObjectName("NavButtonBottom")
            btn.clicked.connect(lambda checked, b=btn, k=page_key: self.switch_page(b, k))
            left_layout.addWidget(btn)
            self.nav_buttons.append(btn)

        root_layout.addWidget(left_sidebar)

        # 2. PRAWA STRONA (TOP-BAR + PRAWA)
        main_area = QWidget()
        main_area_layout = QVBoxLayout(main_area)
        main_area_layout.setContentsMargins(0, 0, 0, 0)
        main_area_layout.setSpacing(0)

        top_bar = QWidget()
        top_bar_layout = QHBoxLayout(top_bar)
        top_bar_layout.setContentsMargins(6, 14, 12, 8)
        top_bar_layout.setSpacing(8)

        self.status_title = QLabel("OKOLICA: NIEDOSTĘPNE")
        self.status_title.setObjectName("StatusBanner")
        top_bar_layout.addWidget(self.status_title, stretch=1)

        self.clock_label = QLabel()
        self.clock_label.setObjectName("ClockLabel")
        self.clock_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.clock_label.setFixedWidth(298)
        top_bar_layout.addWidget(self.clock_label)

        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self.tykniecie_zegara)
        self.clock_timer.start(1000)
        self.tykniecie_zegara()

        main_area_layout.addWidget(top_bar)

        self.pages_stack = QStackedWidget()
        self.page_map = {}

        scanner_page = self.Strona_Skaner()
        self.page_map["skaner"] = self.pages_stack.addWidget(scanner_page)

        for key, label_name in (
            ("historia", "Historia"),
            ("baza", "Baza otoczenia"),
            ("alerty", "Alerty"),
            ("wiadomosci", "Wiadomości"),
        ):
            self.page_map[key] = self.pages_stack.addWidget(Strona_TuSieRemontuje(label_name))

        self.account_page = Strona_Konto()
        self.page_map["konto"] = self.pages_stack.addWidget(self.account_page)

        self.location_timer = QTimer(self)
        self.location_timer.timeout.connect(self.refresh_device_location)

        self.settings_page = Strona_Settings(
            db_connected=self.db_connected,
            on_settings_changed=self.sync_settings_variables,
            on_pick_image_file=self.open_test_image
        )
        self.sync_settings_variables(self.settings_page.get_settings_dict())
        self.page_map["ustawienia"] = self.pages_stack.addWidget(self.settings_page)

        main_area_layout.addWidget(self.pages_stack, stretch=1)
        root_layout.addWidget(main_area, stretch=1)

        self.update_analysis(probability=0, plate="XX XXX", in_database=False)

        # Rozgrzanie modelu OCR w tle przy starcie
        threading.Thread(target=get_shared_ocr, daemon=True).start()

    def sync_settings_variables(self, settings: dict):
        # Synchronizuje zmienne skanera z ustawieniami i ogarniecie lokalizacji.
        prev_share = self.share_location
        self.input_source = settings.get("input_source", self.input_source)
        self.replay_duration = int(settings.get("replay_duration", self.replay_duration))
        self.mute_alerts = settings.get("mute_alerts", self.mute_alerts)
        self.share_location = settings.get("share_location", self.share_location)
        self.alert_volume = settings.get("alert_volume", self.alert_volume)

        if hasattr(self, "btn_replay"):
            self.btn_replay.setText(f"💾  POWTÓRKA ({self.replay_duration})")

        if not self.share_location:
            self.location_timer.stop()
            self.current_lat = None
            self.current_lon = None
            self.location_accuracy = None
            self.location_available = False
            self.current_locality = None
            self._last_geocoded_lat = None
            self._last_geocoded_lon = None
            self._location_initialized = True
            self.status_title.setText("OKOLICA: NIEDOSTĘPNE")
        else:
            if not self.location_timer.isActive():
                self.location_timer.start(15000)
            if not self._location_initialized or not prev_share:
                self._location_initialized = True
                self.refresh_device_location()

        if self._is_camera_mode():
            self.start_camera_preview()
        else:
            self.stop_scanning(release_camera=True)

    def refresh_device_location(self):
       # pobieranie lokalizacji oraz miejscowości (co 1,17 km)
        if not self.share_location:
            self.status_title.setText("OKOLICA: NIEDOSTĘPNE")
            return

        if self._location_worker is not None and self._location_worker.isRunning():
            return

        self._location_worker = LocationWorker(
            last_lat=self._last_geocoded_lat,
            last_lon=self._last_geocoded_lon,
            cached_locality=self.current_locality,
            min_distance_km=GEOC_MIN_DISTANCE_KM,
            parent=self
        )
        self._location_worker.location_updated.connect(self._on_location_received)
        self._location_worker.start()

    def _on_location_received(
        self,
        available: bool,
        lat: float,
        lon: float,
        accuracy: float,
        locality: str,
        geocoded_fresh: bool
    ):
        # lokalizacja jak nie działa
        if not self.share_location:
            self.current_lat = None
            self.current_lon = None
            self.location_accuracy = None
            self.location_available = False
            self.current_locality = None
            self.status_title.setText("OKOLICA: NIEDOSTĘPNE")
            return

        # jak jest błąd niewiadomo jaki
        if not available:
            self.current_lat = None
            self.current_lon = None
            self.location_accuracy = None
            self.location_available = False
            self.status_title.setText("BŁĄD LOKALIZACJI")
            return

        self.current_lat = lat
        self.current_lon = lon
        self.location_accuracy = accuracy
        self.location_available = True

        if geocoded_fresh and locality:
            self.current_locality = locality
            self._last_geocoded_lat = lat
            self._last_geocoded_lon = lon
        elif locality:
            self.current_locality = locality

        area_label = self.current_locality.upper() if self.current_locality else "OKOLICA"
        self.status_title.setText(f"{area_label}: WYSOKA SZANSA NA SPOTKANIE")

    def Strona_Skaner(self) -> QWidget:
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        center_panel = QFrame()
        center_panel.setObjectName("CenterPanel")
        center_layout = QVBoxLayout(center_panel)
        center_layout.setContentsMargins(6, 4, 8, 16)
        center_layout.setSpacing(12)

        self.viewport = ScannerViewport()
        center_layout.addWidget(self.viewport, stretch=1)

        bottom_controls = QHBoxLayout()
        bottom_controls.setSpacing(6)

        self.btn_start = QPushButton("▶  START SKANOWANIA")
        self.btn_start.setObjectName("BtnGreen")
        self.btn_start.clicked.connect(self.start_scanning)

        self.btn_stop = QPushButton("■  STOP SKANOWANIA")
        self.btn_stop.setObjectName("BtnGray")
        self.btn_stop.clicked.connect(self.stop_scanning)

        self.btn_mark = QPushButton("✓  OZNACZ POJAZD")
        self.btn_mark.setObjectName("BtnYellow")

        self.btn_replay = QPushButton(f"💾  POWTÓRKA ({self.replay_duration})")
        self.btn_replay.setObjectName("BtnBlue")

        self.btn_share = QPushButton("↪  UDOSTĘPNIJ ALERT")
        self.btn_share.setObjectName("BtnRed")

        for b in (self.btn_start, self.btn_stop, self.btn_mark, self.btn_replay, self.btn_share):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFixedHeight(46)
            b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            bottom_controls.addWidget(b)

        center_layout.addLayout(bottom_controls)
        layout.addWidget(center_panel, stretch=1)

        right_sidebar = QFrame()
        right_sidebar.setObjectName("RightSidebar")
        right_sidebar.setFixedWidth(320)
        right_layout = QVBoxLayout(right_sidebar)
        right_layout.setContentsMargins(10, 0, 12, 16)
        right_layout.setSpacing(7)

        right_layout.addWidget(self.make_divider())

        self.alert_box = QFrame()
        self.alert_box.setObjectName("AlertBox")
        alert_box_layout = QVBoxLayout(self.alert_box)
        alert_box_layout.setContentsMargins(7, 9, 10, 9)
        alert_box_layout.setSpacing(6)

        self.prob_label = QLabel("PRAWDOPODOBIEŃSTWO: 0%")
        self.prob_label.setObjectName("ProbLabel")
        alert_box_layout.addWidget(self.prob_label)

        police_row = QHBoxLayout()
        police_row.setContentsMargins(0, 0, 0, 0)
        police_row.setSpacing(7)

        self.tri_icon = QLabel("▲")
        self.tri_icon.setStyleSheet("color: #d9383a; font-size: 18px; font-weight: bold; background: transparent;")
        self.police_text = QLabel("POTENCJALNA POLICJA")
        self.police_text.setObjectName("PoliceAlertLabel")

        police_row.addWidget(self.tri_icon)
        police_row.addWidget(self.police_text)
        police_row.addStretch()
        alert_box_layout.addLayout(police_row)

        right_layout.addWidget(self.alert_box)
        right_layout.addSpacing(2)

        self.plate_widget = LicensePlateWidget("XX XXXX")
        right_layout.addWidget(self.plate_widget)

        self.db_status_label = QLabel("Brak w bazie!")
        self.db_status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        right_layout.addWidget(self.db_status_label)

        right_layout.addWidget(self.make_divider())

        analysis_header = QLabel("ANALIZA POJAZDU")
        analysis_header.setObjectName("SectionTitle")
        analysis_header.setAlignment(Qt.AlignmentFlag.AlignCenter)
        right_layout.addWidget(analysis_header)

        self.lbl_marka = QLabel()
        self.lbl_model = QLabel()
        self.lbl_rok = QLabel()
        self.lbl_kolor = QLabel()

        for lbl in (self.lbl_marka, self.lbl_model, self.lbl_rok, self.lbl_kolor):
            lbl.setStyleSheet("font-size: 15.5px; padding: 1px 0;")
            lbl.setWordWrap(True)
            right_layout.addWidget(lbl)

        right_layout.addWidget(self.make_divider())

        details_header = QLabel("SZCZEGÓŁY:")
        details_header.setObjectName("SectionTitle")
        details_header.setAlignment(Qt.AlignmentFlag.AlignCenter)
        right_layout.addWidget(details_header)

        right_layout.addSpacing(4)

        self.details_status_label = QLabel("Wkrótce")
        self.details_status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.details_status_label.setStyleSheet("color: #e6edf3; font-size: 17px; font-weight: 500;")
        right_layout.addWidget(self.details_status_label)

        right_layout.addStretch()
        right_layout.addWidget(self.make_divider())

        nearby_header = QLabel("W OKOLICY:")
        nearby_header.setObjectName("SectionTitle")
        nearby_header.setAlignment(Qt.AlignmentFlag.AlignCenter)
        right_layout.addWidget(nearby_header)

        right_layout.addSpacing(4)

        self.nearby_status_label = QLabel("Brak zgłoszeń")
        self.nearby_status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.nearby_status_label.setStyleSheet("color: #e6edf3; font-size: 17px; font-weight: 500;")
        right_layout.addWidget(self.nearby_status_label)

        right_layout.addSpacing(12)
        layout.addWidget(right_sidebar)

        return page

    def switch_page(self, active_btn: QPushButton, page_key: str):
        for btn in self.nav_buttons:
            btn.setProperty("active", btn is active_btn)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        self.pages_stack.setCurrentIndex(self.page_map.get(page_key, 0))


    # moja kreska siedzi bam

    @staticmethod
    def make_divider():
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFixedHeight(1)
        line.setStyleSheet("background-color: #2f3540; border: none; margin: 3px 0;")
        return line

    def tykniecie_zegara(self):
        self.clock_label.setText(QDateTime.currentDateTime().toString("dd.MM.yyyy HH:mm:ss"))

    def update_analysis(
        self,
        probability: int,
        plate: str,
        in_database: bool,
        marka: str = UNKNOWN_VALUE,
        model: str = UNKNOWN_VALUE,
        rok: str = UNKNOWN_VALUE,
        kolor: str = UNKNOWN_VALUE,
        db_category: str = "BRAK"
    ):
        ui_sig = (probability, plate, in_database, marka, model, rok, kolor, db_category)
        if ui_sig == self._last_ui_signature:
            return
        self._last_ui_signature = ui_sig

        self.prob_label.setText(f"PRAWDOPODOBIEŃSTWO: {probability}%")
        self.plate_widget.set_plate(plate)

        is_alert = in_database or (probability >= 76)
        self.tri_icon.setVisible(is_alert)
        self.police_text.setVisible(is_alert)

        if db_category == "SKRADZIONY":
            self.tri_icon.setStyleSheet("color: #00f0ff; font-size: 18px; font-weight: bold; background: transparent;")
            self.police_text.setText("POJAZD SKRADZIONY")
            self.police_text.setStyleSheet("color: #00f0ff; font-weight: 800; background: transparent;")
            self.alert_box.setStyleSheet(
                "background-color: rgba(0, 240, 255, 0.16); border: none; border-radius: 3px;"
            )
            self.prob_label.setStyleSheet(
                "color: #00f0ff; font-size: 17.5px; font-weight: 800; background: transparent;"
            )
            self.db_status_label.setText("SKRADZIONY POJAZD!!!")
            self.db_status_label.setStyleSheet("color: #00f0ff; font-size: 16px; font-weight: 800;")
        else:
            self.tri_icon.setStyleSheet("color: #d9383a; font-size: 18px; font-weight: bold; background: transparent;")
            self.police_text.setText("POTENCJALNA POLICJA")
            self.police_text.setStyleSheet("color: #ff3b3b; font-weight: 800; background: transparent;")

            if is_alert:
                self.alert_box.setStyleSheet(
                    "background-color: rgba(155, 42, 42, 0.24); border: none; border-radius: 3px;"
                )
                self.prob_label.setStyleSheet(
                    "color: #ff3b3b; font-size: 17.5px; font-weight: 800; background: transparent;"
                )
            else:
                self.alert_box.setStyleSheet(
                    "background-color: transparent; border: none; border-radius: 3px;"
                )
                self.prob_label.setStyleSheet(
                    "color: #f0f6fc; font-size: 17.5px; font-weight: 800; background: transparent;"
                )

            if db_category == "POLICJA":
                self.db_status_label.setText("W BAZIE POLICJI!!!")
                self.db_status_label.setStyleSheet("color: #ff3b3b; font-size: 16px; font-weight: 800;")
            elif db_category == "SPRAWDZANIE":
                self.db_status_label.setText("Sprawdzanie w bazie...")
                self.db_status_label.setStyleSheet("color: #e5be3b; font-size: 15px; font-weight: 700;")
            elif db_category == "BLAD":
                self.db_status_label.setText("Błąd połączenia z bazą")
                self.db_status_label.setStyleSheet("color: #ff9800; font-size: 15px; font-weight: 700;")
            else:
                self.db_status_label.setText("Brak w bazie!")
                self.db_status_label.setStyleSheet("color: #1aff4d; font-size: 16px; font-weight: 800;")

        value_color = "#00f0ff" if db_category == "SKRADZIONY" else "#d9383a"
        self.lbl_marka.setText(
            f'<span style="color:#f0f6fc; font-weight:600;">Marka: </span>'
            f'<span style="color:{value_color}; font-weight:700;">{marka}</span>'
        )
        self.lbl_model.setText(
            f'<span style="color:#f0f6fc; font-weight:600;">Model: </span>'
            f'<span style="color:{value_color}; font-weight:700;">{model}</span>'
        )
        self.lbl_rok.setText(
            f'<span style="color:#f0f6fc; font-weight:600;">Rok: </span>'
            f'<span style="color:{value_color}; font-weight:700;">{rok}</span>'
        )
        self.lbl_kolor.setText(
            f'<span style="color:#f0f6fc; font-weight:600;">Kolor: </span>'
            f'<span style="color:{value_color}; font-weight:700;">{kolor}</span>'
        )

    def open_test_image(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Wybierz zdjęcie pojazdu do analizy", "", "Obrazy (*.png *.jpg *.jpeg *.webp *.bmp)"
        )
        if file_path:
            return self.viewport.load_image(file_path)
        return None

    def _is_camera_mode(self) -> bool:
        return self.input_source in ("Kamerka wbudowana", "Kamerka USB")

    def start_camera_preview(self):
        # Urucham podgląd z kmaery
        prefer_usb = (self.input_source == "Kamerka USB")
        if self._camera_worker is not None and self._camera_worker.isRunning():
            if self._camera_worker.prefer_usb == prefer_usb:
                return
            self.stop_camera()

        self.viewport.clear_with_message("Uruchamianie kamerki...")
        self._camera_worker = CameraWorker(prefer_usb=prefer_usb, parent=self)
        self._camera_worker.frame_ready.connect(self.viewport.set_frame)
        self._camera_worker.camera_error.connect(self._on_camera_error)
        self._camera_worker.start()

    def stop_camera(self):
        if self._camera_worker is not None:
            self._camera_worker.stop()
            self._camera_worker.wait(1000)
            self._camera_worker = None

    def _on_camera_error(self, message: str):
        self._is_live_scanning = False
        self._live_scan_timer.stop()
        self.btn_start.setEnabled(True)
        self.btn_start.setText("▶  START SKANOWANIA")
        self.viewport.clear_with_message(message)

    def start_scanning(self):
        # Uruchamia analizę co 600 milisek dla filmóww
        if self._is_camera_mode():
            self.start_camera_preview()
            self._is_live_scanning = True
            self.btn_start.setEnabled(False)
            self.btn_start.setText("●  SKANOWANIE NA ŻYWO")
            if not self._live_scan_timer.isActive():
                self._live_scan_timer.start()
            self._process_next_camera_frame()
            return

        pm = self.viewport.pixmap
        if pm is None or pm.isNull():
            pm = self.open_test_image()
        if pm is not None and not pm.isNull():
            self.analyze_loaded_image(pm, is_live=False)

    def stop_scanning(self, release_camera: bool = True):
        self._is_live_scanning = False
        self._live_scan_timer.stop()
        self._last_checked_plate = ""
        self.btn_start.setEnabled(True)
        self.btn_start.setText("▶  START SKANOWANIA")

        if release_camera and self._is_camera_mode():
            self.stop_camera()
            self.viewport.clear_with_message("Kamerka zatrzymana — kliknij START SKANOWANIA")

    def _process_next_camera_frame(self):
        # uruchamia sie dopiero jak poprzednia analiza sie skonczyła, i pobiera klatke i analizuje
        if not self._is_live_scanning:
            return
        if self._plate_worker is not None and self._plate_worker.isRunning():
            return

        pm = self.viewport.pixmap
        if pm is not None and not pm.isNull():
            self.analyze_loaded_image(pm, is_live=True)

    def analyze_loaded_image(self, pixmap: QPixmap, is_live: bool = False):
        if pixmap is None or pixmap.isNull():
            return
        if self._plate_worker is not None and self._plate_worker.isRunning():
            return

        if not is_live:
            self.btn_start.setEnabled(False)
            self.btn_start.setText("⏳  SKANOWANIE...")

        self._plate_worker = PlateReaderWorker(pixmap=pixmap, parent=self)
        self._plate_worker.plate_read.connect(self._on_plate_read)
        self._plate_worker.finished.connect(self._on_scan_finished)
        self._plate_worker.start()

    def _on_scan_finished(self):
        if not self._is_live_scanning:
            self.btn_start.setEnabled(True)
            self.btn_start.setText("▶  START SKANOWANIA")

    def _on_plate_read(self, plate: str, probability: int):
        compact = "".join(ch for ch in (plate or "").upper() if ch.isalnum())
        if not compact or compact == "X":
            return

        if compact == self._last_checked_plate:
            return

        self._last_checked_plate = compact
        self.update_analysis(
            probability=15,
            plate=plate,
            in_database=False,
            db_category="SPRAWDZANIE"
        )
        self._check_plate_in_supabase(plate)

    def _check_plate_in_supabase(self, plate_display: str):
        # sprawdzamy czy tablica jest w bazie
        if self._db_worker is not None and self._db_worker.isRunning():
            self._db_worker.wait(150)

        print(f"[ScanCy] Sprawdzam w Supabase tablicę: {plate_display}")
        self._db_worker = PlateDbCheckWorker(plate_display=plate_display, parent=self)
        self._db_worker.db_checked.connect(self._on_db_checked)
        self._db_worker.start()

    def _on_db_checked(
        self,
        plate: str,
        db_category: str,
        marka: str,
        model: str,
        rok: str,
        kolor: str
    ):
        # 100% - policja
        # 15% normalnie
        # 1% skardziony
        compact = "".join(ch for ch in (plate or "").upper() if ch.isalnum())
        if compact != self._last_checked_plate:
            return

        if db_category == "BLAD":
            self.db_connected = False
            self.settings_page.set_db_connected(False)
            self.update_analysis(probability=15, plate=plate, in_database=False, db_category="BLAD")
            return

        self.db_connected = True
        self.settings_page.set_db_connected(True)

        if db_category == "POLICJA":
            self.update_analysis(
                probability=100, plate=plate, in_database=True,
                marka=marka, model=model, rok=rok, kolor=kolor, db_category="POLICJA"
            )
        elif db_category == "SKRADZIONY":
            self.update_analysis(
                probability=1, plate=plate, in_database=True,
                marka=marka, model=model, rok=rok, kolor=kolor, db_category="SKRADZIONY"
            )
        else:
            self.update_analysis(
                probability=15, plate=plate, in_database=False,
                marka=marka, model=model, rok=rok, kolor=kolor, db_category="BRAK"
            )

    def closeEvent(self, event):
        self._is_live_scanning = False
        self._live_scan_timer.stop()
        self.location_timer.stop()
        self.stop_camera()

        for worker in (self._plate_worker, self._db_worker, self._location_worker):
            if worker is not None and worker.isRunning():
                worker.wait(500)

        super().closeEvent(event)


if(__name__ == "__main__"):
    app = QApplication(sys.argv)
    window = ScanCyMainWindow()
    window.show()
    sys.exit(app.exec())

