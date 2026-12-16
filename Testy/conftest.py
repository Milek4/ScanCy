import importlib.util
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
MAIN_SCANCY_PATH = ROOT_DIR / "ScanCy.py"

if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

existing = sys.modules.get("ScanCy")
if existing is not None and MAIN_SCANCY_PATH.is_file():
    existing_file = getattr(existing, "__file__", None)
    if not existing_file or Path(existing_file).resolve() != MAIN_SCANCY_PATH.resolve():
        spec = importlib.util.spec_from_file_location("ScanCy", str(MAIN_SCANCY_PATH))
        if spec and spec.loader:
            mod = importlib.util.module_from_spec(spec)
            sys.modules["ScanCy"] = mod
            spec.loader.exec_module(mod)
