import importlib.util
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
MAIN_SCANCY_PATH = ROOT_DIR / "ScanCy.py"

if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


def pytest_configure(config):
    # Jeśli "ScanCy" zostało zaimportowane z innego miejsca niż główny ScanCy.py, przeładuj je z ROOT_DIR
    existing = sys.modules.get("ScanCy")
    existing_file = Path(getattr(existing, "__file__", "")).resolve() if existing and getattr(existing, "__file__", None) else None

    if MAIN_SCANCY_PATH.is_file() and existing_file != MAIN_SCANCY_PATH.resolve():
        spec = importlib.util.spec_from_file_location("ScanCy", str(MAIN_SCANCY_PATH))
        if spec and spec.loader:
            module = importlib.util.module_from_spec(spec)
            sys.modules["ScanCy"] = module
            spec.loader.exec_module(module)
