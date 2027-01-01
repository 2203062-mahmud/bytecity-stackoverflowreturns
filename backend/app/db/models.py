"""Database tables.

Columns ending in `_at` hold city time. Columns ending in `_real` hold real-world time.
"""

import uuid
from datetime import date, datetime, time
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Index,
    MetaData,
    Text,
    Time,
    UniqueConstraint,
    false,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {
        datetime: DateTime(timezone=True),
        date: Date,
        time: Time,
        str: Text,
        dict[str, Any]: JSONB,
        list[Any]: JSONB,
    }


class RunStatus(StrEnum):
    JOINING = "JOINING"
    RUNNING = "RUNNING"
    ENDED = "ENDED"


class Run(Base):
    """One play of a problem. Byte City can reuse `R-1`, so the key is our own."""

    __tablename__ = "runs"
    __table_args__ = (Index("ix_runs_city_run_id_created_real", "city_run_id", "created_real"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    city_run_id: Mapped[str]
    status: Mapped[str] = mapped_column(default=RunStatus.JOINING)
    starts_at: Mapped[datetime | None]
    ends_at: Mapped[datetime | None]
    seconds_per_minute: Mapped[float | None]
    # The latest known pair of city time and real time. The city clock is calculated from it.
    clock_at: Mapped[datetime | None]
    clock_real: Mapped[datetime | None]
    created_real: Mapped[datetime] = mapped_column(server_default=func.clock_timestamp())


class RunBank(Base):
    __tablename__ = "run_banks"

    run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("runs.id", ondelete="CASCADE"), primary_key=True
    )
    bank: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    token: Mapped[str]
    connected: Mapped[bool] = mapped_column(default=False)


class Event(Base):
    """Every event received, stored before any work starts."""

    __tablename__ = "events"
    __table_args__ = (UniqueConstraint("run_id", "n"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"))
    n: Mapped[int]
    kind: Mapped[str]
    at: Mapped[datetime]
    payload: Mapped[dict[str, Any]]
    received_real: Mapped[datetime] = mapped_column(server_default=func.clock_timestamp())
    processed_real: Mapped[datetime | None]
    error: Mapped[str | None]
    recovery: Mapped[str | None]  # How the error was solved, if it was.


class Document(Base):
    """A bank document as it stands in one run, with the text we read from it."""

    __tablename__ = "documents"

    run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("runs.id", ondelete="CASCADE"), primary_key=True
    )
    id: Mapped[str] = mapped_column(primary_key=True)
    issuer: Mapped[str]
    title: Mapped[str]
    issued: Mapped[date]
    effective: Mapped[date]
    replaces: Mapped[str | None]
    withdrawn_at: Mapped[datetime | None]
    format: Mapped[str]
    text: Mapped[str]
    compiled: Mapped[dict[str, Any] | None]
    compiled_by_model: Mapped[bool] = mapped_column(default=False, server_default=false())


class RulePolicyRow(Base):
    """One compiled rule. The policy gate reads these, never a bank name in code."""

    __tablename__ = "rule_policies"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"))
    document_id: Mapped[str]
    bank: Mapped[str]
    action: Mapped[str]
    section: Mapped[str]
    basis: Mapped[str]
    required_evidence: Mapped[list[Any]]
    amount_above: Mapped[int | None]
    amount_up_to: Mapped[int | None]
    max_per_request: Mapped[int | None]
    may_split: Mapped[bool] = mapped_column(default=False)
    one_request_per_case: Mapped[bool] = mapped_column(default=False)
    kind: Mapped[str | None]
    duration_minutes: Mapped[int | None]
    renewable: Mapped[bool] = mapped_column(default=False)


class ChannelRuleRow(Base):
    __tablename__ = "channel_rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"))
    document_id: Mapped[str]
    bank: Mapped[str]
    channel: Mapped[str]
    from_time: Mapped[time]
    until_time: Mapped[time]
    section: Mapped[str]


