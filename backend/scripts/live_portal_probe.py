"""Portal and admin checks against the live deployment. Secrets stay in .env."""

from __future__ import annotations

import json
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
    print(f"{label}: {response.status_code} :: {response.text.replace(chr(10), ' ')[:260]}")


def main() -> None:
    settings = env()
    origin = {"Origin": BASE}
    timeout = httpx.Timeout(15.0)

    with httpx.Client(base_url=BASE, timeout=timeout, follow_redirects=False) as anon:
        show("unauth GET /api/admin/banks", anon.get("/api/admin/banks"))
        show("unauth GET /api/cases", anon.get("/api/cases"))
        show(
            "login wrong password",
            anon.post(
                "/api/auth/login",
                json={"email": settings["ADMIN_EMAIL"], "password": "definitely-wrong-password"},
                headers=origin,
            ),
        )
        show(
            "login without Origin",
            anon.post(
                "/api/auth/login",
                json={"email": settings["ADMIN_EMAIL"], "password": settings["ADMIN_PASSWORD"]},
            ),
        )
        show(
            "login wrong Origin",
            anon.post(
                "/api/auth/login",
                json={"email": settings["ADMIN_EMAIL"], "password": settings["ADMIN_PASSWORD"]},
                headers={"Origin": "https://evil.example"},
            ),
        )

    officer_email = f"neon.live.{uuid.uuid4().hex[:8]}@example.com"
    officer_password = "LiveTestOfficer-2027"
    with httpx.Client(base_url=BASE, timeout=timeout, follow_redirects=False) as officer:
        show(
            "signup NEON officer",
            officer.post(
                "/api/auth/signup",
                json={
                    "name": "Live Neon Officer",
                    "email": officer_email,
                    "password": officer_password,
                    "bank": "NEON",
                },
                headers=origin,
            ),
        )
        show(
            "pending officer login",
            officer.post(
                "/api/auth/login",
                json={"email": officer_email, "password": officer_password},
                headers=origin,
            ),
        )
        show("pending GET /api/cases", officer.get("/api/cases"))
        show("pending GET /api/notices", officer.get("/api/notices"))
        pending_me = officer.get("/api/auth/me")
        show("pending GET /api/auth/me", pending_me)

    with httpx.Client(base_url=BASE, timeout=timeout, follow_redirects=False) as admin:
        login = admin.post(
            "/api/auth/login",
            json={"email": settings["ADMIN_EMAIL"], "password": settings["ADMIN_PASSWORD"]},
            headers=origin,
        )
        show("admin login", login)
        banks = admin.get("/api/admin/banks")
        show("admin banks", banks)
        officer_id = None
        if banks.status_code == 200:
            for bank in banks.json().get("items", []):
                for row in bank.get("officers", []):
                    if row.get("email") == officer_email:
                        officer_id = row["officer_id"]
        print("pending officer id found:", bool(officer_id))
        if officer_id:
            show(
                "approve officer without Origin",
                admin.post(f"/api/admin/officers/{officer_id}/approve"),
            )
            show(
                "approve officer",
                admin.post(f"/api/admin/officers/{officer_id}/approve", headers=origin),
            )

        show(
            "admin POST notice should fail",
            admin.post(
                "/api/notices",
                json={"title": "Hours", "body": "Closed", "starts_on": None, "ends_on": None},
                headers=origin,
            ),
        )
        cookie = login.headers.get("set-cookie", "")
        flags = []
        lower = cookie.lower()
        for flag in ("httponly", "secure", "samesite=lax"):
            flags.append(f"{flag}={'yes' if flag in lower else 'NO'}")
        print("session cookie flags:", ", ".join(flags), "| raw starts:", cookie.split(";")[0][:20] + "...")

    with httpx.Client(base_url=BASE, timeout=timeout, follow_redirects=False) as officer:
        show(
            "approved officer login",
            officer.post(
                "/api/auth/login",
                json={"email": officer_email, "password": officer_password},
                headers=origin,
            ),
        )
        show("officer GET /api/auth/me", officer.get("/api/auth/me"))
        show("officer GET /api/cases", officer.get("/api/cases"))
        show("officer GET /api/admin/banks", officer.get("/api/admin/banks"))
        show("officer GET /api/documents", officer.get("/api/documents"))
        created = officer.post(
            "/api/notices",
            json={
                "title": "Thursday hours",
                "body": "On Thursday our branches close at 2 PM.",
                "starts_on": None,
                "ends_on": "2027-01-08",
            },
            headers=origin,
        )
        show("officer POST notice", created)
        notice_id = created.json().get("notice_id") if created.status_code in (200, 201) else None
        show("officer GET notices", officer.get("/api/notices"))
        if notice_id:
            show(
                "officer PUT notice",
                officer.put(
                    f"/api/notices/{notice_id}",
                    json={
                        "title": "Thursday hours",
                        "body": "On Thursday our branches close at 3 PM.",
                        "starts_on": None,
                        "ends_on": "2027-01-08",
                    },
                    headers=origin,
                ),
            )
            show(
                "officer DELETE notice",
                officer.delete(f"/api/notices/{notice_id}", headers=origin),
            )

        # CSRF: state change with no Origin
        show(
            "officer POST notice without Origin",
            officer.post(
                "/api/notices",
                json={"title": "No origin", "body": "Should fail", "starts_on": None, "ends_on": None},
            ),
        )

    # City callback probe: can production reach its CITY_URL?
    key = settings["CITY_KEY"]
    run_id = f"R-LIVEPROBE-{uuid.uuid4().hex[:6]}"
    event = {
        "run_id": run_id,
        "n": 1,
        "at": "2027-01-01T14:45:00+06:00",
        "kind": "BANK_JOINED",
        "bank": "BCB",
        "name": "Byte City Bank",
        "token": "live-probe-token",
    }
    with httpx.Client(base_url=BASE, timeout=timeout, follow_redirects=False) as city:
        started = time.perf_counter()
        response = city.post(
            "/events",
            json=event,
            headers={"Authorization": f"Bearer {key}"},
        )
        print(f"BANK_JOINED probe {run_id}: {response.status_code} in {time.perf_counter()-started:.3f}s")
    time.sleep(4)
    with httpx.Client(base_url=BASE, timeout=timeout, follow_redirects=False) as admin:
        admin.post(
            "/api/auth/login",
            json={"email": settings["ADMIN_EMAIL"], "password": settings["ADMIN_PASSWORD"]},
            headers=origin,
        )
        show("runs after BANK_JOINED probe", admin.get("/api/runs"))
        show("failures after BANK_JOINED probe", admin.get("/api/admin/failures"))
        show("banks after BANK_JOINED probe", admin.get("/api/admin/banks"))


if __name__ == "__main__":
    main()
