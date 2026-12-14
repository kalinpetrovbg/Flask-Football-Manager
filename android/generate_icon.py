"""Run from the repository root before building the Android app."""
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
# Load the shared renderer without importing Flask application dependencies.
import importlib.util
spec = importlib.util.spec_from_file_location("app_icons", ROOT / "application/misc/app_icons.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
target = ROOT / "android/app/src/main/res/drawable-nodpi/app_icon.png"
target.parent.mkdir(parents=True, exist_ok=True)
target.write_bytes(module.icon_png(512, True))
