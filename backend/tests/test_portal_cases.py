"""What each bank sees of a case, and the portal's forms."""

import uuid
from datetime import date, timedelta

import pytest

from app.db.models import (
    Action,
    Case,
    Decision,
    Document,
    Freeze,
    LLMCallRow,
    MoneyFlow,
    PortalUser,
    Run,
    SeenTransfer,
    Timeline,
)
from app.portal.auth import hasher
from tests.city import NOW
from tests.test_portal import api, settings  # noqa: F401

PASSWORD = "long-enough-password"
HASH = hasher.hash(PASSWORD)
SIGNAL = {"name": "NEW_SENDER", "direction": "SUSPICIOUS", "detail": "Paid by DW-1029"}


def minutes(number: int):
    return NOW + timedelta(minutes=number)


@pytest.fixture
async def case(database) -> Case:
    """50,000 Tk went from Doel to Neon. 30,000 is frozen there and 20,000 went on to Sky."""
    run = Run(
        id=uuid.uuid4(), city_run_id="R-1", status="RUNNING", starts_at=NOW, ends_at=minutes(60),
        seconds_per_minute=9, clock_at=minutes(10), clock_real=NOW,
    )  # fmt: skip
    case = Case(
        id=uuid.uuid4(), run_id=run.id, city_case_id="K-1", kind="THEFT", state="INVESTIGATING",
        caller_bank="DOEL", customer_id="C-1", customer_name="Rahima", language="ENGLISH",
        customer_accounts=["DW-1029"], summary="Secret story", transfer_ref="TX-1",
        amount_stolen=50000, amount_frozen=30000, opened_at=NOW,
    )  # fmt: skip
    own = {"run_id": run.id, "case_id": case.id}
    hop = {
        "ref": "TX-2", "at": minutes(3).isoformat(), "amount": 20000, "stolen_part": 20000,
        "to_account": "SK-7777", "to_bank": "SKY",
    }  # fmt: skip
    async with database.sessions.begin() as session:
        session.add(run)
        await session.flush()
        session.add(case)
        for bank, name in (("NEON", "neon"), ("DOEL", "doel"), ("SKY", "sky"), ("OHB", "ohb")):
            session.add(
                PortalUser(
                    name=name, email=f"{name}@x.example", password_hash=HASH, role="OFFICER",
                    bank=bank, status="APPROVED",
                )
            )  # fmt: skip
        await session.flush()
        session.add_all(
            [
                SeenTransfer(
                    run_id=run.id, ref="TX-1", at=minutes(1), amount=50000, from_account="DW-1029",
                    from_bank="DOEL", to_account="NB-4471", to_bank="NEON", memo="", seen_at=NOW,
                ),
                MoneyFlow(
                    **own, account_id="NB-4471", bank="NEON", received=50000, left=30000,
                    arrived_at=minutes(1), traces=["TX-1"], sent_on=[hop], role="RECEIVER",
                ),
                MoneyFlow(
                    **own, account_id="SK-7777", bank="SKY", received=20000, left=20000,
                    arrived_at=minutes(3), traces=["TX-2"], role="RECEIVER",
                ),
                Decision(
                    **own, at=minutes(4), type="FREEZE", verdict="INVOLVED", account_id="NB-4471",
                    reason="DW-1029 paid NB-4471", evidence=["TX-1", "NB-4471"], signals=[SIGNAL],
                    unsure=True, decided_by="CODE", basis="NB-C14", amount=30000,
                ),
                Freeze(
                    **own, city_freeze_id="FZ-1", account_id="NB-4471", bank="NEON", amount=30000,
                    basis="NB-C14", kind="TEMPORARY", status="ACTIVE", expires_at=minutes(30),
                    evidence=["TX-1"],
                ),
                Action(
                    **own, type="REQUEST_FREEZE", idempotency_key="k", status="DONE",
                    body={"account_id": "NB-4471", "amount": 30000, "evidence": ["TX-1"]},
                    result={"status": "REJECTED", "reason": "WRONG_CHANNEL"}, created_at=NOW,
                    finished_at=minutes(12),
                ),
                Timeline(**own, seq=1, at=minutes(2), type="LOOKUP", title="Found", status="DONE"),
                LLMCallRow(
                    **own, purpose="read", model="m", input_tokens=1, output_tokens=1,
                    cost_usd=0.5, duration_ms=1,
                ),
                Document(
                    run_id=run.id, id="NB-C14", issuer="NEON", title="Freezes", text="T",
                    issued=date(2026, 1, 1), effective=date(2026, 1, 1), format="TEXT",
                ),
                Document(
                    run_id=run.id, id="NB-C09", issuer="NEON", title="Old freezes", text="T",
                    issued=date(2025, 1, 1), effective=date(2025, 1, 1), format="TEXT",
                ),
                Document(
                    run_id=run.id, id="NB-C15", issuer="NEON", title="New", text="T",
                    issued=date(2026, 1, 1), effective=date(2026, 1, 1), format="TEXT",
                    replaces="NB-C09",
                ),
            ]
        )  # fmt: skip
    return case


