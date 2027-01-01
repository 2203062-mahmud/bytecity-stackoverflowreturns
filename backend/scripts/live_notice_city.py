"""Reproduce notice 500 and city callback on the live deployment."""

from __future__ import annotations

import time
import uuid
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
BASE = "https://bytecity-stackoverflowreturns-production.up.railway.app"


def env() -> dict[str, str]:
    values: dict[str, str] = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def show(label: str, response: httpx.Response) -> None:
    print(f"{label}: {response.status_code} :: {response.text.replace(chr(10), ' ')[:400]}")


def main() -> None:
    settings = env()
    origin = {"Origin": BASE}
    timeout = httpx.Timeout(20.0)
    email = f"neon.notice.{uuid.uuid4().hex[:8]}@example.com"
    password = "LiveTestOfficer-2027"

    with httpx.Client(base_url=BASE, timeout=timeout, follow_redirects=False) as admin:
        admin.post(
            "/api/auth/login",
            json={"email": settings["ADMIN_EMAIL"], "password": settings["ADMIN_PASSWORD"]},
            headers=origin,
        )
        signup = httpx.post(
            BASE + "/api/auth/signup",
            json={"name": "Notice Officer", "email": email, "password": password, "bank": "NEON"},
            headers=origin,
            timeout=20.0,
        )
        show("signup", signup)
        officer_id = signup.json()["officer_id"]
        show("approve", admin.post(f"/api/admin/officers/{officer_id}/approve", headers=origin))
        time.sleep(8)
        show("runs", admin.get("/api/runs"))
        show("failures", admin.get("/api/admin/failures"))
        show("overview", admin.get("/api/admin/overview"))

    with httpx.Client(base_url=BASE, timeout=timeout, follow_redirects=False) as officer:
        show(
            "officer login",
            officer.post(
                "/api/auth/login",
                json={"email": email, "password": password},
                headers=origin,
            ),
        )
        show(
            "notice with date strings",
            officer.post(
                "/api/notices",
                json={
                    "title": "Thursday hours",
                    "body": "On Thursday our branches close at 2 PM.",
                    "starts_on": None,
                    "ends_on": "2027-01-08",
                },
                headers=origin,
            ),
        )
        show(
            "notice without dates",
            officer.post(
                "/api/notices",
                json={"title": "Lobby", "body": "The lobby is open.", "starts_on": None, "ends_on": None},
                headers=origin,
            ),
        )
        show("list notices", officer.get("/api/notices"))


if __name__ == "__main__":
    main()
