"""Run the event API harness against the live deployment."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def env() -> dict[str, str]:
    values: dict[str, str] = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def main() -> int:
    settings = env()
    command = [
        sys.executable,
        str(ROOT / "tests" / "final_attack" / "run_final_tests.py"),
        "--event-url",
        "https://bytecity-stackoverflowreturns-production.up.railway.app/events",
        "--city-key",
        settings["CITY_KEY"],
        "--suite",
        "api",
        "--timeout",
        "8",
        "--report-dir",
        str(ROOT / "backend" / "scripts" / "live_reports"),
    ]
    return subprocess.call(command)


if __name__ == "__main__":
    raise SystemExit(main())