async def sign_in(api, name: str):  # noqa: F811
    if name == "admin":
        form = {"email": "admin@goldenhour.example", "password": "admin-password"}
    else:
        form = {"email": f"{name}@x.example", "password": PASSWORD}
    answer = await api.post("/api/auth/login", json=form)
    assert answer.status_code == 200
    return api


async def read(api, path: str, name: str) -> dict:  # noqa: F811
    answer = await (await sign_in(api, name)).get(path)
    assert answer.status_code == 200, answer.text
    return answer.json()


async def test_no_page_shows_a_full_account_of_another_bank(api, case):  # noqa: F811
    hidden = {
        "doel": ["NB-4471", "SK-7777"],
        "neon": ["DW-1029", "SK-7777", "Rahima", "Secret story"],
        "sky": ["DW-1029", "NB-4471", "Rahima", "Secret story"],
    }
    for name, secrets in hidden.items():
        for page in ("", "/timeline", "/money-map", "/links", "/corrections"):
            text = str(await read(api, f"/api/cases/{case.id}{page}", name))
            assert [secret for secret in secrets if secret in text] == [], (name, page)
    assert "NB-••71" in str(await read(api, f"/api/cases/{case.id}", "doel"))


async def test_a_case_with_a_freeze_has_all_that_the_page_needs(api, case):  # noqa: F811
    body = await read(api, f"/api/cases/{case.id}", "neon")
    [freeze] = body["freezes"]
    assert freeze["bank"] == "NEON"
    assert freeze["needs"] == ["POLICE_REPORT"]
    assert freeze["expires_at"].startswith("2027-01-01T23:40")
    assert body["attention"] == ["URGENT", "UNSURE"]
    assert "llm_cost_usd" not in body
    assert (await read(api, f"/api/cases/{case.id}", "doel"))["llm_cost_usd"] == 0.5
    assert (await api.get(f"/api/cases/{case.id}")).json()["freezes"] == []


async def test_the_money_map_adds_up_and_shows_every_hop(api, case):  # noqa: F811
    money = await read(api, f"/api/cases/{case.id}/money-map", "admin")
    assert [(n["id"], n["label"], n["role"]) for n in money["nodes"]] == [
        ("n1", "DW-1029", "VICTIM"), ("n2", "NB-4471", "RECEIVER"), ("n3", "SK-7777", "RECEIVER"),
    ]  # fmt: skip
    assert [(e["from"], e["to"], e["stolen_part"]) for e in money["edges"]] == [
        ("n1", "n2", 50000), ("n2", "n3", 20000),
    ]  # fmt: skip
    totals = money["totals"]
    assert totals.pop("stolen") == sum(totals.values()) == 50000
    assert (totals["frozen"], totals["not_frozen"]) == (30000, 20000)


