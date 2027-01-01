"""Probe the live deployment. Reads secrets from .env and never prints them."""

from __future__ import annotations

import json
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


def show(label: str, response: httpx.Response, started: float) -> None:
    body = response.text.replace("\n", " ")[:220]
    print(f"{label}: {response.status_code} in {time.perf_counter() - started:.3f}s :: {body}")


def main() -> None:
    settings = env()
    key = settings.get("CITY_KEY", "")
    timeout = httpx.Timeout(12.0)
    with httpx.Client(base_url=BASE, timeout=timeout, follow_redirects=False) as client:
        started = time.perf_counter()
        show("GET /healthz", client.get("/healthz"), started)

        payload = {
            "kind": "CONNECTION_CHECK",
            "run_id": "R-0",
            "n": 0,
            "at": "2027-01-01T14:40:00+06:00",
        }
        started = time.perf_counter()
        show("POST /events no key", client.post("/events", json=payload), started)

        started = time.perf_counter()
        show(
            "POST /events wrong key",
            client.post("/events", json=payload, headers={"Authorization": "Bearer wrong-key"}),
            started,
        )

        started = time.perf_counter()
        show(
            "POST /events local CITY_KEY",
            client.post("/events", json=payload, headers={"Authorization": f"Bearer {key}"}),
            started,
        )

        started = time.perf_counter()
        show(
            "POST /events malformed JSON",
            client.post(
                "/events",
                content=b"{not-json",
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {key}",
                },
            ),
            started,
        )

        started = time.perf_counter()
        login = client.post(
            "/api/auth/login",
            json={
                "email": settings.get("ADMIN_EMAIL", ""),
                "password": settings.get("ADMIN_PASSWORD", ""),
            },
            headers={"Origin": BASE},
        )
        show("POST /api/auth/login admin", login, started)
        if login.status_code == 200:
            started = time.perf_counter()
            show("GET /api/auth/me", client.get("/api/auth/me"), started)
            for path in (
                "/api/admin/overview",
                "/api/admin/banks",
                "/api/admin/failures",
                "/api/admin/costs",
                "/api/runs",
                "/api/cases",
                "/api/documents",
            ):
                started = time.perf_counter()
                show(f"GET {path}", client.get(path), started)


if __name__ == "__main__":
    main()
