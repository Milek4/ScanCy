import json
import time
import pytest
from PyQt6.QtGui import QColor, QImage, QPainter
import importlib.util
import sys
from pathlib import Path

_MAIN_SCANCY = Path(__file__).resolve().parent.parent / "ScanCy.py"
if _MAIN_SCANCY.is_file():
    _spec = importlib.util.spec_from_file_location("ScanCy", str(_MAIN_SCANCY))
    if _spec and _spec.loader:
        _mod = importlib.util.module_from_spec(_spec)
        sys.modules["ScanCy"] = _mod
        _spec.loader.exec_module(_mod)

import ScanCy


class _DummyHttpResponse:
    def __init__(self, payload: dict):
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def _make_sample_qimage(width: int = 800, height: int = 450, fmt=QImage.Format.Format_RGB32) -> QImage:
    img = QImage(width, height, fmt)
    img.fill(QColor("#d0d4da"))
    painter = QPainter(img)
    painter.fillRect(60, 120, 260, 80, QColor("#111317"))
    painter.end()
    return img

def test_komponentowy_build_ocr_preview_wszystkie_tryby(qapp):
    build_fn = getattr(ScanCy, "build_ocr_preview_qimage", None)
    if build_fn is None:
        pytest.skip("Brak build_ocr_preview_qimage w zaimportowanym module ScanCy")

    modes = getattr(
        ScanCy,
        "SCANNER_VISION_MODES",
        (("rgb", "RGB"), ("contrast", "Kontrast"), ("threshold", "Progowanie")),
    )
    src = _make_sample_qimage(800, 450)

    for mode, _label in modes:
        preview = build_fn(src, max_width=480, is_live=False, mode=mode)
        assert preview is not None
        assert not preview.isNull()
        assert preview.width() == 480
        assert preview.height() > 0


def test_komponentowy_location_worker_reverse_geocode(monkeypatch):
    def fake_urlopen(req, timeout=3.0):
        assert "nominatim.openstreetmap.org/reverse" in req.full_url
        return _DummyHttpResponse({"address": {"city": "Pleszew"}})

    monkeypatch.setattr(ScanCy.urllib.request, "urlopen", fake_urlopen)

    locality = ScanCy.LocationWorker._reverse_geocode_locality(51.896, 17.785)
    assert locality == "Pleszew"

def test_wydajnosciowy_podglad_ocr_kontrast(qapp):
    build_fn = getattr(ScanCy, "build_ocr_preview_qimage", None)
    if build_fn is None:
        pytest.skip("Brak build_ocr_preview_qimage w zaimportowanym module ScanCy")

    img = _make_sample_qimage(1280, 720, fmt=QImage.Format.Format_RGB888)

    for _ in range(3):
        out = build_fn(img, max_width=1280, is_live=True, mode="contrast")
        assert out is not None

    iterations = 25
    start = time.perf_counter()
    for _ in range(iterations):
        out = build_fn(img, max_width=1280, is_live=True, mode="contrast")
        assert out is not None
    avg_ms = ((time.perf_counter() - start) * 1000.0) / iterations

    assert avg_ms < 250.0, f"Średni czas podglądu kontrastu zbyt wysoki: {avg_ms:.2f} ms"


def test_wydajnosciowy_calculate_km_wielokrotne_wywolania():
    iterations = 5000
    start = time.perf_counter()
    for i in range(iterations):
        d = ScanCy.Calculate_km(51.896, 17.785, 51.900 + (i % 20) * 0.001, 17.790)
        assert d >= 0.0
    elapsed_ms = (time.perf_counter() - start) * 1000.0

    assert elapsed_ms < 500.0, f"{iterations} wywołań Calculate_km trwało {elapsed_ms:.2f} ms"