async def test_the_timeline_runs_on_the_citys_clock(api, case):  # noqa: F811
    steps = (await read(api, f"/api/cases/{case.id}/timeline", "admin"))["items"]
    assert [step["type"] for step in steps] == ["LOOKUP", "DECISION", "ACTION"]
    assert steps == sorted(steps, key=lambda step: step["at"])
    action = steps[-1]
    assert action["at"].startswith("2027-01-01T23:20")
    assert action["finished_at"].startswith("2027-01-01T23:22")
    assert action["result"] == "REJECTED, WRONG_CHANNEL"


async def test_the_overview_and_the_failures_are_counted(api, case):  # noqa: F811
    overview = await read(api, "/api/admin/overview", "admin")
    assert overview["cases"] == {"open": 1, "closed": 0, "unsure": 1}
    assert overview["llm_cost_usd"] == 0.5
    assert overview["money"] == {"stolen": 50000, "frozen": 30000, "cashed_out": 0}
    assert overview["failures"] == 1
    involved = {bank["bank"]: bank["cases"] for bank in overview["banks"]}
    assert involved == {"BCB": 0, "DOEL": 1, "NEON": 1, "OHB": 0, "SKY": 1}
    [failure] = (await api.get("/api/admin/failures")).json()["items"]
    assert (failure["type"], failure["bank"]) == ("ACTION_REJECTED", "NEON")


async def test_a_replaced_document_says_so_on_its_own_page_too(api, case):  # noqa: F811
    for path in ("/api/documents/NB-C09", "/api/documents?q=NB-C09"):
        body = await read(api, path, "neon")
        document = body["items"][0] if "items" in body else body
        assert (document["in_force"], document["why_not"]) == (False, "REPLACED")


async def test_notices_keep_their_dates(api, case):  # noqa: F811
    await sign_in(api, "neon")
    draft = {"title": "Closed", "body": "On Friday", "starts_on": "2027-01-01", "ends_on": None}
    made = await api.post("/api/notices", json=draft)
    assert (made.status_code, made.json()["starts_on"]) == (201, "2027-01-01")
    path = f"/api/notices/{made.json()['notice_id']}"
    changed = await api.put(path, json={**draft, "ends_on": "2027-01-08"})
    assert changed.json()["ends_on"] == "2027-01-08"
    listed = (await api.get("/api/notices")).json()
    assert (listed["total"], listed["items"][0]["updated_by"]) == (1, "neon")
    wrong = await api.put(path, json={**draft, "ends_on": "2026-01-08"})
    assert wrong.status_code == 400
    assert (await (await sign_in(api, "sky")).delete(path)).status_code == 404


async def test_mistakes_in_a_request_are_answered_kindly(api, case):  # noqa: F811
    await sign_in(api, "neon")
    for path in ("/api/cases/nonsense", "/api/cases?run_id=nonsense"):
        assert (await api.get(path)).status_code == 404
    assert (await api.post("/api/notices", json={"title": "Only"})).status_code == 400
    headers = {"Content-Type": "application/json"}
    bad = await api.post("/api/auth/login", content="nonsense", headers=headers)
    assert (bad.status_code, bad.json()["error"]) == (400, "INVALID_JSON")


async def test_a_correction_needs_a_real_verdict_about_an_own_account(api, case):  # noqa: F811
    path = f"/api/cases/{case.id}"
    [decision] = (await read(api, path, "doel"))["decisions"]
    form = {
        "decision_id": decision["decision_id"], "correct_verdict": "INNOCENT", "reason": "A shop",
    }  # fmt: skip
    wrong = await api.post(f"{path}/corrections", json={**form, "correct_verdict": "BANANA"})
    assert wrong.status_code == 400
    sky = await sign_in(api, "sky")
    assert (await sky.post(f"{path}/corrections", json=form)).status_code == 404
    neon = await sign_in(api, "neon")
    saved = await neon.post(f"{path}/corrections", json=form)
    assert (saved.status_code, saved.json()["account"]) == (201, "NB-4471")


async def test_only_wrong_logins_are_limited(api, case):  # noqa: F811
    for _ in range(12):
        await sign_in(api, "neon")
