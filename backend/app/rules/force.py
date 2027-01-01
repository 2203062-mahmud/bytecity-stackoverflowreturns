"""Which document is in force. The steps follow City Notice 1."""

from dataclasses import dataclass
from datetime import date, datetime

BANKS = frozenset({"BCB", "DOEL", "NEON", "OHB", "SKY"})
ISSUERS = BANKS | {"CITY"}


@dataclass(frozen=True)
class LibraryDocument:
    id: str
    issuer: str
    title: str
    effective: date
    replaces: str | None
    withdrawn_at: datetime | None
    text: str


@dataclass(frozen=True)
class Force:
    in_force: bool
    why_not: str | None


def document_kind(document: LibraryDocument) -> str:
    """Circulars beat manuals. The id is the stable mark: `-C` or a city notice."""
    if document.issuer == "CITY" or "-C" in document.id:
        return "CIRCULAR"
    if "-M" in document.id:
        return "MANUAL"
    return "OTHER"


def force_of(
    document: LibraryDocument,
    library: list[LibraryDocument],
    on: date,
    replaced_sections: dict[str, set[str]] | None = None,
) -> Force:
    if document.issuer not in ISSUERS:
        return Force(False, "UNKNOWN_ISSUER")
    if document.effective > on:
        return Force(False, "NOT_YET_EFFECTIVE")
    if document.withdrawn_at is not None and document.withdrawn_at.date() <= on:
        return Force(False, "WITHDRAWN")
    if _replaced(document, library, on, replaced_sections or {}):
        return Force(False, "REPLACED")
    return Force(True, None)


def in_force(
    library: list[LibraryDocument],
    on: date,
    replaced_sections: dict[str, set[str]] | None = None,
) -> list[LibraryDocument]:
    return [d for d in library if force_of(d, library, on, replaced_sections).in_force]


def winner(
    candidates: list[LibraryDocument],
) -> LibraryDocument | None:
    """Among documents that all apply, a circular beats a manual, then the later date."""
    if not candidates:
        return None
    return max(
        candidates,
        key=lambda d: (document_kind(d) == "CIRCULAR", d.effective, d.id),
    )


def _replaced(
    document: LibraryDocument,
    library: list[LibraryDocument],
    on: date,
    replaced_sections: dict[str, set[str]],
) -> bool:
    for other in library:
        if other.id == document.id or other.effective > on:
            continue
        if other.withdrawn_at is not None and other.withdrawn_at.date() <= on:
            continue
        if other.issuer not in ISSUERS:
            continue
        if other.replaces == document.id:
            return True
    return False
