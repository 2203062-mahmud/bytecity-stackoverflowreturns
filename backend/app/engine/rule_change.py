"""A bank replaced a rule during the run, so its freezes must meet the new one."""

from sqlalchemy import select

from app.city.rate_limit import Priority
from app.db.models import Case, Freeze
from app.engine.action_log import actions_of, approval_for, is_open, refusals_of
from app.engine.freezing import ask_for_missing
from app.engine.handlers import Services
from app.engine.lookups import city_run_of
from app.engine.sending import send_action
from app.engine.theft import continue_case
from app.rules.gate import FreezePlan, GateRefusal, plan_confirmation
from app.rules.load import load_run_documents, policies_for


async def handle_rule_change(services: Services, event) -> None:
    city_run = await city_run_of(services, event.run_id)
    await load_run_documents(services, event.run_id, city_run)
    async with services.sessions.begin() as session:
        freezes = await session.scalars(
            select(Freeze).where(
                Freeze.run_id == event.run_id,
                Freeze.city_freeze_id.in_(event.payload.get("freezes_under_review") or []),
            )
        )
        case_ids = set()
        for freeze in freezes:
            freeze.status = "UNDER_REVIEW"
            case = await session.get_one(Case, freeze.case_id)
            if case.state == "CLOSED":
                case.state = "MONITORING"
            case_ids.add(case.id)
    for case_id in case_ids:
        await continue_case(services, case_id, event.at)


async def confirm_reviewed_freezes(services: Services, case: Case, freezes: list[Freeze]) -> None:
    for freeze in freezes:
        if freeze.status != "UNDER_REVIEW":
            continue
        confirmations = await actions_of(
            services, case.id, "CONFIRM_FREEZE", freeze_id=freeze.city_freeze_id
        )
        if not any(is_open(action) for action in confirmations):
            await _confirm(services, case, freeze)


async def _confirm(services: Services, case: Case, freeze: Freeze) -> None:
    traces = [item for item in freeze.evidence if item.startswith("TX-")]
    plan = await _plan(services, case, freeze, traces)
    if isinstance(plan, GateRefusal):
        await ask_for_missing(services, case, freeze.account_id, traces, freeze.amount, plan)
        return
    request = {
        "type": "CONFIRM_FREEZE",
        "freeze_id": freeze.city_freeze_id,
        "basis": plan.basis,
        "evidence": list(dict.fromkeys([*freeze.evidence, *plan.evidence, freeze.account_id])),
    }
    refusals = await refusals_of(
        services, case.id, "CONFIRM_FREEZE", freeze_id=freeze.city_freeze_id
    )
    if all(refusal.request != request for refusal in refusals):
        await send_action(services, case, request, Priority.FREEZE)


async def _plan(
    services: Services, case: Case, freeze: Freeze, traces: list[str]
) -> FreezePlan | GateRefusal:
    return plan_confirmation(
        amount=freeze.amount,
        kind=freeze.kind,
        policies=await policies_for(services, case.run_id, freeze.bank),
        traces=traces,
        statement_id=case.statement_id,
        police_report_id=case.police_report_id,
        approval_id=await approval_for(services, case.id, freeze.account_id, freeze.amount),
    )
