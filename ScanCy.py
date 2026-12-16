# MIŁEK 2026

import asyncio
import ctypes
import json
import math
import os
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

# EXEEEE wywalnie błedów do logów prz
if sys.stdout is None or sys.stderr is None:
    _log_dir = Path.home() / "Documents" / "ScanCy"
    _log_dir.mkdir(parents=True, exist_ok=True)
    _log_file = open(_log_dir / "scancy_debug.log", "w", encoding="utf-8", buffering=1)
    if sys.stdout is None:
        sys.stdout = _log_file
    if sys.stderr is None:
        sys.stderr = _log_file

# EXEEEE SCIEZKI
if getattr(sys, "frozen", False):
    _base_dir = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    _bundled_pdx=_base_dir / "paddlex_cache"
    if _bundled_pdx.is_dir():
        os.environ.setdefault("PADDLE_PDX_CACHE_HOME", str(_bundled_pdx))
    _dll_dirs = [
        _base_dir / "paddle" / "libs",
        _base_dir / "paddle" / "base",
    ]
    _nvidia_dir = _base_dir / "nvidia"
    if _nvidia_dir.is_dir():
        for _sub in _nvidia_dir.rglob("bin"):
            if _sub.is_dir():
                _dll_dirs.append(_sub)
        for _sub in _nvidia_dir.rglob("lib"):
            if _sub.is_dir():
                _dll_dirs.append(_sub)

    _extra_paths = []
    for _d in _dll_dirs:
        if _d.is_dir():
            _d_str = str(_d)
            _extra_paths.append(_d_str)
            if hasattr(os, "add_dll_directory"):
                try:
                    os.add_dll_directory(_d_str)
                except OSError:
                    pass
    if _extra_paths:
        os.environ["PATH"] = os.pathsep.join(_extra_paths) + os.pathsep + os.environ.get("PATH", "")



from PyQt6.QtCore import (
    Qt, QRectF, QPoint, QTimer, QDateTime, QThread, pyqtSignal, QUrl, QBuffer, QIODevice
)
from PyQt6.QtGui import (
    QColor, QFont, QPainter, QPen, QBrush, QPixmap, QImage,
    QLinearGradient, QPainterPath, QTransform, QDesktopServices
)
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
    QLabel, QPushButton, QFrame, QFileDialog, QSizePolicy,
    QStackedWidget, QLineEdit, QScrollArea, QCheckBox, QSlider, QComboBox,
    QDialog
)

try:
    from PyQt6.QtMultimedia import QMediaDevices
except ImportError:
    QMediaDevices = None

_OCR_LOCK = threading.Lock()
_SHARED_OCR = None
_OCR_ON_GPU = False
_GAMMA_LUT = None

SCANNER_VISION_MODES = (
    ("rgb", "RGB + Detekcja OCR"),
    ("contrast", "Luminancja i mapa kontrastu"),
    ("threshold", "Progowanie adaptacyjne (Znaki)"),
)

def _hook(exc_type, exc_value, exc_tb):
    print(f"[ScanCy][ERR-SYS-01] Nieobsłużony wyjątek: {exc_type.__name__}: {exc_value}")
    sys.__excepthook__(exc_type, exc_value, exc_tb)

sys.excepthook = _hook



# CZYTANIE TABLIC PARAMETRY
os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")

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

# LISTA KAMER
def _get_dshow_cameras_windows() -> list[tuple[int, str]]:
    if sys.platform != "win32":
        return []

    class GUID(ctypes.Structure):
        _fields_ = [
            ("Data1", ctypes.c_ulong),
            ("Data2", ctypes.c_ushort),
            ("Data3", ctypes.c_ushort),
            ("Data4", ctypes.c_ubyte * 8),
        ]

    ole32 = ctypes.windll.ole32
    oleaut32 = ctypes.windll.oleaut32

    ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    ole32.CoInitializeEx.restype = ctypes.c_long
    ole32.CoUninitialize.argtypes = []
    ole32.CLSIDFromString.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(GUID)]
    ole32.CLSIDFromString.restype = ctypes.c_long
    ole32.CoCreateInstance.argtypes = [
        ctypes.POINTER(GUID), ctypes.c_void_p, ctypes.c_uint32,
        ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)
    ]
    ole32.CoCreateInstance.restype = ctypes.c_long
    oleaut32.VariantClear.argtypes = [ctypes.c_void_p]
    oleaut32.VariantClear.restype = ctypes.c_long

    def _to_guid(guid_str: str) -> GUID:
        g = GUID()
        ole32.CLSIDFromString(guid_str, ctypes.byref(g))
        return g

    def _vtable_fn(ptr: ctypes.c_void_p, index: int, restype, *argtypes):
        vtable = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        return ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(vtable[index])

    def _release(ptr: ctypes.c_void_p):
        if ptr and ptr.value:
            _vtable_fn(ptr, 2, ctypes.c_ulong)(ptr)

    clsid_sys_dev_enum = _to_guid("{62BE5D10-60EB-11d0-BD3B-00A0C911CE86}")
    iid_create_dev_enum = _to_guid("{29840822-5B84-11D0-BD3B-00A0C911CE86}")
    clsid_video_input = _to_guid("{860BB310-5D01-11d0-BD3B-00A0C911CE86}")
    iid_property_bag = _to_guid("{55272A00-42CB-11CE-8135-00AA004BB851}")

    hr_init = ole32.CoInitializeEx(None, 2)  # COINIT_APARTMENTTHREADED
    need_uninit = hr_init in (0, 1)

    cameras: list[tuple[int, str]] = []
    seen_names: dict[str, int] = {}
    dev_enum = ctypes.c_void_p()
    enum_moniker = ctypes.c_void_p()

    try:
        hr = ole32.CoCreateInstance(
            ctypes.byref(clsid_sys_dev_enum), None, 1,
            ctypes.byref(iid_create_dev_enum), ctypes.byref(dev_enum)
        )
        if hr != 0 or not dev_enum.value:
            return []

        create_enum = _vtable_fn(
            dev_enum, 3, ctypes.c_long,
            ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p), ctypes.c_uint32
        )
        if create_enum(dev_enum, ctypes.byref(clsid_video_input), ctypes.byref(enum_moniker), 0) != 0 or not enum_moniker.value:
            return []

        next_moniker = _vtable_fn(
            enum_moniker, 3, ctypes.c_long,
            ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_uint32)
        )

        idx = 0
        while True:
            moniker = ctypes.c_void_p()
            fetched = ctypes.c_uint32(0)
            if next_moniker(enum_moniker, 1, ctypes.byref(moniker), ctypes.byref(fetched)) != 0 or fetched.value == 0:
                break

            name = f"Kamera #{idx}"
            prop_bag = ctypes.c_void_p()
            bind_storage = _vtable_fn(
                moniker, 9, ctypes.c_long,
                ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)
            )
            if bind_storage(moniker, None, None, ctypes.byref(iid_property_bag), ctypes.byref(prop_bag)) == 0 and prop_bag.value:
                var = (ctypes.c_byte * 24)()
                read_prop = _vtable_fn(
                    prop_bag, 3, ctypes.c_long,
                    ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_void_p
                )
                if read_prop(prop_bag, "FriendlyName", ctypes.byref(var), None) == 0:
                    vt = ctypes.c_uint16.from_buffer(var, 0).value
                    bstr_ptr = ctypes.c_void_p.from_buffer(var, 8).value
                    if vt == 8 and bstr_ptr:
                        raw = ctypes.wstring_at(bstr_ptr).strip()
                        if raw:
                            name = raw
                    oleaut32.VariantClear(ctypes.byref(var))
                _release(prop_bag)

            _release(moniker)

            count = seen_names.get(name, 0) + 1
            seen_names[name] = count
            unique_name = name if count == 1 else f"{name} ({count})"
            cameras.append((idx, unique_name))
            idx += 1

    finally:
        _release(enum_moniker)
        _release(dev_enum)
        if need_uninit:
            ole32.CoUninitialize()

    return cameras

# LISTA I INDEXY KAMEREK
def get_connected_cameras() -> list[tuple[int, str]]:
    if sys.platform == "win32":
        dshow_cams = _get_dshow_cameras_windows()
        if dshow_cams:
            return dshow_cams

    cameras: list[tuple[int, str]] = []
    if QMediaDevices is not None:
        try:
            for idx, cam in enumerate(QMediaDevices.videoInputs()):
                cameras.append((idx, (cam.description() or f"Kamera #{idx}").strip()))
        except Exception:
            pass
    return cameras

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


# DEBUGING PODLĄD 1
def prepare_ocr_rgb_array(image: QImage, max_width: int = 1920, is_live: bool = True):
    global _GAMMA_LUT
    import cv2
    import numpy as np

    if image is None or image.isNull():
        return None

    img = image
    if img.width() > max_width:
        img = img.scaledToWidth(max_width, Qt.TransformationMode.SmoothTransformation)

    if img.format() != QImage.Format.Format_RGB888:
        img = img.convertToFormat(QImage.Format.Format_RGB888)

    w, h = img.width(), img.height()
    if w <= 0 or h <= 0:
        return None

    ptr = img.bits()
    ptr.setsize(h * img.bytesPerLine())
    arr = np.frombuffer(ptr, dtype=np.uint8).reshape((h, img.bytesPerLine()))

    if is_live:
        crop_top = int(h * 0.28)
        crop_bottom = int(h * 0.96)
    else:
        crop_top = 0
        crop_bottom = h

    cropped_h = crop_bottom - crop_top
    if cropped_h <= 20:
        return None

    rgb = arr[crop_top:crop_bottom, : w * 3].reshape((cropped_h, w, 3)).copy()

    if _GAMMA_LUT is None:
        _GAMMA_LUT = np.array([int(((i / 255.0) ** 0.72) * 255) for i in range(256)], dtype=np.uint8)
    rgb = cv2.LUT(rgb, _GAMMA_LUT)

    blurred = cv2.GaussianBlur(rgb, (0, 0), 1.2)
    return cv2.addWeighted(rgb, 1.35, blurred, -0.35, 0)

