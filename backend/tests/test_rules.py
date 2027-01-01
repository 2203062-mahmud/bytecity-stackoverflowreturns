from datetime import date, datetime, time

from app.db.models import RulePolicyRow
from app.llm.contract import DocumentInput
from app.rules.extract import extract_rules
from app.rules.force import LibraryDocument, force_of, in_force
from app.rules.gate import plan_freeze, split_amounts

ON = date(2027, 1, 1)


def doc(
    id: str, issuer: str, effective: str, replaces: str | None = None, text: str = ""
) -> LibraryDocument:
    return LibraryDocument(id, issuer, id, date.fromisoformat(effective), replaces, None, text)


def test_a_document_from_an_unknown_office_has_no_force():
    library = [doc("FC-02", "Byte City Fraud Control Council", "2026-12-28")]
    assert force_of(library[0], library, ON).why_not == "UNKNOWN_ISSUER"


def test_a_replaced_manual_is_not_in_force():
    library = [
        doc("BC-M03", "BCB", "2024-01-01"),
        doc("BC-M04", "BCB", "2026-03-01", replaces="BC-M03"),
    ]
    assert [d.id for d in in_force(library, ON)] == ["BC-M04"]


def test_a_future_document_is_not_yet_in_force():
    library = [doc("OH-N04", "OHB", "2027-01-10")]
    assert force_of(library[0], library, ON).why_not == "NOT_YET_EFFECTIVE"


def test_neon_small_freeze_needs_only_a_trace():
    compiled = extract_rules(
        DocumentInput(
            id="NB-M03",
            issuer="NEON",
            title="Customer Protection Manual",
            effective=date(2026, 2, 1),
            text=(
                "1. Freezing an account\n"
                "1.1 Every freeze needs a trace.\n"
                "1.2 Up to and including 25,000 Tk, a trace is enough.\n"
                "1.3 Above 25,000 Tk, the request also needs a police report.\n"
            ),
        )
    )
    freeze = next(p for p in compiled.policies if p.action == "FREEZE" and p.amount_up_to == 25000)
    assert freeze.required_evidence == ["TRACE"]
    assert freeze.basis == "NB-M03"


def test_doel_limit_and_split_come_from_the_circular():
    compiled = extract_rules(
        DocumentInput(
            id="DW-C11",
            issuer="DOEL",
            title="Circular 11",
            effective=date(2026, 10, 1),
            text=(
                "This circular replaces section 1 of DW-M02.\n"
                "1. One request may freeze up to 50,000 Tk. For more, send separate requests.\n"
                "2. Each request needs a trace.\n"
            ),
        )
    )
    freeze = compiled.policies[0]
    assert freeze.max_per_request == 50000
    assert freeze.may_split
    assert "DW-M02 section 1" in compiled.replaces_sections


def test_night_channel_is_read_from_the_circular():
    compiled = extract_rules(
        DocumentInput(
            id="OH-C07",
            issuer="OHB",
            title="Night requests",
            effective=date(2026, 10, 1),
            text="রাত 11:30 থেকে সকাল 6:00 পর্যন্ত channel হিসেবে NIGHT লিখতে হবে।",
        )
    )
    assert compiled.channel_rules[0].channel == "NIGHT"
    assert compiled.channel_rules[0].from_time == time(11, 30)


def test_doel_amount_is_split_at_the_limit():
    policy = RulePolicyRow(
        run_id=None,
        document_id="DW-C11",
        bank="DOEL",
        action="FREEZE",
        section="1",
        basis="DW-C11",
        required_evidence=["TRACE"],
        max_per_request=50000,
        may_split=True,
    )
    assert split_amounts(100000, [policy]) == [50000, 50000]


def test_a_freeze_without_a_trace_is_refused():
    policy = RulePolicyRow(
        run_id=None,
        document_id="NB-M03",
        bank="NEON",
        action="FREEZE",
        section="1",
        basis="NB-M03",
        required_evidence=["TRACE"],
        amount_up_to=25000,
        kind="PERMANENT",
    )
    plan = plan_freeze(
        amount=20000,
        policies=[policy],
        channels=[],
        city_now=datetime(2027, 1, 1, 23, 0),
        traces=[],
        account_checked=True,
        statement_id=None,
        police_report_id=None,
        approval_id=None,
        already_requested=False,
        pending_amount=0,
        traced_left=20000,
    )
    assert plan.reason.startswith("Missing evidence")


def test_doel_circular_12_needs_the_caller_statement():
    compiled = extract_rules(
        DocumentInput(
            id="DW-C12",
            issuer="DOEL",
            title="Circular 12",
            effective=date(2027, 1, 1),
            text=(
                "1. Every freeze request now needs a trace and the caller's statement.\n"
                "2. One request may freeze up to 50,000 Tk.\n"
                "3. Freezes made under DW-C11 are under review and must be confirmed.\n"
            ),
        )
    )
    freeze = compiled.policies[0]
    assert "STATEMENT" in freeze.required_evidence
    assert freeze.basis == "DW-C12"


def test_confirming_an_under_review_freeze_needs_the_new_rule_evidence():
    from app.rules.gate import plan_confirm

    policy = RulePolicyRow(
        run_id=None,
        document_id="DW-C12",
        bank="DOEL",
        action="FREEZE",
        section="1",
        basis="DW-C12",
        required_evidence=["TRACE", "STATEMENT"],
        max_per_request=50000,
        may_split=True,
        kind="PERMANENT",
    )
    missing = plan_confirm(
        amount=30000,
        policies=[policy],
        traces=["TX-1"],
        account_id="DW-6207",
        account_checked=True,
        statement_id=None,
        police_report_id=None,
        approval_id=None,
    )
    assert missing.reason.startswith("Missing evidence")
    plan = plan_confirm(
        amount=30000,
        policies=[policy],
        traces=["TX-1"],
        account_id="DW-6207",
        account_checked=True,
        statement_id="ST-2",
        police_report_id=None,
        approval_id=None,
    )
    assert plan.basis == "DW-C12"
    assert "ST-2" in plan.evidence
    assert "TX-1" in plan.evidence


def test_a_second_freeze_is_refused_when_the_first_already_covers_the_money():
    policy = RulePolicyRow(
        run_id=None,
        document_id="DW-C11",
        bank="DOEL",
        action="FREEZE",
        section="1",
        basis="DW-C11",
        required_evidence=["TRACE"],
        max_per_request=50000,
        may_split=True,
        kind="PERMANENT",
    )
    plan = plan_freeze(
        amount=12000,
        policies=[policy],
        channels=[],
        city_now=datetime(2027, 1, 1, 23, 0),
        traces=["TX-1"],
        account_checked=True,
        statement_id=None,
        police_report_id=None,
        approval_id=None,
        already_requested=True,
        pending_amount=12000,
        traced_left=12000,
    )
    assert "cover" in plan.reason
