"""A bank's own notices. The AI reads them for every answer, so a change applies at once."""

from datetime import date
from typing import Annotated, Self

from fastapi import APIRouter, Request
from pydantic import BaseModel, StringConstraints, model_validator
from sqlalchemy import func, select

from app.api.errors import ApiError
from app.db.models import Notice, PortalUser
from app.portal.auth import require_officer
from app.portal.guard import page
from app.portal.visibility import parse_id

router = APIRouter()
Line = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Body = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]


class NoticeDraft(BaseModel):
    title: Line
    body: Body
    starts_on: date | None = None
    ends_on: date | None = None

    @model_validator(mode="after")
    def check_dates(self) -> Self:
        if self.starts_on and self.ends_on and self.ends_on < self.starts_on:
            raise ValueError("A notice can't end before it starts")
        return self


async def _officer(request: Request) -> PortalUser:
    user = await require_officer(request)
    if user.role != "OFFICER":
        raise ApiError(403, "FORBIDDEN", "Notices belong to a bank officer.")
    return user


@router.get("/api/notices")
async def list_notices(request: Request, limit: int = 20, offset: int = 0) -> dict:
    user = await _officer(request)
    async with request.app.state.database.sessions() as session:
        rows = await session.execute(
            select(Notice, PortalUser.name)
            .outerjoin(PortalUser, PortalUser.id == Notice.updated_by)
            .where(Notice.bank == user.bank)
            .order_by(Notice.updated_real.desc())
        )
        items = [_notice(row, name) for row, name in rows]
    return page(items, limit, offset)


@router.post("/api/notices", status_code=201)
async def add_notice(draft: NoticeDraft, request: Request) -> dict:
    user = await _officer(request)
    async with request.app.state.database.sessions.begin() as session:
        row = Notice(bank=user.bank, updated_by=user.id, **draft.model_dump())
        session.add(row)
        await session.flush()
        await session.refresh(row)
        return _notice(row, user.name)


@router.put("/api/notices/{notice_id}")
async def edit_notice(notice_id: str, draft: NoticeDraft, request: Request) -> dict:
    user = await _officer(request)
    async with request.app.state.database.sessions.begin() as session:
        row = await _own_notice(session, user, notice_id)
        for name, value in draft.model_dump().items():
            setattr(row, name, value)
        row.updated_by = user.id
        row.updated_real = func.clock_timestamp()
        await session.flush()
        await session.refresh(row)
        return _notice(row, user.name)


@router.delete("/api/notices/{notice_id}", status_code=204)
async def delete_notice(notice_id: str, request: Request) -> None:
    user = await _officer(request)
    async with request.app.state.database.sessions.begin() as session:
        await session.delete(await _own_notice(session, user, notice_id))


async def _own_notice(session, user: PortalUser, notice_id: str) -> Notice:
    row = await session.get(Notice, parse_id(notice_id), with_for_update=True)
    if row is None or row.bank != user.bank:
        raise ApiError(404, "NOT_FOUND", "There is no such notice.")
    return row


def _notice(row: Notice, officer: str | None) -> dict:
    return {
        "notice_id": str(row.id),
        "bank": row.bank,
        "title": row.title,
        "body": row.body,
        "starts_on": row.starts_on.isoformat() if row.starts_on else None,
        "ends_on": row.ends_on.isoformat() if row.ends_on else None,
        "updated_by": officer,
        "updated_at_real": row.updated_real.isoformat(),
    }
