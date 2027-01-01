"""Follow-up live checks after the first portal probe."""

from __future__ import annotations

import time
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
    with httpx.Client(base_url=BASE, timeout=timeout, follow_redirects=False) as client:
        show(
            "login without Origin again",
            client.post(
                "/api/auth/login",
                json={"email": settings["ADMIN_EMAIL"], "password": settings["ADMIN_PASSWORD"]},
            ),
        )
        show(
            "login with https Origin",
            client.post(
                "/api/auth/login",
                json={"email": settings["ADMIN_EMAIL"], "password": settings["ADMIN_PASSWORD"]},
                headers=origin,
            ),
        )
        show(
            "login with http Origin",
            client.post(
                "/api/auth/login",
                json={"email": settings["ADMIN_EMAIL"], "password": settings["ADMIN_PASSWORD"]},
                headers={"Origin": "http://bytecity-stackoverflowreturns-production.up.railway.app"},
            ),
        )

    with httpx.Client(base_url=BASE, timeout=timeout, follow_redirects=False) as officer:
        # Reuse the officer created in the previous probe if still valid; otherwise skip.
        pass

    with httpx.Client(base_url=BASE, timeout=timeout, follow_redirects=False) as admin:
        admin.post(
            "/api/auth/login",
            json={"email": settings["ADMIN_EMAIL"], "password": settings["ADMIN_PASSWORD"]},
            headers=origin,
        )
        time.sleep(6)
        show("runs", admin.get("/api/runs"))
        show("failures", admin.get("/api/admin/failures"))
        show("overview", admin.get("/api/admin/overview"))
        show("documents", admin.get("/api/documents"))
        banks = admin.get("/api/admin/banks")
        show("banks", banks)


if __name__ == "__main__":
    main()
