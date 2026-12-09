import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from app.services.feeds import start_hourly_tracker

start_hourly_tracker()

from antilogix.core import AntilogixApp

app = AntilogixApp(config_file=str(ROOT / "antilogix.yaml"))

if __name__ == "__main__":
    app.boot()
