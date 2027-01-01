"""Sign-in for the admin panel and the bank portal."""

import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.errors import ApiError
from app.db.models import PortalBank, PortalSession, PortalUser
from app.portal.guard import check_login_rate, cookie_secure, count_wrong_login

router = APIRouter()
hasher = PasswordHasher()
BANKS = {"BCB", "DOEL", "NEON", "OHB", "SKY"}
COOKIE = "session"


class SignUp(BaseModel):
    name: str
    email: str
    password: str
    bank: str


class Login(BaseModel):
    email: str
    password: str


def _secret(request: Request) -> bytes:
    value = request.app.state.settings.session_secret.get_secret_value()
    if not value:
        raise ApiError(500, "SERVER_ERROR", "SESSION_SECRET is not set.")
    return value.encode()


def _sign(request: Request, session_id: str) -> str:
    digest = hmac.new(_secret(request), session_id.encode(), hashlib.sha256).hexdigest()
    return f"{session_id}.{digest}"


def _read_cookie(request: Request) -> str | None:
    raw = request.cookies.get(COOKIE)
    if not raw or "." not in raw:
        return None
    session_id, digest = raw.rsplit(".", 1)
    expected = hmac.new(_secret(request), session_id.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(digest, expected):
        return None
    return session_id


async def current_user(request: Request) -> PortalUser:
    session_id = _read_cookie(request)
    if session_id is None:
        raise ApiError(401, "NOT_SIGNED_IN", "Sign in first.")
    async with request.app.state.database.sessions() as session:
        row = await session.get(PortalSession, session_id)
        if row is None:
            raise ApiError(401, "NOT_SIGNED_IN", "Sign in first.")
        user = await session.get(PortalUser, row.user_id)
    if user is None:
        raise ApiError(401, "NOT_SIGNED_IN", "Sign in first.")
    return user


async def require_admin(request: Request) -> PortalUser:
    user = await current_user(request)
    if user.role != "ADMIN":
        raise ApiError(403, "FORBIDDEN", "This page is for the admin.")
    return user


async def require_officer(request: Request) -> PortalUser:
    user = await current_user(request)
    if user.role == "ADMIN":
        return user
    if user.status != "APPROVED":
        raise ApiError(403, "NOT_APPROVED", "This account is not approved.")
    async with request.app.state.database.sessions() as session:
        bank = await session.get(PortalBank, user.bank)
    if bank and bank.suspended:
        raise ApiError(403, "BANK_SUSPENDED", "This bank's portal is closed.")
    return user


def me_body(user: PortalUser, suspended: bool) -> dict:
    return {
        "user_id": str(user.id),
        "name": user.name,
        "role": user.role,
        "bank": user.bank,
        "status": user.status,
        "bank_suspended": suspended,
    }


async def _suspended(request: Request, user: PortalUser) -> bool:
    if not user.bank:
        return False
    async with request.app.state.database.sessions() as session:
        bank = await session.get(PortalBank, user.bank)
    return bool(bank and bank.suspended)


@router.post("/api/auth/signup", status_code=201)
async def signup(form: SignUp, request: Request) -> dict:
    body = form.model_dump()
    for field in body:
        if not body[field].strip():
            raise ApiError(400, "MISSING_FIELD", f"The field '{field}' is missing.", field)
    if body["bank"] not in BANKS:
        raise ApiError(400, "INVALID_VALUE", "The field 'bank' must be a known bank id.", "bank")
    if len(body["password"]) < 10:
        raise ApiError(
            400, "INVALID_VALUE", "The password must be at least 10 characters.", "password"
        )
    async with request.app.state.database.sessions.begin() as session:
        existing = await session.scalar(select(PortalUser).where(PortalUser.email == body["email"]))
        if existing:
            raise ApiError(409, "CONFLICT", "This email is already used.", "email")
        user = PortalUser(
            name=body["name"],
            email=body["email"],
            password_hash=hasher.hash(body["password"]),
            role="OFFICER",
            bank=body["bank"],
            status="PENDING",
        )
        session.add(user)
        try:
            await session.flush()
        except IntegrityError:  # Someone signed up with it at the same moment.
            raise ApiError(409, "CONFLICT", "This email is already used.", "email") from None
        officer_id = str(user.id)
    return {"officer_id": officer_id, "status": "PENDING"}


@router.post("/api/auth/login")
async def login(form: Login, request: Request, response: Response) -> dict:
    check_login_rate(request)
    async with request.app.state.database.sessions.begin() as session:
        user = await session.scalar(select(PortalUser).where(PortalUser.email == form.email))
        if user is None:
            count_wrong_login(request)
            raise ApiError(401, "WRONG_LOGIN", "The email or password is wrong.")
        try:
            hasher.verify(user.password_hash, form.password)
        except VerifyMismatchError:
            count_wrong_login(request)
            raise ApiError(401, "WRONG_LOGIN", "The email or password is wrong.") from None
        session_id = secrets.token_hex(24)
        session.add(PortalSession(id=session_id, user_id=user.id))
    response.set_cookie(
        COOKIE,
        _sign(request, session_id),
        httponly=True,
        samesite="lax",
        secure=cookie_secure(request),
    )
    return me_body(user, await _suspended(request, user))


@router.get("/api/auth/me")
async def me(request: Request) -> dict:
    user = await current_user(request)
    return me_body(user, await _suspended(request, user))


@router.post("/api/auth/logout", status_code=204)
async def logout(request: Request, response: Response) -> Response:
    await current_user(request)
    session_id = _read_cookie(request)
    if session_id:
        async with request.app.state.database.sessions.begin() as session:
            row = await session.get(PortalSession, session_id)
            if row:
                await session.delete(row)
    response.delete_cookie(COOKIE)
    response.status_code = 204
    return response


async def ensure_admin(sessions, email: str, password: str) -> None:
    if not email or not password:
        return
    async with sessions.begin() as session:
        existing = await session.scalar(select(PortalUser).where(PortalUser.email == email))
        if existing:
            return
        session.add(
            PortalUser(
                id=uuid.uuid4(),
                name="Admin",
                email=email,
                password_hash=hasher.hash(password),
                role="ADMIN",
                bank=None,
                status="APPROVED",
                created_real=datetime.now(UTC),
            )
        )
        for bank in BANKS:
            if await session.get(PortalBank, bank) is None:
                session.add(PortalBank(bank=bank, suspended=False))
