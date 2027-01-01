"""Database tables.

Columns ending in `_at` hold city time. Columns ending in `_real` hold real-world time.
"""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, MetaData, Text, UniqueConstraint, func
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
        str: Text,
        dict[str, Any]: JSONB,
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
