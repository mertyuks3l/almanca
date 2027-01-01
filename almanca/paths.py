"""Where things live. Set ALMANCA_VERI to use another data folder (tests do)."""

import os
import shutil
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
SEED = PACKAGE / "veri"


def data_dir() -> Path:
    custom = os.environ.get("ALMANCA_VERI")
    if custom:
        return Path(custom)
    base = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share"
    return Path(base) / "almanca"


def list_file(name: str, level: str) -> Path:
    """kelimeler.csv is A1; the other levels carry their name: kelimeler-a2.csv."""
    return data_dir() / (f"{name}.csv" if level == "A1" else f"{name}-{level.lower()}.csv")


def lists() -> list[Path]:
    """Every list that comes with the app, in the user's folder."""
    return [data_dir() / seed.name for seed in sorted(SEED.glob("*.csv"))]


def db_file() -> Path:
    return data_dir() / "ilerleme.db"


def prepare() -> None:
    """Create the data folder and copy the starter lists. Never overwrites."""
    data_dir().mkdir(parents=True, exist_ok=True)
    for target in lists():
        if not target.exists():
            shutil.copyfile(SEED / target.name, target)
