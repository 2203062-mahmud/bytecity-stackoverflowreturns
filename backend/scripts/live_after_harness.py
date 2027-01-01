"""Summarise live runs and failures after the harness."""

from __future__ import annotations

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


def main() -> None:
    settings = env()
    origin = {"Origin": BASE}
    with httpx.Client(base_url=BASE, timeout=20.0, follow_redirects=False) as admin:
        admin.post(
            "/api/auth/login",
            json={"email": settings["ADMIN_EMAIL"], "password": settings["ADMIN_PASSWORD"]},
            headers=origin,
        )
        runs = admin.get("/api/runs?limit=100").json()
        print("run_count", runs.get("total"))
        for item in runs.get("items", []):
            print(
                item.get("city_run_id"),
                item.get("status"),
                "banks",
                item.get("connected_banks"),
                "cases",
                item.get("case_count"),
            )
        failures = admin.get("/api/admin/failures?limit=100").json()
        print("latest_failures", failures.get("total"))
        for item in failures.get("items", [])[:12]:
            print("-", item.get("type"), item.get("summary"))
        print("health", admin.get("/healthz").text)
        print("documents", admin.get("/api/documents").status_code, admin.get("/api/documents").text[:180])
        print("cases", admin.get("/api/cases").status_code, admin.get("/api/cases").text[:180])
        print("costs", admin.get("/api/admin/costs").status_code, admin.get("/api/admin/costs").text[:180])


if __name__ == "__main__":
    main()
