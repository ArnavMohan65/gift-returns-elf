"""Settings. No secrets live here: credentials stay in Sprites connectors."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

DEMO = "demo"
DESK = "desk"
FOLDERS = {DEMO: "Returns Elf Demo", DESK: "Returns Elf"}


@dataclass(frozen=True)
class Config:
    mode: str
    data_dir: Path
    tz: ZoneInfo
    model: str = "gemini-helium"
    # Google only allows public apps, and keeps receipts out of its training, on a paid key.
    paid_key: bool = False
    try_it_daily_limit: int = 40
    try_it_visitor_limit: int = 5
    try_it_longest: int = 6000  # tokens: about five photos or ten PDF pages

    @property
    def db_path(self) -> Path:
        return self.data_dir / f"{self.mode}.sqlite"

    @property
    def box_folder(self) -> str:
        return FOLDERS[self.mode]

    @property
    def is_demo(self) -> bool:
        return self.mode == DEMO

    @property
    def can_try(self) -> bool:
        return self.paid_key or not self.is_demo

    def now(self) -> datetime:
        return datetime.now(self.tz)

    def today(self) -> date:
        return self.now().date()


def load(mode: str) -> Config:
    if mode not in FOLDERS:
        raise ValueError(f"mode must be one of {sorted(FOLDERS)}, not {mode!r}")
    default_data = Path(__file__).resolve().parent.parent / "data"
    return Config(
        mode=mode,
        data_dir=Path(os.environ.get("ELF_DATA", default_data)),
        tz=ZoneInfo(os.environ.get("ELF_TZ", "UTC")),
        paid_key=os.environ.get("ELF_PAID_KEY") == "yes",
        try_it_daily_limit=int(os.environ.get("ELF_TRY_LIMIT", "40")),
    )