# DEBUGING PODLĄD 2
def build_ocr_preview_qimage(
    image: QImage,
    max_width: int = 1920,
    is_live: bool = True,
    mode: str = "rgb"
) -> QImage | None:
    import cv2
    import numpy as np

    rgb = prepare_ocr_rgb_array(image, max_width=max_width, is_live=is_live)
    if rgb is None:
        return None

    if mode == "contrast":
        # Dokładna luminancja używana przez filtr _has_plate_contrast + operator Black-Hat (znaki na tle)
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (15, 5))
        blackhat = cv2.morphologyEx(gray, cv2.MORPH_BLACKHAT, kernel)

        vis = cv2.cvtColor(gray, cv2.COLOR_GRAY2RGB)
        # Strefa zbyt głębokiego cienia (p80 < 75) podświetlona delikatnym fioletem/czerwienią
        shadow_mask = gray < 75
        vis[shadow_mask, 0] = np.minimum(255, vis[shadow_mask, 0].astype(np.int16) + 38).astype(np.uint8)
        vis[shadow_mask, 2] = np.minimum(255, vis[shadow_mask, 2].astype(np.int16) + 52).astype(np.uint8)

        # Silny kontrast ciemnych znaków na jasnym tle podświetlony na zielono-cyjanowo
        strong_edge = (gray >= 75) & (blackhat >= 22)
        boost = np.clip(blackhat[strong_edge].astype(np.int16) * 2, 0, 140)
        vis[strong_edge, 1] = np.minimum(255, vis[strong_edge, 1].astype(np.int16) + boost).astype(np.uint8)
        vis[strong_edge, 2] = np.minimum(255, vis[strong_edge, 2].astype(np.int16) + (boost // 2)).astype(np.uint8)
        out_rgb = vis
    elif mode == "threshold":
        # Lokalna binaryzacja pokazująca separację liter od tła tablicy
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        binary = cv2.adaptiveThreshold(
            gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 21, 9
        )
        out_rgb = cv2.cvtColor(binary, cv2.COLOR_GRAY2RGB)
    else:
        out_rgb = rgb

    rgb_contig = np.ascontiguousarray(out_rgb)
    h, w, _ = rgb_contig.shape
    return QImage(rgb_contig.data, w, h, w * 3, QImage.Format.Format_RGB888).copy()

# SKANOWANIE OBRAZU - Podglad
# SKANOWANIE OBRAZU - Podglad
class ScannerViewport(QWidget):
    def __init__(self, on_vision_mode_cycled=None, parent=None):
        super().__init__(parent)
        self.on_vision_mode_cycled = on_vision_mode_cycled
        self.pixmap: QPixmap | None = None
        self.current_image: QImage | None = None
        self._ocr_preview_image: QImage | None = None
        self._show_ocr_vision: bool = False
        self._vision_mode: str = "rgb"
        # Lista krotek: (x1, y1, x2, y2, status_key, label)
        # status_key: "SELECTED" | "CANDIDATE" | "REJECTED"
        self._debug_boxes: list[tuple[int, int, int, int, str, str]] = []
        self._debug_elapsed_ms: float = 0.0
        self._hud_rect = QRectF(12.0, 12.0, 390.0, 50.0)

        self.status_message = ""
        self._is_live_video = False
        self._scaled_cache: tuple[int, int, int, QPixmap] | None = None

        self.setMinimumSize(720, 420)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAcceptDrops(True)

    def _rebuild_ocr_preview(self):
        if not self._show_ocr_vision:
            self._ocr_preview_image = None
            return

        if self._is_live_video and self.current_image is not None and not self.current_image.isNull():
            self._ocr_preview_image = build_ocr_preview_qimage(
                self.current_image, max_width=1920, is_live=True, mode=self._vision_mode
            )
        elif self.pixmap is not None and not self.pixmap.isNull():
            self._ocr_preview_image = build_ocr_preview_qimage(
                self.pixmap.toImage(), max_width=1920, is_live=False, mode=self._vision_mode
            )
        else:
            self._ocr_preview_image = None

    def set_ocr_vision_config(self, enabled: bool, mode: str = "rgb"):
        enabled_bool = bool(enabled)
        valid_modes = {m[0] for m in SCANNER_VISION_MODES}
        clean_mode = mode if mode in valid_modes else "rgb"

        if self._show_ocr_vision == enabled_bool and self._vision_mode == clean_mode:
            return
        self._show_ocr_vision = enabled_bool
        self._vision_mode = clean_mode
        if not enabled_bool:
            self._debug_boxes = []
        self._rebuild_ocr_preview()
        self.update()

    def set_debug_detections(self, boxes: list, elapsed_ms: float):
        self._debug_boxes = boxes or []
        self._debug_elapsed_ms = float(elapsed_ms or 0.0)
        if self._show_ocr_vision:
            self.update()

    def clear_debug_detections(self):
        if self._debug_boxes or self._debug_elapsed_ms > 0.0:
            self._debug_boxes = []
            self._debug_elapsed_ms = 0.0
            if self._show_ocr_vision:
                self.update()

    def mousePressEvent(self, event):
        if (
            self._show_ocr_vision
            and event.button() == Qt.MouseButton.LeftButton
            and self._hud_rect.contains(event.position())
        ):
            keys = [m[0] for m in SCANNER_VISION_MODES]
            next_mode = keys[(keys.index(self._vision_mode) + 1) % len(keys)] if self._vision_mode in keys else "rgb"
            self._vision_mode = next_mode
            self._rebuild_ocr_preview()
            self.update()
            if callable(self.on_vision_mode_cycled):
                self.on_vision_mode_cycled(next_mode)
            event.accept()
            return
        super().mousePressEvent(event)

    def load_image(self, path: str):
        pm = QPixmap(path)
        if not pm.isNull():
            self.pixmap = pm
            self.current_image = None
            self.status_message = ""
            self._is_live_video = False
            self._scaled_cache = None
            self._debug_boxes = []
            self._debug_elapsed_ms = 0.0
            self._rebuild_ocr_preview()
            self.update()
            return pm
        return None

    def set_frame(self, image: QImage):
        if image is not None and not image.isNull():
            self.current_image = image
            self.pixmap = None
            self.status_message = ""
            self._is_live_video = True
            self._scaled_cache = None
            if self._show_ocr_vision:
                self._ocr_preview_image = build_ocr_preview_qimage(
                    image, max_width=1920, is_live=True, mode=self._vision_mode
                )
            else:
                self._ocr_preview_image = None
            self.update()

    def clear_with_message(self, message: str = ""):
        self.pixmap = None
        self.current_image = None
        self._ocr_preview_image = None
        self._debug_boxes = []
        self._debug_elapsed_ms = 0.0
        self.status_message = message
        self._is_live_video = False
        self._scaled_cache = None
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        w, h = self.width(), self.height()

        if self._show_ocr_vision and self._ocr_preview_image is not None and not self._ocr_preview_image.isNull():
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.fillRect(0, 0, w, h, QColor("#12151a"))
            iw, ih = self._ocr_preview_image.width(), self._ocr_preview_image.height()
            if iw > 0 and ih > 0 and w > 0 and h > 0:
                scale = min(w / iw, h / ih)
                dw = iw * scale
                dh = ih * scale
                dx = (w - dw) * 0.5
                dy = (h - dh) * 0.5
                painter.drawImage(
                    QRectF(dx, dy, dw, dh),
                    self._ocr_preview_image,
                    QRectF(0.0, 0.0, float(iw), float(ih))
                )

                # Rysowanie wszystkich ramek diagnostycznych z silnika OCR
                label_font = QFont("Consolas", 9, QFont.Weight.Bold)
                painter.setFont(label_font)
                fm = painter.fontMetrics()

                for x1, y1, x2, y2, status_key, label in self._debug_boxes:
                    bx = dx + x1 * scale
                    by = dy + y1 * scale
                    bw = max(6.0, (x2 - x1) * scale)
                    bh = max(6.0, (y2 - y1) * scale)

                    if status_key == "SELECTED":
                        box_color = QColor("#1aff4d")
                        fill_color = QColor(26, 255, 77, 36)
                        pen_w = 2.4
                    elif status_key == "CANDIDATE":
                        box_color = QColor("#e5be3b")
                        fill_color = QColor(229, 190, 59, 30)
                        pen_w = 1.8
                    else:
                        box_color = QColor("#ff3b3b")
                        fill_color = QColor(255, 59, 59, 24)
                        pen_w = 1.4

                    box_rect = QRectF(bx, by, bw, bh)
                    painter.fillRect(box_rect, fill_color)
                    painter.setPen(QPen(box_color, pen_w))
                    painter.drawRect(box_rect)

                    if label:
                        tw = fm.horizontalAdvance(label) + 10.0
                        th = float(fm.height() + 4)
                        ly = by - th - 2.0 if (by - th - 2.0) >= dy else (by + bh + 2.0)
                        lx = max(dx, min(dx + dw - tw, bx))
                        tag_rect = QRectF(lx, ly, tw, th)
                        painter.fillRect(tag_rect, QColor(18, 21, 26, 225))
                        painter.setPen(QPen(box_color, 1.0))
                        painter.drawRect(tag_rect)
                        painter.setPen(box_color)
                        painter.drawText(tag_rect, Qt.AlignmentFlag.AlignCenter, label)

                # Klikalny HUD debuggera w lewym górnym rogu
                mode_label = dict(SCANNER_VISION_MODES).get(self._vision_mode, "RGB + Detekcja OCR")
                hw_tag = "GPU" if _OCR_ON_GPU else "CPU"
                ms_str = f" | {int(round(self._debug_elapsed_ms))} ms" if self._debug_elapsed_ms > 0 else ""
                line1 = f"DEBUG OCR: {mode_label.upper()}"
                line2 = f"{iw}×{ih}px | {hw_tag}{ms_str} | Ramki: {len(self._debug_boxes)} (kliknij, aby zmienić tryb)"

                painter.setPen(QPen(QColor("#4d94db"), 1.2))
                painter.setBrush(QColor(18, 21, 26, 225))
                painter.drawRoundedRect(self._hud_rect, 6.0, 6.0)

                painter.setPen(QColor("#4d94db"))
                painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
                painter.drawText(QRectF(22.0, 15.0, 370.0, 20.0), Qt.AlignmentFlag.AlignVCenter, line1)

                painter.setPen(QColor("#d8dee6"))
                painter.setFont(QFont("Segoe UI", 8, QFont.Weight.DemiBold))
                painter.drawText(QRectF(22.0, 35.0, 370.0, 20.0), Qt.AlignmentFlag.AlignVCenter, line2)
            return

        if self._is_live_video and self.current_image is not None and not self.current_image.isNull():
            iw, ih = self.current_image.width(), self.current_image.height()
            if iw > 0 and ih > 0 and w > 0 and h > 0:
                scale = max(w / iw, h / ih)
                sw = w / scale
                sh = h / scale
                sx = (iw - sw) * 0.5
                sy = (ih - sh) * 0.5
                painter.drawImage(
                    QRectF(0.0, 0.0, float(w), float(h)),
                    self.current_image,
                    QRectF(sx, sy, sw, sh)
                )
        elif self.pixmap is not None and not self.pixmap.isNull():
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
    frame_ready = pyqtSignal()
    camera_error = pyqtSignal(str)

    def __init__(self, camera_index: int = 0, camera_name: str = "", parent=None):
        super().__init__(parent)
        self.camera_index = camera_index
        self.camera_name = camera_name or f"Kamera #{camera_index}"
        self._running = True
        self._frame_lock = threading.Lock()
        self._latest_frame: QImage | None = None
        self._sharp_buffer: list[tuple[float, QImage]] = []

    def take_latest_frame(self) -> QImage | None:
        with self._frame_lock:
            img = self._latest_frame
            self._latest_frame = None
            return img

    # MAGICZNE DZIEŁO OSTROŚCI
    def take_sharpest_frame(self) -> QImage | None:
        with self._frame_lock:
            if not self._sharp_buffer:
                return None
            _, best_img = max(self._sharp_buffer, key=lambda item: item[0])
            self._sharp_buffer.clear()
            return best_img

    def stop(self):
        self._running = False

    def run(self):
        try:
            import cv2
        except ImportError:
            self.camera_error.emit("Brak biblioteki OpenCV (uruchom: pip install opencv-python)")
            return

        if not self._running:
            return

        backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
        cap = cv2.VideoCapture(self.camera_index, backend)
        if not cap.isOpened():
            cap.release()
            cap = cv2.VideoCapture(self.camera_index)

        if not cap.isOpened():
            cap.release()
            self.camera_error.emit(f"Nie udało się uruchomić kamery: {self.camera_name}")
            return

        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)

        print(f"[ScanCy] Połączono z kamerą: {self.camera_name} (indeks {self.camera_index})")

        try:
            while self._running:
                ret, frame = cap.read()
                if not ret or frame is None:
                    self.msleep(20)
                    continue

                h, w = frame.shape[:2]
                roi = frame[int(h * 0.35):int(h * 0.92), int(w * 0.12):int(w * 0.88)]
                if roi.size > 0:
                    small_gray = cv2.cvtColor(cv2.resize(roi, (320, 140)), cv2.COLOR_BGR2GRAY)
                    sharpness = float(cv2.Laplacian(small_gray, cv2.CV_64F).var())
                else:
                    sharpness = 0.0

                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                qimg = QImage(rgb.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()

                with self._frame_lock:
                    had_unconsumed = self._latest_frame is not None
                    self._latest_frame = qimg
                    self._sharp_buffer.append((sharpness, qimg))
                    if len(self._sharp_buffer) > 5:
                        self._sharp_buffer.pop(0)

                if not had_unconsumed:
                    self.frame_ready.emit()
                self.msleep(10)
        finally:
            cap.release()
            print(f"[ScanCy] Zwolniono kamerę: {self.camera_name} (indeks {self.camera_index})")


def get_shared_ocr():
    global _SHARED_OCR, _OCR_ON_GPU
    with _OCR_LOCK:
        if _SHARED_OCR is None:
            import numpy as np
            t0 = time.perf_counter()

            if getattr(sys, "frozen", False):
                try:
                    import paddlex.utils.deps as _pdx_deps
                    _pdx_deps.require_extra = lambda *args, **kwargs: None
                except Exception:
                    pass

            from paddleocr import PaddleOCR

            # 1. Karta graficzna NVIDIA CUDA — pełne 1920 px + PP-OCRv6_medium_rec
            try:
                import paddle
                if paddle.is_compiled_with_cuda() and paddle.device.cuda.device_count() > 0:
                    gpu_name = paddle.device.cuda.get_device_name(0)
                    ocr_gpu = PaddleOCR(
                        device="gpu:0",
                        text_detection_model_name="PP-OCRv6_small_det",
                        text_recognition_model_name="PP-OCRv6_medium_rec",
                        text_det_limit_side_len=1920,
                        text_det_limit_type="max",
                        text_det_thresh=0.18,
                        text_det_box_thresh=0.32,
                        text_det_unclip_ratio=1.85,
                        use_doc_orientation_classify=False,
                        use_doc_unwarping=False,
                        use_textline_orientation=False,
                    )
                    ocr_gpu.predict(np.zeros((64, 192, 3), dtype=np.uint8))

                    _SHARED_OCR = ocr_gpu
                    _OCR_ON_GPU = True
                    print(f"[ScanCy] Model OCR rozgrzany w {time.perf_counter() - t0:.2f}s | Tryb: GPU ({gpu_name}) | PP-OCRv6_medium_rec")
                    return _SHARED_OCR
            except Exception as gpu_err:
                print(f"[ScanCy] GPU niedostępne ({gpu_err}), przełączam na CPU...")

            # 2. Tryb awaryjny CPU (z obejściem błędu oneDNN w PaddlePaddle 3.3.1)
            _OCR_ON_GPU = False
            os.environ["PADDLE_PDX_ENABLE_MKLDNN_BYDEFAULT"] = "0"
            try:
                import paddle
                if hasattr(paddle, "set_flags"):
                    paddle.set_flags({"FLAGS_use_mkldnn": 0, "FLAGS_enable_pir_in_executor": 0})
            except Exception:
                pass

            cpu_workers = min(6, os.cpu_count() or 4)
            try:
                _SHARED_OCR = PaddleOCR(
                    device="cpu",
                    text_detection_model_name="PP-OCRv6_tiny_det",
                    text_recognition_model_name="PP-OCRv6_small_rec",
                    text_det_limit_side_len=1280,
                    text_det_limit_type="max",
                    text_det_thresh=0.18,
                    text_det_box_thresh=0.34,
                    text_det_unclip_ratio=1.85,
                    cpu_threads=cpu_workers,
                    use_doc_orientation_classify=False,
                    use_doc_unwarping=False,
                    use_textline_orientation=False,
                    enable_mkldnn=False,
                )
            except Exception as cpu_err:
                print(f"[ScanCy] Fallback na PP-OCRv5 mobile CPU ({cpu_err})...")
                _SHARED_OCR = PaddleOCR(
                    device="cpu",
                    text_detection_model_name="PP-OCRv5_mobile_det",
                    text_recognition_model_name="PP-OCRv5_mobile_rec",
                    use_doc_orientation_classify=False,
                    use_doc_unwarping=False,
                    use_textline_orientation=False,
                    enable_mkldnn=False,
                )

            print(f"[ScanCy] Model OCR rozgrzany w {time.perf_counter() - t0:.2f}s | Tryb: CPU ({cpu_workers} wątki)")
    return _SHARED_OCR

class OcrWarmupWorker(QThread):
    ocr_ready = pyqtSignal(bool, str)

    def run(self):
        try:
            ocr = get_shared_ocr()
            if ocr is not None:
                self.ocr_ready.emit(True, "")
            else:
                self.ocr_ready.emit(False, "Nie udało się zainicjować modelu OCR")
        except Exception as e:
            print(f"[ScanCy] Błąd inicjalizacji OCR przy starcie: {e}")
            traceback.print_exc()
            self.ocr_ready.emit(False, str(e))

# czytanie tablic z obrazu - PaddleOCR




# połaczenie z bazą i sprawdzanie
class PlateReaderWorker(QThread):
    plate_read=pyqtSignal(str, int, int)
    scan_finished=pyqtSignal(int)
    debug_analyzed=pyqtSignal(list, float)

    _CROP_TOP_RATIO=0.28
    _CROP_BOTTOM_RATIO=0.99 # dla stopchama - 95

    def __init__(self, parent=None):
        super().__init__(parent)
        self._running = True
        self._lock = threading.Lock()
        self._event = threading.Event()
        self._pending_task: tuple[QImage, bool, int] | None = None
        self._busy = False

    def is_busy(self) -> bool:
        with self._lock:
            return self._busy or (self._pending_task is not None)

    def submit(self, image: QImage, is_live: bool, generation: int):
        if image is None or image.isNull():
            return
        with self._lock:
            self._pending_task = (image, is_live, generation)
        self._event.set()

    def stop(self):
        self._running = False
        self._event.set()

    def run(self):
        while self._running:
            self._event.wait()
            self._event.clear()
            if not self._running:
                break

            with self._lock:
                task = self._pending_task
                self._pending_task = None
                if task is None:
                    continue
                self._busy = True

            try:
                qimg, is_live, gen=task
                max_w=1920
                rgb=prepare_ocr_rgb_array(qimg, max_width=max_w, is_live=is_live)
                if rgb is not None:
                    plate_formatted, prob=self._extract_plate_from_rgb(rgb)
                    if plate_formatted:
                        self.plate_read.emit(plate_formatted, prob, gen)
            finally:
                with self._lock:
                    self._busy=False
                self.scan_finished.emit(gen)

    @staticmethod
    def _box_metrics(box) -> tuple[float, float, float, float, tuple[int, int, int, int] | None]:
        # Zwraca (pole_px, proporcja_w_do_h, srodek_x, srodek_y, (x1, y1, x2, y2)).
        if box is None:
            return 0.0, 0.0, 0.0, 0.0, None
        try:
            if len(box)==4 and not hasattr(box[0], "__len__"):
                x1, y1, x2, y2=float(box[0]), float(box[1]), float(box[2]), float(box[3])
                w=max(0.0, x2-x1)
                h=max(0.0, y2-y1)
                aspect=(w / h) if h>0.0 else 0.0
                return w * h, aspect, (x1+x2) * 0.5, (y1+y2) * 0.5, (int(x1), int(y1), int(x2), int(y2))

            pts=[(float(pt[0]), float(pt[1])) for pt in box]
            if not pts:
                return 0.0, 0.0, 0.0, 0.0, None

            xs=[p[0] for p in pts]
            ys=[p[1] for p in pts]
            x1, x2=min(xs), max(xs)
            y1, y2=min(ys), max(ys)
            rect=(int(x1), int(y1), int(x2), int(y2))

            if len(pts)==4:
                e1=math.hypot(pts[1][0]-pts[0][0], pts[1][1]-pts[0][1])
                e2=math.hypot(pts[2][0]-pts[1][0], pts[2][1]-pts[1][1])
                e3=math.hypot(pts[3][0]-pts[2][0], pts[3][1]-pts[2][1])
                e4=math.hypot(pts[0][0]-pts[3][0], pts[0][1]-pts[3][1])
                true_w=max((e1+e3) * 0.5, (e2+e4) * 0.5)
                true_h=min((e1+e3) * 0.5, (e2+e4) * 0.5)
                aspect=(true_w / true_h) if true_h>0.0 else 0.0
                return true_w * true_h, aspect, (x1+x2) * 0.5, (y1+y2) * 0.5, rect

            w=max(0.0, x2-x1)
            h=max(0.0, y2-y1)
            aspect=(w / h) if h>0.0 else 0.0
            return w * h, aspect, (x1+x2) * 0.5, (y1+y2) * 0.5, rect
        except Exception:
            return 0.0, 0.0, 0.0, 0.0, None

    @staticmethod
    def _evaluate_plate_contrast(rgb, rect: tuple[int, int, int, int] | None) -> tuple[bool, float, float]:
        if rect is None:
            return True, 255.0, 255.0
        import numpy as np

        h, w=rgb.shape[:2]
        x1=max(0, min(w-1, rect[0]))
        y1=max(0, min(h-1, rect[1]))
        x2=max(0, min(w, rect[2]))
        y2=max(0, min(h, rect[3]))

        if (x2-x1)<16 or (y2-y1)<8:
            return True, 255.0, 255.0

        patch=rgb[y1:y2, x1:x2].astype(np.float32)
        gray=0.299 * patch[:, :, 0]+0.587 * patch[:, :, 1]+0.114 * patch[:, :, 2]

        p20=float(np.percentile(gray, 20))
        p80=float(np.percentile(gray, 80))
        diff=p80-p20
        return (p80>=75.0 and diff>=32.0), p80, diff

    _TO_LETTER=str.maketrans({"0": "O", "1": "I", "2": "Z", "4": "A", "5": "S", "6": "G", "8": "B"})
    _TO_DIGIT=str.maketrans({"O": "0", "D": "0", "Q": "0", "I": "1", "L": "1", "Z": "2", "S": "5", "G": "6", "B": "8"})

    @classmethod
    def _match_suffix_pattern(cls, suffix: str, patterns: tuple[str, ...]) -> str | None:
        for pat in patterns:
            if len(suffix)!=len(pat):
                continue
            out=[]
            ok=True
            for ch, kind in zip(suffix, pat):
                mapped=ch.translate(cls._TO_LETTER if kind=="L" else cls._TO_DIGIT)
                if kind=="L":
                    if not (mapped.isascii() and mapped.isalpha()):
                        ok=False
                        break
                else:
                    if not mapped.isdigit():
                        ok=False
                        break
                out.append(mapped)
            if ok:
                return "".join(out)
        return None

    @classmethod
    def _parse_polish_plate(cls, raw_text: str) -> str:
        if not raw_text:
            return ""

        parts=["".join(ch for ch in part.upper() if ch.isascii() and ch.isalnum()) for part in raw_text.split()]
        parts=[p for p in parts if p]
        cleaned="".join(parts)
        if not (5<=len(cleaned)<=8):
            return ""

        def _try_2_letter() -> str:
            if len(cleaned)!=7:
                return ""
            p2=cleaned[:2].translate(cls._TO_LETTER)
            if p2.isalpha():
                s2=cls._match_suffix_pattern(cleaned[2:], ("DDDDD", "DDDDL", "DDDLL", "DLDDD", "DLLDD"))
                if s2:
                    return f"{p2} {s2}"
            return ""

        def _try_3_letter() -> str:
            if len(cleaned) not in (7, 8):
                return ""
            p3=cleaned[:3].translate(cls._TO_LETTER)
            if p3.isalpha():
                patterns_3=(("LDDD", "DDLL", "DLDD", "DDLD", "DLLD", "LLDD", "DDDD") if len(cleaned)==7 else ("DDDDD", "DDDDL", "DDDLL", "LDDDD", "LLDDD"))
                s3=cls._match_suffix_pattern(cleaned[3:], patterns_3)
                if s3:
                    return f"{p3} {s3}"
            return ""

        # 1. Jeśli OCR wyraźnie rozdzielił prefiks spacją (np. "WLI V818" vs "WL 1V818"), trzymamy się tego podziału
        if len(parts)==2 and len(parts[0])==3:
            res=_try_3_letter() or _try_2_letter()
            if res:
                return res
        elif len(parts)==2 and len(parts[0])==2:
            res=_try_2_letter() or _try_3_letter()
            if res:
                return res
        else:
            # 2. Bez spacji: gdy 3. znak jest literą (np. 'I' w WLIV818), najpierw sprawdzamy prefiks 3-literowy
            if len(cleaned) in (7, 8) and cleaned[2].isalpha():
                res=_try_3_letter() or _try_2_letter()
            else:
                res=_try_2_letter() or _try_3_letter()
            if res:
                return res

        # 3. Tablice indywidualne (5-7 znaków: L + cyfra + 3..5 znaków)
        if len(cleaned) in (5, 6, 7):
            first=cleaned[0].translate(cls._TO_LETTER)
            second=cleaned[1].translate(cls._TO_DIGIT)
            if first.isalpha() and second.isdigit():
                tail=cleaned[2:]
                if sum(c.isalpha() for c in tail)>=2:
                    return f"{first}{second} {tail}"

        return ""

    def _extract_plate_from_rgb(self, rgb) -> tuple[str, int]:
        if rgb is None:
            return "", 0

        img_h, img_w=rgb.shape[:2]
        ocr=get_shared_ocr()
        candidates: list[tuple[str, float, float, float, float, float, tuple[int, int, int, int] | None]]=[]

        try:
            t0=time.perf_counter()
            if hasattr(ocr, "predict"):
                outputs=ocr.predict(rgb)
                for item in outputs or []:
                    res=item.get("res", item) if isinstance(item, dict) else getattr(item, "res", item)
                    if isinstance(res, dict):
                        texts=res.get("rec_texts") or []
                        scores=res.get("rec_scores") or [0.8] * len(texts)
                        boxes=res.get("rec_polys")
                        if boxes is None or len(boxes)==0:
                            boxes=res.get("dt_polys")
                        if boxes is None or len(boxes)==0:
                            boxes=res.get("rec_boxes")
                        if boxes is None:
                            boxes=[]

                        for idx, (t, s) in enumerate(zip(texts, scores)):
                            if t:
                                box=boxes[idx] if idx<len(boxes) else None
                                area, aspect, cx, cy, rect=self._box_metrics(box)
                                candidates.append((str(t), float(s), area, aspect, cx, cy, rect))
            else:
                res=ocr.ocr(rgb, cls=False)
                for block in res or []:
                    for line in block or []:
                        if len(line)>=2 and isinstance(line[1], (list, tuple)) and len(line[1])>=2:
                            box=line[0] if len(line)>=1 else None
                            area, aspect, cx, cy, rect=self._box_metrics(box)
                            candidates.append((str(line[1][0]), float(line[1][1]), area, aspect, cx, cy, rect))
            elapsed=time.perf_counter()-t0
        except Exception as e:
            print(f"[ScanCy] Błąd PaddleOCR: {e}")
            traceback.print_exc()
            self.debug_analyzed.emit([], 0.0)
            return "", 0

        valid_plates: list[tuple[float, str, float, float, tuple[int, int, int, int] | None, float, float]]=[]
        low_conf_plates: list[tuple[str, float, float]]=[]
        debug_entries: list[dict]=[]

        for raw_txt, score, area, aspect, cx, cy, rect in candidates:
            clean_preview="".join(ch for ch in raw_txt.upper() if ch.isascii() and (ch.isalnum() or ch==" ")).strip()[:14]
            pct=max(1, int(round(score * 100)))

            if area>0.0 and area<220.0:
                if rect:
                    debug_entries.append({"rect": rect, "status": "REJECTED", "label": f"{clean_preview} | POLE {int(area)}px"})
                continue
            if aspect>0.0 and not (1.75<=aspect<=8.2):
                if rect:
                    debug_entries.append({"rect": rect, "status": "REJECTED", "label": f"{clean_preview} | PROP {aspect:.1f}"})
                continue

            formatted=self._parse_polish_plate(raw_txt)
            if not formatted:
                if rect:
                    debug_entries.append({"rect": rect, "status": "REJECTED", "label": f"{clean_preview} ({pct}%) | FORMAT"})
                continue

            if score<0.45:
                low_conf_plates.append((formatted, score, area))
                if rect:
                    debug_entries.append({"rect": rect, "status": "REJECTED", "label": f"{formatted} | PEWNOŚĆ {pct}%"})
                continue

            cx_norm=(cx / img_w) if img_w>0 else 0.5
            cy_norm=(cy / img_h) if img_h>0 else 0.5

            if cy_norm<0.14 and (cx_norm<0.12 or cx_norm>0.88):
                if rect:
                    debug_entries.append({"rect": rect, "status": "REJECTED", "label": f"{formatted} | ROG KADRU"})
                continue

            contrast_ok, p80, diff=self._evaluate_plate_contrast(rgb, rect)
            if not contrast_ok:
                if rect:
                    debug_entries.append({"rect": rect, "status": "REJECTED", "label": f"{formatted} ({pct}%) | KONTRAST p80:{int(p80)} Δ:{int(diff)}"})
                continue

            compact=formatted.replace(" ", "")
            format_weight=1.60 if len(compact)>=7 else 0.35
            center_weight=max(0.85, 1.05-abs(cx_norm-0.50) * 0.4)
            vertical_weight=0.80+0.40 * cy_norm

            rank_score=max(area, 300.0) * score * format_weight * center_weight * vertical_weight
            valid_plates.append((rank_score, formatted, score, area, rect, p80, diff))

        if low_conf_plates:
            low_str=", ".join(f"{p} ({max(1, int(round(s * 100)))}%, pole: {int(a)}px)" for p, s, a in low_conf_plates)
            print(f"[ScanCy] Poniżej progu 45%: {low_str}")

        best_item=max(valid_plates, key=lambda item: item[0]) if valid_plates else None

        for item in valid_plates:
            _, fmt, sc, ar, rc, p80, diff=item
            if rc is None:
                continue
            is_best=(item is best_item)
            pct=max(1, int(round(sc * 100)))
            debug_entries.append({"rect": rc, "status": "SELECTED" if is_best else "CANDIDATE", "label": f"{fmt} | {pct}% | p80:{int(p80)} Δ:{int(diff)} | {int(ar)}px"})

        formatted_boxes=[(d["rect"][0], d["rect"][1], d["rect"][2], d["rect"][3], d["status"], d["label"]) for d in debug_entries if d.get("rect") is not None]
        self.debug_analyzed.emit(formatted_boxes, elapsed * 1000.0)

        if best_item is None:
            return "", 0

        _, best_plate, best_score, best_area, _, _, _=best_item
        prob=max(1, min(99, int(round(best_score * 100))))
        print(f"[ScanCy] OCR ({elapsed:.2f}s) -> Wybrana tablica: {best_plate} "
              f"({prob}%, pole: {int(best_area)}px, kandydatów: {len(valid_plates)})")
        return best_plate, prob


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

class PlateDbInsertWorker(QThread):
    # (success, category, plate_display, message)
    insert_finished = pyqtSignal(bool, str, str, str)

    def __init__(self, category: str, plate_compact: str, plate_display: str, frame_image: QImage | None = None, lokalizacja: str = "", viewport_aspect: float = 921 / 692, parent=None):
        super().__init__(parent)
        self.category=category  # "POLICJA" | "SKRADZIONY"
        self.plate_compact=plate_compact.strip().upper()
        self.plate_display=plate_display.strip().upper()
        self.frame_image=frame_image.copy() if (frame_image is not None and not frame_image.isNull()) else None
        self.lokalizacja=lokalizacja.strip()
        self.viewport_aspect=viewport_aspect if viewport_aspect>0 else (921 / 692)

    @staticmethod
    def _qimage_to_fhd_jpeg(img: QImage | None, aspect_ratio: float = 921 / 692) -> bytes | None:
        if img is None or img.isNull():
            return None

        w, h=img.width(), img.height()

        crop_h=int(h * 0.62)
        crop_w=int(crop_h * aspect_ratio)
        if crop_w>w:
            crop_w=w
            crop_h=max(1, int(crop_w / aspect_ratio))

        crop_x=max(0, (w-crop_w) // 2)
        crop_y=max(0, min(h-crop_h, int(h * 0.26)))

        cropped=img.copy(crop_x, crop_y, crop_w, crop_h)

        if cropped.width()>1920 or cropped.height()>1080:
            cropped=cropped.scaled(1920, 1080, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation, )

        buf=QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        ok=cropped.save(buf, "JPEG", 85)
        data=bytes(buf.data()) if ok else None
        buf.close()
        return data if data else None

    def _upload_frame_to_storage(self, jpeg_bytes: bytes) -> str | None:
        # wgrywanie do bazy zdjec i zwracanie url
        file_path = f"vehicles/{int(time.time() * 1000)}_{os.urandom(3).hex()}.jpg"
        upload_url = f"{SUPABASE_URL}/storage/v1/object/pojazdy_zdjecia/{file_path}"
        headers = {
            "apikey": SUPABASE_ANON_KEY,
            "Authorization": f"Bearer {SUPABASE_ANON_KEY}",
            "Content-Type": "image/jpeg",
            "x-upsert": "true",
        }

        try:
            req = urllib.request.Request(upload_url, data=jpeg_bytes, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=8.0) as resp:
                _ = resp.read()
            public_url = f"{SUPABASE_URL}/storage/v1/object/public/pojazdy_zdjecia/{file_path}"
            print(f"[ScanCy] Wgrano klatkę do pojazdy_zdjecia: {public_url}")
            return public_url
        except urllib.error.HTTPError as e:
            err_txt = e.read().decode("utf-8", errors="replace")
            print(f"[ScanCy] Błąd Storage (pojazdy_zdjecia) HTTP {e.code}: {err_txt}")
            return None
        except Exception as e:
            print(f"[ScanCy] Błąd połączenia ze Storage: {e}")
            return None

    def _find_existing_vehicle(self, table_name: str, headers: dict[str, str]) -> dict | None:
        # sprawdza czy juz istenieje
        candidates = [self.plate_compact]
        if self.plate_display and self.plate_display != self.plate_compact:
            candidates.append(self.plate_display)

        for candidate in candidates:
            encoded = urllib.parse.quote(candidate, safe="")
            query_url = f"{SUPABASE_URL}/rest/v1/{table_name}?select=id,rejestracja,zdjecia&rejestracja=eq.{encoded}&limit=1"
            try:
                req = urllib.request.Request(query_url, headers=headers, method="GET")
                with urllib.request.urlopen(req, timeout=5.0) as resp:
                    rows = json.loads(resp.read().decode("utf-8"))
                if isinstance(rows, list) and rows:
                    return rows[0]
            except Exception as e:
                print(f"[ScanCy] Błąd sprawdzania duplikatu w '{table_name}': {e}")
        return None

    def run(self):
        table_name = "radiowozy" if self.category == "POLICJA" else "skradzione"
        rest_headers = {
            "apikey": SUPABASE_ANON_KEY,
            "Authorization": f"Bearer {SUPABASE_ANON_KEY}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Prefer": "return=representation",
        }

        photo_url: str | None = None
        jpeg_bytes=self._qimage_to_fhd_jpeg(self.frame_image, self.viewport_aspect)
        if jpeg_bytes:
            photo_url = self._upload_frame_to_storage(jpeg_bytes)

        existing = self._find_existing_vehicle(table_name, rest_headers)

        try:
            if existing is not None:
                # Tak jak na stronie: jeśli pojazd istnieje, dopisujemy nowe zdjęcie do jego galerii
                if not photo_url:
                    self.insert_finished.emit(
                        False, self.category, self.plate_display,
                        f"Pojazd {self.plate_display} jest już w bazie (nie udało się wgrać nowej klatki)."
                    )
                    return

                old_photos = existing.get("zdjecia")
                if not isinstance(old_photos, list):
                    old_photos = [old_photos] if old_photos else []
                merged_photos = [*old_photos, photo_url]

                row_id = urllib.parse.quote(str(existing["id"]), safe="")
                patch_url = f"{SUPABASE_URL}/rest/v1/{table_name}?id=eq.{row_id}"
                body = json.dumps({"zdjecia": merged_photos}, ensure_ascii=False).encode("utf-8")
                req = urllib.request.Request(patch_url, data=body, headers=rest_headers, method="PATCH")
                with urllib.request.urlopen(req, timeout=6.0) as resp:
                    _ = resp.read()

                print(f"[ScanCy] Dołączono klatkę do istniejącego pojazdu w '{table_name}': {self.plate_compact}")
                self.insert_finished.emit(
                    True, self.category, self.plate_display,
                    f"Dołączono aktualną klatkę do pojazdu {self.plate_display}!"
                )
                return

            opis_txt = f"Zgłoszono ze skanera ScanCy ({self.lokalizacja})" if self.lokalizacja else "Zgłoszono ze skanera ScanCy"
            payload = {
                "marka": "",
                "model": "",
                "rok": None,
                "kolor": "",
                "rejestracja": self.plate_compact,
                "opis": opis_txt,
                "zdjecia": [photo_url] if photo_url else [],
            }

            post_url = f"{SUPABASE_URL}/rest/v1/{table_name}"
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            req = urllib.request.Request(post_url, data=body, headers=rest_headers, method="POST")
            with urllib.request.urlopen(req, timeout=6.0) as resp:
                _ = resp.read()

            print(f"[ScanCy] Dodano nowy pojazd do '{table_name}': {self.plate_compact} (zdjęcie: {bool(photo_url)})")
            msg = (
                f"Dodano {self.plate_display} wraz ze zdjęciem na stronę!"
                if photo_url
                else f"Dodano {self.plate_display} do bazy (uwaga: błąd wysyłki zdjęcia)."
            )
            self.insert_finished.emit(True, self.category, self.plate_display, msg)

        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="replace")
            print(f"[ScanCy] HTTP {e.code} podczas zapisu do '{table_name}': {err_body}")
            self.insert_finished.emit(
                False, self.category, self.plate_display,
                f"Błąd zapisu do bazy (HTTP {e.code}). Sprawdź konsolę."
            )
        except Exception as e:
            print(f"[ScanCy] Błąd połączenia przy zapisie do '{table_name}': {e}")
            self.insert_finished.emit(
                False, self.category, self.plate_display,
                "Brak połączenia z serwerem bazy danych."
            )

# PANELE WYBORU
class CategoryChoiceCard(QFrame):
    clicked = pyqtSignal()

    def __init__(
        self,
        badge_text: str,
        title_text: str,
        description_text: str,
        accent_hex: str,
        badge_bg_rgba: str,
        hover_border_hex: str,
        parent=None
    ):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(285)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self.setStyleSheet(f"""
            CategoryChoiceCard {{
                background-color: #16191e;
                border: 1.5px solid #282e38;
                border-radius: 14px;
            }}
            CategoryChoiceCard:hover {{
                background-color: #1b2028;
                border: 1.5px solid {hover_border_hex};
            }}
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 26, 28, 24)
        layout.setSpacing(14)

        badge_row = QHBoxLayout()
        badge = QLabel(badge_text)
        badge.setStyleSheet(
            f"color: {accent_hex}; background-color: {badge_bg_rgba}; "
            "font-size: 11.5px; font-weight: 800; letter-spacing: 0.8px; "
            "border-radius: 6px; padding: 5px 12px;"
        )
        badge_row.addWidget(badge)
        badge_row.addStretch()
        layout.addLayout(badge_row)

        layout.addSpacing(4)

        title = QLabel(title_text)
        title.setStyleSheet(
            f"color: {accent_hex}; font-size: 28px; font-weight: 800; background: transparent;"
        )
        layout.addWidget(title)

        desc = QLabel(description_text)
        desc.setWordWrap(True)
        desc.setStyleSheet(
            "color: #8b949e; font-size: 14px; line-height: 1.45; background: transparent;"
        )
        layout.addWidget(desc)

        layout.addStretch()

        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setFixedHeight(1)
        divider.setStyleSheet("background-color: #252b34; border: none;")
        layout.addWidget(divider)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 4, 0, 0)
        lbl_open = QLabel("Kliknij, aby dodać teraz")
        lbl_open.setStyleSheet(f"color: {accent_hex}; font-size: 14.5px; font-weight: 700; background: transparent;")
        lbl_arrow = QLabel("→")
        lbl_arrow.setStyleSheet(f"color: {accent_hex}; font-size: 17px; font-weight: 800; background: transparent;")
        footer.addWidget(lbl_open)
        footer.addStretch()
        footer.addWidget(lbl_arrow)
        layout.addLayout(footer)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self.clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)


class OznaczPojazdDialog(QDialog):
    # (category, plate_display)
    vehicle_added = pyqtSignal(str, str)

    def __init__(
        self,
        initial_plate: str = "",
        frame_image: QImage | None = None,
        initial_locality: str = "",
        viewport_aspect: float = 921 / 692,
        parent=None
    ):
        super().__init__(parent)
        self.setWindowTitle("Oznacz pojazd — ScanCy")
        self.setModal(True)
        self.setMinimumSize(820, 420)
        self.resize(860, 445)

        self._plate_compact, self._plate_formatted = self._parse_plate_formats(initial_plate)
        self._frame_image = frame_image.copy() if (frame_image is not None and not frame_image.isNull()) else None
        self._locality = (initial_locality or "").strip()
        self._viewport_aspect = viewport_aspect if viewport_aspect > 0 else (921 / 692)
        self._insert_worker: PlateDbInsertWorker | None = None

        self.setStyleSheet("""
            QDialog {
                background-color: #12151a;
                border: 1px solid #2f3540;
            }
            QLabel {
                background: transparent;
            }
        """)

        root = QVBoxLayout(self)
        root.setContentsMargins(26, 20, 26, 20)
        root.setSpacing(16)

        top_bar = QHBoxLayout()
        lbl_title = QLabel("OZNACZ POJAZD W BAZIE")
        lbl_title.setStyleSheet("color: #f0f6fc; font-size: 19px; font-weight: 800; letter-spacing: 0.5px;")
        top_bar.addWidget(lbl_title)
        top_bar.addSpacing(14)

        plate_pill_text = self._plate_formatted if self._plate_formatted else "BRAK TABLICY"
        plate_pill_color = "#1aff4d" if self._plate_formatted else "#ff3b3b"
        lbl_plate_pill = QLabel(f"TABLICA: {plate_pill_text}")
        lbl_plate_pill.setStyleSheet(
            f"color: {plate_pill_color}; background-color: #181c23; border: 1px solid #2f3540; "
            "border-radius: 6px; padding: 4px 12px; font-size: 13.5px; font-weight: 800;"
        )
        top_bar.addWidget(lbl_plate_pill)

        frame_pill_text = "KLATKA GOTOWA" if self._frame_image is not None else "BRAK KLATKI"
        frame_pill_color = "#38bdf8" if self._frame_image is not None else "#8b949e"
        lbl_frame_pill = QLabel(frame_pill_text)
        lbl_frame_pill.setStyleSheet(
            f"color: {frame_pill_color}; background-color: #181c23; border: 1px solid #2f3540; "
            "border-radius: 6px; padding: 4px 12px; font-size: 12.5px; font-weight: 700;"
        )
        top_bar.addWidget(lbl_frame_pill)
        top_bar.addStretch()

        btn_close = QPushButton("✕")
        btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_close.setFixedSize(34, 34)
        btn_close.setStyleSheet(
            "QPushButton { background-color: #1c2028; color: #8b949e; border: 1px solid #2f3540; "
            "border-radius: 7px; font-size: 15px; font-weight: 700; }"
            "QPushButton:hover { background-color: #282e38; color: #ffffff; }"
        )
        btn_close.clicked.connect(self.reject)
        top_bar.addWidget(btn_close)
        root.addLayout(top_bar)

        cards_row = QHBoxLayout()
        cards_row.setContentsMargins(0, 4, 0, 4)
        cards_row.setSpacing(22)

        self.card_police = CategoryChoiceCard(
            badge_text="BAZA SŁUŻB",
            title_text="Nieoznakowany",
            description_text="Natychmiast zapisz aktualną klatkę oraz zeskanowany numer rejestracyjny jako nieoznakowany radiowóz.",
            accent_hex="#38bdf8",
            badge_bg_rgba="rgba(56, 189, 248, 0.13)",
            hover_border_hex="#38bdf8",
        )
        self.card_police.clicked.connect(lambda: self._save_immediately("POLICJA"))

        self.card_stolen = CategoryChoiceCard(
            badge_text="REJESTR POSZUKIWAŃ",
            title_text="Skradziony",
            description_text="Natychmiast zgłoś aktualną klatkę oraz zeskanowany numer rejestracyjny jako pojazd skradziony.",
            accent_hex="#f87171",
            badge_bg_rgba="rgba(248, 113, 113, 0.13)",
            hover_border_hex="#f87171",
        )
        self.card_stolen.clicked.connect(lambda: self._save_immediately("SKRADZIONY"))

        cards_row.addWidget(self.card_police)
        cards_row.addWidget(self.card_stolen)
        root.addLayout(cards_row, stretch=1)

        self.lbl_status = QLabel("")
        self.lbl_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_status.setStyleSheet("color: #8b949e; font-size: 13.5px; font-weight: 700;")
        root.addWidget(self.lbl_status)

    @staticmethod
    def _parse_plate_formats(raw: str) -> tuple[str, str]:
        # Zwraca (format_do_bazy_bez_spacji, format_wyswietlany_ze_spacja).
        clean = (raw or "").strip().upper()
        if clean in ("", "XX XXX", "XX XXXX", "X"):
            return "", ""
        compact = "".join(ch for ch in clean if ch.isascii() and ch.isalnum())
        if len(compact) < 4:
            return "", ""
        if " " in clean:
            spaced = " ".join(clean.split())
        elif len(compact) == 8:
            spaced = f"{compact[:3]} {compact[3:]}"
        elif len(compact) == 7:
            prefix_len = 3 if compact[2].isalpha() else 2
            spaced = f"{compact[:prefix_len]} {compact[prefix_len:]}"
        else:
            spaced = compact
        return compact, spaced

    def _save_immediately(self, category: str):
        if self._insert_worker is not None and self._insert_worker.isRunning():
            return

        if not self._plate_compact:
            self.lbl_status.setStyleSheet("color: #ff3b3b; font-size: 13.5px; font-weight: 700;")
            self.lbl_status.setText("Brak zeskanowanej tablicy rejestracyjnej! Najpierw zeskanuj pojazd.")
            return

        self.card_police.setEnabled(False)
        self.card_stolen.setEnabled(False)
        self.lbl_status.setStyleSheet("color: #e5be3b; font-size: 13.5px; font-weight: 700;")
        self.lbl_status.setText(f"Wysyłanie klatki i tablicy {self._plate_formatted} do bazy...")

        self._insert_worker = PlateDbInsertWorker(
            category=category,
            plate_compact=self._plate_compact,
            plate_display=self._plate_formatted,
            frame_image=self._frame_image,
            lokalizacja=self._locality,
            viewport_aspect=self._viewport_aspect,
            parent=self
        )
        self._insert_worker.insert_finished.connect(self._on_insert_finished)
        self._insert_worker.start()

    def _on_insert_finished(self, success: bool, category: str, plate_display: str, message: str):
        self.card_police.setEnabled(True)
        self.card_stolen.setEnabled(True)

        if not success:
            self.lbl_status.setStyleSheet("color: #ff3b3b; font-size: 13.5px; font-weight: 700;")
            self.lbl_status.setText(message)
            return

        self.lbl_status.setStyleSheet("color: #1aff4d; font-size: 13.5px; font-weight: 700;")
        self.lbl_status.setText(message)
        self.vehicle_added.emit(category, plate_display)
        QTimer.singleShot(550, self.accept)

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

        self.db_connected: bool=db_connected
        self.input_source: str="Kamerka wbudowana"
        self.replay_duration: int=60
        self.scanner_vision=False
        self.scanner_vision_mode="rgb"
        self.mute_alerts: bool=False
        self.share_location: bool=True
        self.alert_volume: int=80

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

        self.camera_map: dict[str, int]={}
        self.combo_source=QComboBox()
        self.combo_source.setObjectName("DarkCombo")
        self.combo_source.setFixedSize(260, 38)
        self.refresh_camera_sources(initial=True)
        self.combo_source.activated.connect(self._on_source_activated)
        self._suppress_file_dialog=False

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


        # SEKSJA: PODLĄD JAK WIDZI OCR
        self.toggle_scanner_vision=ToggleSwitch(checked=self.scanner_vision)
        self.toggle_scanner_vision.toggled.connect(self._on_scanner_vision_toggled)
        self.add_setting_row(self.sec_scanner, "Widok „jak widzi skaner” (Debug OCR)", "Pokazuje przetworzony kadr, mapę kontrastu oraz ramki detekcji OCR z powodami odrzuceń", self.toggle_scanner_vision)

        self.combo_vision_mode=QComboBox()
        self.combo_vision_mode.setObjectName("DarkCombo")
        self.combo_vision_mode.setFixedSize(260, 38)
        for mode_key, mode_label in SCANNER_VISION_MODES:
            self.combo_vision_mode.addItem(mode_label, mode_key)
        idx_mode=self.combo_vision_mode.findData(self.scanner_vision_mode)
        if idx_mode>=0:
            self.combo_vision_mode.setCurrentIndex(idx_mode)
        self.combo_vision_mode.setEnabled(self.scanner_vision)
        self.combo_vision_mode.currentIndexChanged.connect(self._on_vision_mode_changed)

        self.add_setting_row(self.sec_scanner, "Tryb kontrastu i kolorów OCR", "Wybierz warstwę debugowania (możesz też kliknąć napis w rogu podglądu na żywo)", self.combo_vision_mode)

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

    def refresh_camera_sources(self, initial: bool = False):
        prev_suppress = self._suppress_file_dialog
        self._suppress_file_dialog = True

        detected = get_connected_cameras()
        self.camera_map = {name: idx for idx, name in detected}
        valid_sources = list(self.camera_map.keys()) + ["Plik (Zdjęcie)"]

        target = self.input_source if initial else self.combo_source.currentText()
        if target not in valid_sources:
            target = valid_sources[0]

        self.combo_source.clear()
        self.combo_source.addItems(valid_sources)
        self.combo_source.setCurrentText(target)
        self.input_source = target

        self._suppress_file_dialog = prev_suppress

    def _on_source_activated(self, index: int):
        value = self.combo_source.itemText(index)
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
            "scanner_vision": self.scanner_vision,
            "scanner_vision_mode": self.scanner_vision_mode,
            "mute_alerts": self.mute_alerts,
            "share_location": self.share_location,
            "alert_volume": self.alert_volume,
        }

    def wczytaj_settings(self):
        try:
            PATH.mkdir(parents=True, exist_ok=True)
            if SETTINGS_FILE_PATH.exists():
                with open(SETTINGS_FILE_PATH, "r", encoding="utf-8") as f:
                    data=json.load(f)
                self.input_source=str(data.get("input_source", self.input_source))
                self.replay_duration=int(data.get("replay_duration", self.replay_duration))
                self.scanner_vision=bool(data.get("scanner_vision", self.scanner_vision))
                saved_mode=str(data.get("scanner_vision_mode", self.scanner_vision_mode))
                if saved_mode in {m[0] for m in SCANNER_VISION_MODES}:
                    self.scanner_vision_mode=saved_mode
                self.mute_alerts=bool(data.get("mute_alerts", self.mute_alerts))
                self.share_location=bool(data.get("share_location", self.share_location))
                self.alert_volume=int(data.get("alert_volume", self.alert_volume))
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
        first_source=next(iter(self.camera_map.keys()), "Plik (Zdjęcie)")
        self.input_source=first_source
        self.replay_duration = 60
        self.mute_alerts = False
        self.share_location = True
        self.alert_volume = 80

        self.combo_source.setCurrentText(self.input_source)
        self.btn_replay_duration.setText(f"{self.replay_duration} sekund")
        self.scanner_vision=False
        self.scanner_vision_mode="rgb"
        self.toggle_scanner_vision.setChecked(self.scanner_vision)
        self.combo_vision_mode.setCurrentIndex(0)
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

    def _on_scanner_vision_toggled(self, checked: bool):
        self.scanner_vision=checked
        self.combo_vision_mode.setEnabled(checked)
        self._emit_live_change()

    def _on_vision_mode_changed(self, index: int):
        mode_key=self.combo_vision_mode.itemData(index)
        if mode_key:
            self.scanner_vision_mode=str(mode_key)
            self._emit_live_change()

    def set_scanner_vision_mode_external(self, mode_key: str):
        idx=self.combo_vision_mode.findData(mode_key)
        if idx>=0:
            self.scanner_vision_mode=mode_key
            self.combo_vision_mode.blockSignals(True)
            self.combo_vision_mode.setCurrentIndex(idx)
            self.combo_vision_mode.blockSignals(False)



class ScanCyMainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ScanCy")
        self.resize(1480, 810)
        self.setMinimumSize(1300, 700)

        # Zmienne globalne aplikacji
        self.db_connected=DB_CONNECTED
        self.replay_duration=60
        self.scanner_vision=False
        self.scanner_vision_mode="rgb"
        self.mute_alerts=False
        self.share_location=True
        self.alert_volume=80
        self.input_source=""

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

        self._plate_worker=PlateReaderWorker(parent=self)
        self._plate_worker.plate_read.connect(self._on_plate_read)
        self._plate_worker.scan_finished.connect(self._on_scan_finished)
        self._plate_worker.debug_analyzed.connect(self._on_debug_analyzed)
        self._plate_worker.start(QThread.Priority.LowPriority)
        self._camera_worker: CameraWorker | None = None
        self._is_live_scanning: bool = False
        self._is_photo_scanning: bool=False
        self._scan_generation: int=0
        self._live_scan_timer = QTimer(self)
        self._live_scan_timer.setInterval(LIVE_SCAN_INTERVAL_MS)
        self._live_scan_timer.timeout.connect(self._process_next_camera_frame)

        self._db_worker: PlateDbCheckWorker | None = None
        self._last_checked_plate: str = ""
        self._last_ui_signature: tuple | None = None

        self._last_checked_plate=""
        self._plate_vote_history: list[str]=[]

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

        # Rozgrzanie modelu OCR w tle przy starcie z blokadą przycisku START
        self._ocr_ready: bool=False
        self._set_scan_button_loading()
        self._ocr_warmup_worker=OcrWarmupWorker(parent=self)
        self._ocr_warmup_worker.ocr_ready.connect(self._on_ocr_warmup_finished)
        self._ocr_warmup_worker.start()

    def sync_settings_variables(self, settings: dict):
        # Synchronizuje zmienne skanera z ustawieniami i ogarniecie lokalizacji.
        prev_share=self.share_location
        prev_source=self.input_source
        self.input_source=settings.get("input_source", self.input_source)
        self.replay_duration=int(settings.get("replay_duration", self.replay_duration))
        self.mute_alerts=settings.get("mute_alerts", self.mute_alerts)
        self.share_location=settings.get("share_location", self.share_location)
        self.alert_volume=settings.get("alert_volume", self.alert_volume)
        self.scanner_vision=bool(settings.get("scanner_vision", self.scanner_vision))
        self.scanner_vision_mode=str(settings.get("scanner_vision_mode", self.scanner_vision_mode))

        if hasattr(self, "viewport"):
            self.viewport.set_ocr_vision_config(self.scanner_vision, self.scanner_vision_mode)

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

        if self.input_source!=prev_source:
            self._last_checked_plate=""
            if self._is_camera_mode():
                self.start_camera_preview()
            else:
                self.stop_scanning(release_camera=True)
                if self.viewport._is_live_video:
                    self.viewport.clear_with_message("")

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

        self.viewport=ScannerViewport(on_vision_mode_cycled=self._on_viewport_vision_mode_cycled)
        center_layout.addWidget(self.viewport, stretch=1)

        bottom_controls = QHBoxLayout()
        bottom_controls.setSpacing(6)

        self.btn_scan_toggle=QPushButton("▶  START SKANOWANIA")
        self.btn_scan_toggle.setObjectName("BtnGreen")
        self.btn_scan_toggle.clicked.connect(self.toggle_scanning)

        self.btn_mark=QPushButton("✓  OZNACZ POJAZD")
        self.btn_mark.setObjectName("BtnYellow")
        self.btn_mark.clicked.connect(self.open_mark_vehicle_dialog)

        self.btn_replay=QPushButton(f"💾  POWTÓRKA ({self.replay_duration})")
        self.btn_replay.setObjectName("BtnBlue")

        self.btn_share=QPushButton("↪  UDOSTĘPNIJ ALERT")
        self.btn_share.setObjectName("BtnRed")

        for b in (self.btn_scan_toggle, self.btn_mark, self.btn_replay, self.btn_share):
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
        if page_key=="ustawienia" and hasattr(self, "settings_page"):
            self.settings_page.refresh_camera_sources()
        elif page_key=="skaner":
            self.viewport.update()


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

    def _is_scanning_active(self) -> bool:
        return self._is_live_scanning or self._is_photo_scanning

    def _set_scan_button_active(self, active: bool):
        if not hasattr(self, "btn_scan_toggle"):
            return
        if active:
            self.btn_scan_toggle.setText("■  STOP SKANOWANIA")
            self.btn_scan_toggle.setObjectName("BtnGray")
        else:
            self.btn_scan_toggle.setText("▶  START SKANOWANIA")
            self.btn_scan_toggle.setObjectName("BtnGreen")
        self.btn_scan_toggle.style().unpolish(self.btn_scan_toggle)
        self.btn_scan_toggle.style().polish(self.btn_scan_toggle)
        self.btn_scan_toggle.update()

    def _set_scan_button_loading(self):
        if not hasattr(self, "btn_scan_toggle"):
            return
        self.btn_scan_toggle.setEnabled(False)
        self.btn_scan_toggle.setCursor(Qt.CursorShape.ForbiddenCursor)
        self.btn_scan_toggle.setText("⏳  ŁADOWANIE AI...")
        self.btn_scan_toggle.setObjectName("BtnGray")
        self.btn_scan_toggle.style().unpolish(self.btn_scan_toggle)
        self.btn_scan_toggle.style().polish(self.btn_scan_toggle)
        self.btn_scan_toggle.update()

    def _on_ocr_warmup_finished(self, success: bool, error_msg: str):
        if not hasattr(self, "btn_scan_toggle"):
            return
        if success:
            self._ocr_ready=True
            self.btn_scan_toggle.setEnabled(True)
            self.btn_scan_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
            self.btn_scan_toggle.setToolTip("")
            self._set_scan_button_active(False)
        else:
            self._ocr_ready=False
            self.btn_scan_toggle.setEnabled(False)
            self.btn_scan_toggle.setCursor(Qt.CursorShape.ForbiddenCursor)
            self.btn_scan_toggle.setText("⚠  BŁĄD SILNIKA AI")
            self.btn_scan_toggle.setToolTip(error_msg or "Błąd ładowania modelu OCR")

    def open_test_image(self, auto_scan: bool = False):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Wybierz zdjęcie pojazdu do analizy", "", "Obrazy (*.png *.jpg *.jpeg *.webp *.bmp)"
        )
        if not file_path:
            return None

        self.stop_camera()
        self._last_checked_plate = ""
        pm = self.viewport.load_image(file_path)
        if auto_scan and pm is not None and not pm.isNull():
            self.analyze_loaded_image(pm, is_live=False)
        return pm

    def _is_camera_mode(self) -> bool:
        return self.input_source != "Plik (Zdjęcie)"

    def start_camera_preview(self):
        cam_index = self.settings_page.camera_map.get(self.input_source, 0) if hasattr(self, "settings_page") else 0
        if self._camera_worker is not None and self._camera_worker.isRunning():
            if self._camera_worker.camera_index == cam_index:
                return
            self.stop_camera()

        self.viewport.clear_with_message(f"Uruchamianie: {self.input_source}...")
        self._camera_worker = CameraWorker(camera_index=cam_index, camera_name=self.input_source, parent=self)
        self._camera_worker.frame_ready.connect(self._on_camera_frame_ready)
        self._camera_worker.camera_error.connect(self._on_camera_error)
        self._camera_worker.start()

    def stop_camera(self):
        worker=self._camera_worker
        self._camera_worker=None
        if worker is not None:
            worker.stop()
            try:
                worker.frame_ready.disconnect(self._on_camera_frame_ready)
            except TypeError:
                pass
            try:
                worker.camera_error.disconnect(self._on_camera_error)
            except TypeError:
                pass
            worker.wait(1000)

    def _on_camera_error(self, message: str):
        self._is_live_scanning = False
        self._is_photo_scanning = False
        self._live_scan_timer.stop()
        self._set_scan_button_active(False)
        self.viewport.clear_with_message(message)

    def toggle_scanning(self):
        if not self._ocr_ready:
            return
        if self._is_scanning_active():
            self.stop_scanning(release_camera=False)
        else:
            self.start_scanning()

    def start_scanning(self):
        if not self._ocr_ready:
            return
        self.viewport.clear_debug_detections()
        self._plate_vote_history.clear()
        self._scan_generation+=1
        self._last_checked_plate=""

        if self._is_camera_mode():
            self.start_camera_preview()
            self._is_live_scanning = True
            self._is_photo_scanning = False
            self._set_scan_button_active(True)
            if not self._live_scan_timer.isActive():
                self._live_scan_timer.start()
            self._process_next_camera_frame()
            return

        pm=self.viewport.pixmap
        if pm is None or pm.isNull() or self.viewport._is_live_video:
            self.open_test_image(auto_scan=True)
        else:
            self.analyze_loaded_image(pm, is_live=False)

    def stop_scanning(self, release_camera: bool = False):
        self._scan_generation += 1
        self._is_live_scanning = False
        self._is_photo_scanning = False
        self._live_scan_timer.stop()
        self._last_checked_plate = ""
        self._set_scan_button_active(False)

        if release_camera:
            self.stop_camera()

    def _process_next_camera_frame(self):
        if not self._is_live_scanning:
            return
        if self._plate_worker.is_busy():
            return

        img = None
        if self._camera_worker is not None:
            img = self._camera_worker.take_sharpest_frame()
        if img is None or img.isNull():
            img = self.viewport.current_image

        if img is not None and not img.isNull() and self.viewport._is_live_video:
            self.analyze_loaded_image(None, is_live=True, image=img)

    def analyze_loaded_image(self, pixmap: QPixmap | None, is_live: bool = False, image: QImage | None = None):
        if self._plate_worker.is_busy():
            return

        qimg = image
        if (qimg is None or qimg.isNull()) and pixmap is not None and not pixmap.isNull():
            qimg = pixmap.toImage()
        if qimg is None or qimg.isNull():
            return

        if not is_live:
            self._is_photo_scanning = True
            self._set_scan_button_active(True)

        self._plate_worker.submit(qimg, is_live=is_live, generation=self._scan_generation)

    def _on_scan_finished(self, generation: int):
        if generation!=self._scan_generation:
            return
        self._is_photo_scanning=False
        if not self._is_live_scanning:
            self._set_scan_button_active(False)

    def _on_plate_read(self, plate: str, probability: int, generation: int):
        if generation!=self._scan_generation or not self._is_scanning_active():
            return

        compact="".join(ch for ch in (plate or "").upper() if ch.isalnum())
        if not compact or compact=="X":
            return

        if compact==self._last_checked_plate:
            return

        if len(self._last_checked_plate)==8 and len(compact)==7 and self._last_checked_plate.endswith(compact):
            return

        is_prefix_upgrade=(len(self._last_checked_plate)==7 and len(compact)==8 and compact[-5:]==self._last_checked_plate[-5:] and probability>=52)

        # Przy taktowaniu 600 ms pełne 7-8-znakowe tablice od 66% akceptujemy od razu z jednej klatki
        if self._is_live_scanning and not is_prefix_upgrade:
            self._plate_vote_history.append(compact)
            if len(self._plate_vote_history)>4:
                self._plate_vote_history.pop(0)
            need_confirm=(probability<66) or (len(compact)<7)
            if need_confirm and self._plate_vote_history.count(compact)<2:
                return

        self._last_checked_plate=compact
        self.update_analysis(probability=15, plate=plate, in_database=False, db_category="SPRAWDZANIE")
        self._check_plate_in_supabase(plate)

    def _on_db_checked(self, plate: str, db_category: str, marka: str, model: str, rok: str, kolor: str):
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
            self.update_analysis(probability=100, plate=plate, in_database=True, marka=marka, model=model, rok=rok, kolor=kolor, db_category="POLICJA")
        elif db_category == "SKRADZIONY":
            self.update_analysis(probability=1, plate=plate, in_database=True, marka=marka, model=model, rok=rok, kolor=kolor, db_category="SKRADZIONY")
        else:
            self.update_analysis(probability=15, plate=plate, in_database=False, marka=marka, model=model, rok=rok, kolor=kolor, db_category="BRAK")

    def _check_plate_in_supabase(self, plate_display: str):
        if self._db_worker is not None and self._db_worker.isRunning():
            self._db_worker.wait(150)

        print(f"[ScanCy] Sprawdzam w Supabase tablicę: {plate_display}")
        self._db_worker=PlateDbCheckWorker(plate_display=plate_display, parent=self)
        self._db_worker.db_checked.connect(self._on_db_checked)
        self._db_worker.start()


    def closeEvent(self, event):
        self._is_live_scanning = False
        self._live_scan_timer.stop()
        self.location_timer.stop()
        self.stop_camera()

        if self._plate_worker is not None:
            self._plate_worker.stop()

        for worker in (self._ocr_warmup_worker, self._plate_worker, self._db_worker, self._location_worker):
            if worker is not None and worker.isRunning():
                worker.wait(500)

        super().closeEvent(event)

    def _on_camera_frame_ready(self):
        if self._camera_worker is None:
            return
        img=self._camera_worker.take_latest_frame()
        if img is not None:
            self.viewport.set_frame(img)

    def _on_debug_analyzed(self, boxes: list, elapsed_ms: float):
        if hasattr(self, "viewport"):
            self.viewport.set_debug_detections(boxes, elapsed_ms)

    def _on_viewport_vision_mode_cycled(self, new_mode: str):
        self.scanner_vision_mode=new_mode
        if hasattr(self, "settings_page"):
            self.settings_page.set_scanner_vision_mode_external(new_mode)

    def open_mark_vehicle_dialog(self):
        current_plate = self.plate_widget.plate_text if hasattr(self, "plate_widget") else ""
        current_frame = None
        if hasattr(self, "viewport"):
            if self.viewport.current_image is not None and not self.viewport.current_image.isNull():
                current_frame = self.viewport.current_image
            elif self.viewport.pixmap is not None and not self.viewport.pixmap.isNull():
                current_frame = self.viewport.pixmap.toImage()
        locality = self.current_locality or ""

        vp_aspect = 921 / 692
        if hasattr(self, "viewport") and self.viewport.height() > 0:
            vp_aspect = self.viewport.width() / self.viewport.height()

        dlg = OznaczPojazdDialog(
            initial_plate=current_plate,
            frame_image=current_frame,
            initial_locality=locality,
            viewport_aspect=vp_aspect,
            parent=self
        )
        dlg.vehicle_added.connect(self._on_vehicle_marked_in_db)
        dlg.exec()

    def _on_vehicle_marked_in_db(self, category: str, plate_display: str):
        compact="".join(ch for ch in (plate_display or "").upper() if ch.isalnum())
        self._last_checked_plate=compact
        self.db_connected=True
        if hasattr(self, "settings_page"):
            self.settings_page.set_db_connected(True)

        if category=="POLICJA":
            self.update_analysis(probability=100, plate=plate_display, in_database=True, db_category="POLICJA")
        elif category=="SKRADZIONY":
            self.update_analysis(probability=1, plate=plate_display, in_database=True, db_category="SKRADZIONY")

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = ScanCyMainWindow()
    window.showMaximized()
    sys.exit(app.exec())
