"""Find Sprites connectors. The elf only ever learns a URL, never a key."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass


class NotConnected(Exception):
    """The connector isn't set up for this Sprite, or this isn't a Sprite."""


@dataclass(frozen=True)
class Connector:
    provider: str
    base_url: str


def find(*services: str) -> Connector:
    """Return the first of these services this Sprite is allowed to use."""
    reasons = []
    for service in services:
        answer = _ask(service)
        connector = answer.get("connector") or {}
        url = connector.get("gateway_base_url")
        if (
            answer.get("match") == "connected"
            and connector.get("provider") in (None, service)
            and url
        ):
            return Connector(service, url.rstrip("/"))
        reasons.append(f"{service}: {answer.get('match', 'none')}")
    raise NotConnected("No connector ready (" + ", ".join(reasons) + ")")


def _ask(service: str) -> dict:
    try:
        done = subprocess.run(
            ["sprite-env", "connectors", "find", service],
            capture_output=True,
            text=True,
            timeout=20,
            check=True,
        )
        return json.loads(done.stdout)
    except FileNotFoundError:
        raise NotConnected("sprite-env is missing, so this isn't a Sprite") from None
    except (subprocess.SubprocessError, json.JSONDecodeError) as error:
        raise NotConnected(f"Couldn't ask about {service}: {type(error).__name__}") from error
