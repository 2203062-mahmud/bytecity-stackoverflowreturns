import uuid

from app.db.models import Action, Case, Run
from app.engine.recover import apply_request_list


async def test_an_unknown_freeze_is_adopted_when_the_bank_already_has_it(database):
    run_id = uuid.uuid4()
    case_id = uuid.uuid4()
    async with database.sessions.begin() as session:
        session.add(Run(id=run_id, city_run_id="R-9", status="RUNNING"))
        await session.flush()
        session.add(
            Case(
                id=case_id,
                run_id=run_id,
                city_case_id="K-9",
                kind="THEFT",
                state="INVESTIGATING",
                caller_bank="DOEL",
                customer_id="C-1",
                customer_name="Caller",
                customer_accounts=["DW-1"],
                language="ENGLISH",
                summary="Theft",
                opened_at=__import__("datetime").datetime.now(__import__("datetime").UTC),
            )
        )
        await session.flush()
        session.add(
            Action(
                run_id=run_id,
                case_id=case_id,
                type="REQUEST_FREEZE",
                body={
                    "type": "REQUEST_FREEZE",
                    "account_id": "DW-2",
                    "amount": 12000,
                    "basis": "DW-C11",
                },
                idempotency_key="same-key",
                status="UNKNOWN",
                created_at=__import__("datetime").datetime.now(__import__("datetime").UTC),
            )
        )

    class City:
        async def start_action(self, *args, **kwargs):
            raise AssertionError("must not resend a freeze the bank already has")

    class Services:
        sessions = database.sessions
        city = City()

    await apply_request_list(
        Services(),
        case_id,
        [{"account_id": "DW-2", "amount": 12000, "basis": "DW-C11", "status": "PENDING"}],
    )
    async with database.sessions() as session:
        action = (await session.scalars(select_actions(case_id))).one()
    assert action.status == "SENT"
    assert action.idempotency_key == "same-key"


def select_actions(case_id):
    from sqlalchemy import select

    return select(Action).where(Action.case_id == case_id)
