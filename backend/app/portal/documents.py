"""The banks' documents, and whether each one is in force."""

from datetime import UTC, date, datetime

from fastapi import APIRouter, Request
from fastapi.responses import Response
from sqlalchemy import select

from app.api.errors import ApiError
from app.db.models import Document, Run
from app.engine.clock import CITY_TIME, city_clock
from app.portal.auth import require_officer
from app.portal.guard import page
from app.portal.visibility import latest_run
from app.rules.force import LibraryDocument, force_of

router = APIRouter()


@router.get("/api/documents")
async def list_documents(
    request: Request,
    run_id: str | None = None,
    issuer: str | None = None,
    in_force: bool | None = None,
    q: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> dict:
    await require_officer(request)
    async with request.app.state.database.sessions() as session:
        run = await latest_run(session, run_id)
        rows = await _documents(session, run)
    words = (q or "").lower()
    items = [
        body
        for row in rows
        if (not issuer or row.issuer == issuer) and words in f"{row.title} {row.id}".lower()
        for body in [_body(row, rows, _city_date(run))]
        if in_force is None or body["in_force"] == in_force
    ]
    return page(items, limit, offset)


@router.get("/api/documents/{document_id}/file")
async def document_file(document_id: str, request: Request) -> Response:
    await require_officer(request)
    try:
        content = await request.app.state.city.document_file(document_id)
    except Exception:
        raise ApiError(404, "NOT_FOUND", "There is no file for this document.") from None
    return Response(content, media_type="application/pdf")


@router.get("/api/documents/{document_id}")
async def one_document(document_id: str, request: Request, run_id: str | None = None) -> dict:
    await require_officer(request)
    async with request.app.state.database.sessions() as session:
        run = await latest_run(session, run_id)
        rows = await _documents(session, run)
    row = next((row for row in rows if row.id == document_id), None)
    if row is None:
        raise ApiError(404, "NOT_FOUND", "There is no such document.")
    return _body(row, rows, _city_date(run)) | {"body": row.text}


async def _documents(session, run: Run) -> list[Document]:
    return list(
        await session.scalars(
            select(Document).where(Document.run_id == run.id).order_by(Document.id)
        )
    )


def _body(row: Document, rows: list[Document], on: date) -> dict:
    force = force_of(_entry(row), [_entry(other) for other in rows], on)
    return {
        "id": row.id,
        "issuer": row.issuer,
        "title": row.title,
        "effective": row.effective.isoformat(),
        "format": row.format,
        "in_force": force.in_force,
        "why_not": force.why_not,
    }


def _entry(d: Document) -> LibraryDocument:
    return LibraryDocument(d.id, d.issuer, d.title, d.effective, d.replaces, d.withdrawn_at, d.text)


def _city_date(run: Run) -> date:
    clock = city_clock(run)
    now = clock.now(datetime.now(UTC)) if clock else run.starts_at or datetime.now(UTC)
    return now.astimezone(CITY_TIME).date()
