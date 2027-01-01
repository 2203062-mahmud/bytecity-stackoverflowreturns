"""Opens a case for a message, or adds the message to the case that it belongs to."""

from sqlalchemy import select

from app.city.errors import CityError
from app.db.models import Case, CaseMessage
from app.engine.claims import transfer_ids
from app.engine.handlers import Services
from app.engine.triage import reply_language
from app.llm.contract import MessageUnderstanding


async def open_case(
    services: Services,
    event,
    understanding: MessageUnderstanding,
    transfer: dict | None,
    kind: str = "THEFT",
) -> Case:
    payload = event.payload
    async with services.sessions() as session:
        link = await session.get(CaseMessage, (event.run_id, payload["id"]))
        if link:
            return await session.get_one(Case, link.case_id)
    case = await _same_theft(services, event, understanding, transfer) if kind == "THEFT" else None
    if case is None:
        case = await _start_case(services, event, understanding, transfer, kind)
    else:
        await _add_message(services, event, case)
    async with services.sessions.begin() as session:
        session.add(
            CaseMessage(
                run_id=event.run_id,
                message_id=payload["id"],
                case_id=case.id,
                at=event.at,
                bank=payload["bank"],
                text=payload["text"],
                transfer_ref=payload.get("transfer_ref"),
                language=understanding.language,
                understanding=understanding.model_dump(mode="json"),
            )
        )
    return case


async def _same_theft(
    services: Services, event, understanding: MessageUnderstanding, transfer: dict | None
) -> Case | None:
    """An open case about this transfer, or the caller's own when they write again."""
    async with services.sessions() as session:
        cases = list(
            await session.scalars(
                select(Case)
                .where(Case.run_id == event.run_id, Case.state != "CLOSED", Case.kind == "THEFT")
                .order_by(Case.opened_at.desc())
            )
        )
    if transfer:
        ref = transfer["ref"]
        return next((c for c in cases if ref in [c.transfer_ref, *c.more_transfers]), None)
    named = {*transfer_ids(event.payload["text"]), *understanding.claimed_transfers}
    amounts = set(understanding.claimed_amounts)
    for case in cases:
        known = {ref for ref in [case.transfer_ref, *case.more_transfers] if ref}
        same_amount = not amounts or not case.amount_stolen or case.amount_stolen in amounts
        if case.customer_id == event.payload["customer"]["id"] and same_amount and named <= known:
            return case
    return None


async def _start_case(
    services: Services,
    event,
    understanding: MessageUnderstanding,
    transfer: dict | None,
    kind: str,
) -> Case:
    payload = event.payload
    case = Case(
        run_id=event.run_id,
        city_case_id=await _open_in_city(services, payload),
        kind=kind,
        state="INVESTIGATING",
        caller_bank=payload["bank"],
        customer_id=payload["customer"]["id"],
        customer_name=payload["customer"]["name"],
        customer_accounts=payload["customer"]["accounts"],
        language=reply_language(payload["text"], understanding.language),
        summary=understanding.summary,
        transfer_ref=transfer["ref"] if transfer else None,
        opened_at=event.at,
    )
    async with services.sessions.begin() as session:
        session.add(case)
    return case


async def _open_in_city(services: Services, payload: dict) -> str:
    try:
        return await services.city.open_case(payload["run_id"], [payload["id"]])
    except CityError as error:
        # The city opened it before, but its answer never reached us.
        if error.code == "MESSAGE_IN_CASE" and error.body.get("case_id"):
            return error.body["case_id"]
        raise


async def _add_message(services: Services, event, case: Case) -> None:
    payload = event.payload
    try:
        await services.city.add_message(payload["run_id"], case.city_case_id, payload["id"])
    except CityError as error:
        if error.code != "MESSAGE_IN_CASE":
            raise
