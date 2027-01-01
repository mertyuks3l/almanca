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


def voice_dir() -> Path:
    """Piper and the German voice, installed separately."""
    custom = os.environ.get("ALMANCA_SES")
    if custom:
        return Path(custom)
    if os.environ.get("ALMANCA_VERI"):  # tests stay silent unless they ask for it
        return data_dir() / "ses"
    return Path.home() / ".local/lib/almanca/ses"


def recorded_dir() -> Path:
    """Clips prepared in advance: liste.json {text: file}, slower copies in yavas/.
    With the user's data, because they can't simply be made again."""
    return data_dir() / "sesler"


def sound_dir() -> Path:
    """Clips that were already spoken. Safe to delete."""
    if os.environ.get("ALMANCA_VERI"):
        return data_dir() / "ses-onbellek"
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "almanca/ses"


def prepare() -> None:
    """Create the data folder and copy the starter lists. Never overwrites."""
    data_dir().mkdir(parents=True, exist_ok=True)
    for target in lists():
        if not target.exists():
            shutil.copyfile(SEED / target.name, target)