class Case(Base):
    __tablename__ = "cases"
    __table_args__ = (UniqueConstraint("run_id", "city_case_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"))
    city_case_id: Mapped[str]
    kind: Mapped[str]
    state: Mapped[str]
    outcome: Mapped[str | None]
    caller_bank: Mapped[str]
    customer_id: Mapped[str]
    customer_name: Mapped[str]
    customer_accounts: Mapped[list[Any]]
    language: Mapped[str]
    summary: Mapped[str]
    transfer_ref: Mapped[str | None]
    # Other transfers of the same theft, when the money was taken in parts.
    more_transfers: Mapped[list[Any]] = mapped_column(default=list, server_default=text("'[]'"))
    amount_stolen: Mapped[int] = mapped_column(default=0)
    amount_frozen: Mapped[int] = mapped_column(default=0)
    statement_id: Mapped[str | None]
    police_report_id: Mapped[str | None]
    opened_at: Mapped[datetime]
    closed_at: Mapped[datetime | None]
    message_to_caller: Mapped[str | None]
    report_to_bank: Mapped[str | None]


class CaseMessage(Base):
    __tablename__ = "case_messages"

    run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("runs.id", ondelete="CASCADE"), primary_key=True
    )
    message_id: Mapped[str] = mapped_column(primary_key=True)
    case_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    at: Mapped[datetime]
    bank: Mapped[str]
    text: Mapped[str]
    transfer_ref: Mapped[str | None]
    language: Mapped[str | None]
    understanding: Mapped[dict[str, Any] | None]


class SeenTransfer(Base):
    __tablename__ = "transfers"

    run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("runs.id", ondelete="CASCADE"), primary_key=True
    )
    ref: Mapped[str] = mapped_column(primary_key=True)
    at: Mapped[datetime]
    amount: Mapped[int]
    from_account: Mapped[str]
    from_bank: Mapped[str]
    to_account: Mapped[str]
    to_bank: Mapped[str]
    memo: Mapped[str] = mapped_column(default="")
    seen_at: Mapped[datetime]


class SeenAccount(Base):
    __tablename__ = "accounts"

    run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("runs.id", ondelete="CASCADE"), primary_key=True
    )
    account_id: Mapped[str] = mapped_column(primary_key=True)
    bank: Mapped[str]
    view: Mapped[str]
    looked_up_at: Mapped[datetime]
    record: Mapped[dict[str, Any]]


class MoneyFlow(Base):
    """Stolen money that reached one account in one case."""

    __tablename__ = "money_flows"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"))
    case_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    account_id: Mapped[str]
    bank: Mapped[str]
    received: Mapped[int]
    left: Mapped[int]
    arrived_at: Mapped[datetime]
    traces: Mapped[list[Any]]
    # The stolen money that left: ref, at, amount, stolen_part, to_account and to_bank.
    sent_on: Mapped[list[Any]] = mapped_column(default=list, server_default=text("'[]'"))
    role: Mapped[str]


