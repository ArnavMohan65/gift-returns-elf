"""The elf's own alarm clock: a Sprites automation that he sets from inside the Sprite."""

from __future__ import annotations

import json
import subprocess
from datetime import datetime

NAME = "elf-alarm"


def cron_for(when_utc: datetime) -> str:
    return f"{when_utc.minute} {when_utc.hour} {when_utc.day} {when_utc.month} *"


def set_alarm(when_utc: datetime | None, command: list[str]) -> bool:
    """Point the alarm at one moment, or pause it. Returns False when it can't be set."""
    exists = _run("get", NAME) is not None
    if when_utc is None:
        return not exists or _run("pause", NAME) is not None
    verb = "update" if exists else "create"
    options = ["--cron", cron_for(when_utc), "--exec", "--timeout", "600"]
    options += ["--after", "sleep_if_woken", "--", *command]
    if _run(verb, NAME, *options) is None:
        return False
    return not exists or _run("resume", NAME) is not None


def _run(*arguments: str) -> dict | None:
    try:
        done = subprocess.run(
            ["sprite-env", "automation", *arguments],
            capture_output=True,
            text=True,
            timeout=20,
            check=True,
        )
        return json.loads(done.stdout or "{}")
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return None