class Action(Base):
    """An action we intend to send, or have sent. The key stays the same on a retry."""

    __tablename__ = "actions"
    __table_args__ = (UniqueConstraint("run_id", "idempotency_key"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"))
    case_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    city_action_id: Mapped[str | None]
    type: Mapped[str]
    body: Mapped[dict[str, Any]]
    idempotency_key: Mapped[str]
    status: Mapped[str]
    result: Mapped[dict[str, Any] | None]
    created_at: Mapped[datetime]
    finished_at: Mapped[datetime | None]
    problem: Mapped[str | None]  # Why the first attempt failed, even if a later one worked.
    recovery: Mapped[str | None]  # How we found out, after an answer was lost.


class Freeze(Base):
    __tablename__ = "freezes"
    __table_args__ = (UniqueConstraint("run_id", "city_freeze_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"))
    case_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    city_freeze_id: Mapped[str]
    account_id: Mapped[str]
    bank: Mapped[str]
    amount: Mapped[int]
    basis: Mapped[str]
    kind: Mapped[str]
    status: Mapped[str]
    expires_at: Mapped[datetime | None]
    evidence: Mapped[list[Any]]


class Decision(Base):
    __tablename__ = "decisions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"))
    case_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    at: Mapped[datetime]
    type: Mapped[str]
    verdict: Mapped[str]
    reason: Mapped[str]
    account_id: Mapped[str | None]
    amount: Mapped[int | None]
    basis: Mapped[str | None]
    evidence: Mapped[list[Any]]
    signals: Mapped[list[Any]]
    unsure: Mapped[bool] = mapped_column(default=False)
    decided_by: Mapped[str]
    # Ids of the officer corrections that this decision took into account.
    corrections_used: Mapped[list[Any]] = mapped_column(default=list, server_default=text("'[]'"))
    # What the models weighed before they decided, and what they still didn't know.
    innocent_explanation: Mapped[str | None]
    unsure_about: Mapped[list[Any]] = mapped_column(default=list, server_default=text("'[]'"))


class PortalUser(Base):
    __tablename__ = "portal_users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str]
    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]
    role: Mapped[str]
    bank: Mapped[str | None]
    status: Mapped[str]
    created_real: Mapped[datetime] = mapped_column(server_default=func.clock_timestamp())


class PortalSession(Base):
    __tablename__ = "portal_sessions"

    id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("portal_users.id", ondelete="CASCADE"))
    created_real: Mapped[datetime] = mapped_column(server_default=func.clock_timestamp())


class PortalBank(Base):
    __tablename__ = "portal_banks"

    bank: Mapped[str] = mapped_column(primary_key=True)
    suspended: Mapped[bool] = mapped_column(default=False)


class Notice(Base):
    __tablename__ = "notices"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    bank: Mapped[str]
    title: Mapped[str]
    body: Mapped[str]
    starts_on: Mapped[date | None]
    ends_on: Mapped[date | None]
    updated_by: Mapped[uuid.UUID]
    updated_real: Mapped[datetime] = mapped_column(server_default=func.clock_timestamp())


class Correction(Base):
    __tablename__ = "corrections"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    decision_id: Mapped[uuid.UUID]
    account_id: Mapped[str | None]
    correct_verdict: Mapped[str]
    reason: Mapped[str]
    officer_id: Mapped[uuid.UUID]
    created_real: Mapped[datetime] = mapped_column(server_default=func.clock_timestamp())


class SeenFile(Base):
    """A caller file after we downloaded and read it."""

    __tablename__ = "files"

    run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("runs.id", ondelete="CASCADE"), primary_key=True
    )
    id: Mapped[str] = mapped_column(primary_key=True)
    case_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("cases.id", ondelete="SET NULL"))
    name: Mapped[str]
    text: Mapped[str]
    kind: Mapped[str]
    amounts: Mapped[list[Any]]
    transfers: Mapped[list[Any]]
    accounts: Mapped[list[Any]]
    matches_records: Mapped[bool] = mapped_column(default=False)


class LLMCallRow(Base):
    """One request to a language model, and what it cost. No case means it served the whole run."""

    __tablename__ = "llm_calls"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    case_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("cases.id", ondelete="SET NULL"), index=True
    )
    message_id: Mapped[str | None]
    purpose: Mapped[str]
    model: Mapped[str]
    input_tokens: Mapped[int]
    output_tokens: Mapped[int]
    cost_usd: Mapped[float]
    duration_ms: Mapped[int]
    failed: Mapped[bool] = mapped_column(default=False)
    created_real: Mapped[datetime] = mapped_column(server_default=func.clock_timestamp())


class Timeline(Base):
    __tablename__ = "timeline"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"))
    case_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    seq: Mapped[int]
    at: Mapped[datetime]
    type: Mapped[str]
    title: Mapped[str]
    status: Mapped[str]
    detail: Mapped[dict[str, Any] | None]
