"""The agreement between the backend and the LLM code.

The backend calls `LLMService` and knows nothing about models, prompts or providers.
The LLM code returns these types and never touches the database or the Byte City API.

Change this file only after both sides agree.
"""

from datetime import date, datetime, time
from enum import StrEnum
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


# Shared values


class Language(StrEnum):
    BANGLA = "BANGLA"
    BANGLISH = "BANGLISH"
    ENGLISH = "ENGLISH"


class Confidence(StrEnum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class LLMCall(Contract):
    """One request to a model. The backend stores it to show the cost of each case."""

    purpose: str
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: float
    duration_ms: int


class LLMResult[T](Contract):
    """What every method returns. `calls` includes failed and repaired attempts."""

    output: T
    calls: list[LLMCall] = Field(default_factory=list)


class LLMUnavailableError(Exception):
    """No usable answer after the retries. The backend then uses its fallback."""

    def __init__(self, message: str, calls: list[LLMCall] | None = None) -> None:
        super().__init__(message)
        self.calls = calls or []


# 1. Understand a message


class Intent(StrEnum):
    THEFT_REPORT = "THEFT_REPORT"
    RELEASE_REQUEST = "RELEASE_REQUEST"
    ACCOUNT_REQUEST = "ACCOUNT_REQUEST"
    QUESTION = "QUESTION"
    SPAM = "SPAM"
    UNCLEAR = "UNCLEAR"


class StoryType(StrEnum):
    UNAUTHORISED = "UNAUTHORISED"
    TRICKED = "TRICKED"
    CODE_SHARED = "CODE_SHARED"
    GOODS_DISPUTE = "GOODS_DISPUTE"
    PRIVATE_DISPUTE = "PRIVATE_DISPUTE"
    NOT_ABOUT_THEFT = "NOT_ABOUT_THEFT"
    UNKNOWN = "UNKNOWN"


class AccountRelation(StrEnum):
    OWN = "OWN"
    SOMEONE_ELSE = "SOMEONE_ELSE"
    UNKNOWN = "UNKNOWN"


class MessageInput(Contract):
    text: str
    bank: str
    customer_accounts: list[str]
    transfer_ref: str | None = None
    sent_at: datetime


class MessageUnderstanding(Contract):
    """What the message claims. Nothing here is treated as a fact."""

    language: Language
    intent: Intent
    story: StoryType
    about: AccountRelation
    summary: str = Field(description="One or two English sentences for a bank officer")
    claimed_amounts: list[int] = Field(default_factory=list, description="Whole Taka")
    claimed_transfers: list[str] = Field(default_factory=list)
    claimed_accounts: list[str] = Field(default_factory=list)
    claimed_time: str | None = Field(default=None, description="In the caller's words")
    tries_to_instruct_system: bool = False
    unsure_about: list[str] = Field(default_factory=list)


# 2. Read a file


class FileKind(StrEnum):
    POLICE_REPORT = "POLICE_REPORT"
    RECEIPT = "RECEIPT"
    SMS = "SMS"
    BANK_DOCUMENT = "BANK_DOCUMENT"
    OTHER = "OTHER"
    UNREADABLE = "UNREADABLE"


class FileInput(Contract):
    name: str
    content: bytes = Field(repr=False)
    extracted_text: str | None = Field(
        default=None, description="Text found in the PDF. None for a scan, which needs vision"
    )


class FileReading(Contract):
    kind: FileKind
    text: str = Field(description="Everything readable in the file")
    amounts: list[int] = Field(default_factory=list, description="Whole Taka")
    transfers: list[str] = Field(default_factory=list)
    accounts: list[str] = Field(default_factory=list)
    event_time: str | None = None
    unsure_about: list[str] = Field(default_factory=list)


# 3. Weigh an unclear account


class Verdict(StrEnum):
    INVOLVED = "INVOLVED"
    UNCLEAR = "UNCLEAR"
    INNOCENT = "INNOCENT"


class SignalDirection(StrEnum):
    SUSPICIOUS = "SUSPICIOUS"
    INNOCENT = "INNOCENT"


class Signal(Contract):
    name: str
    direction: SignalDirection
    detail: str


class EvidenceItem(Contract):
    id: str
    description: str


class PastCorrection(Contract):
    id: str
    verdict: Verdict
    reason: str


class AccountReviewInput(Contract):
    """Facts calculated by code. Contains no phone numbers or one-time codes."""

    account_id: str
    account_type: str
    bank: str
    stolen_amount_received: int
    report_summary: str
    signals: list[Signal]
    evidence: list[EvidenceItem]
    unknown_facts: list[str] = Field(default_factory=list)
    corrections: list[PastCorrection] = Field(default_factory=list)


class AccountReview(Contract):
    verdict: Verdict
    confidence: Confidence
    reason: str
    evidence_ids: list[str] = Field(description="Only ids from the input")
    innocent_explanation: str
    missing: list[str] = Field(default_factory=list)
    correction_ids: list[str] = Field(default_factory=list, description="Corrections it used")


# 4. Write the closing texts


class ClosingInput(Contract):
    """`caller_facts` is already limited to what this caller may be told."""

    language: Language
    outcome: str
    caller_facts: list[str]
    bank_facts: list[str]
    next_steps: list[str] = Field(default_factory=list)


class ClosingTexts(Contract):
    message_to_caller: str = Field(description="In the caller's language, from caller_facts only")
    report_to_bank: str = Field(description="In English")


# 5. Answer a question


class SourceKind(StrEnum):
    BANK_DOCUMENT = "BANK_DOCUMENT"
    NOTICE = "NOTICE"


class Source(Contract):
    id: str
    kind: SourceKind
    title: str
    text: str


class QuestionInput(Contract):
    """`sources` holds only documents in force and notices of the customer's bank."""

    text: str
    language: Language
    bank: str
    asked_at: datetime
    sources: list[Source]


class Answer(Contract):
    found: bool
    message: str = Field(description="In the caller's language. Says so if nothing was found")
    source_ids: list[str] = Field(default_factory=list)


# 6. Turn a bank document into rules


class RuleAction(StrEnum):
    FREEZE = "FREEZE"
    CONFIRM = "CONFIRM"
    RELEASE = "RELEASE"


class RequiredEvidence(StrEnum):
    TRACE = "TRACE"
    ACCOUNT_CHECK = "ACCOUNT_CHECK"
    STATEMENT = "STATEMENT"
    POLICE_REPORT = "POLICE_REPORT"
    APPROVAL = "APPROVAL"


class FreezeKind(StrEnum):
    TEMPORARY = "TEMPORARY"
    PERMANENT = "PERMANENT"


class DocumentInput(Contract):
    id: str
    issuer: str
    title: str
    effective: date
    replaces: str | None = None
    text: str


class RulePolicy(Contract):
    """One rule. Use several when the evidence depends on the amount."""

    action: RuleAction
    section: str
    basis: str = Field(description="The document id to cite")
    required_evidence: list[RequiredEvidence]
    amount_above: int | None = Field(default=None, description="Applies above this, exclusive")
    amount_up_to: int | None = Field(default=None, description="Applies up to this, inclusive")
    max_per_request: int | None = None
    may_split: bool = False
    one_request_per_case: bool = False
    kind: FreezeKind | None = None
    duration_minutes: int | None = None
    renewable: bool = False


class ChannelRule(Contract):
    """A channel that freeze requests must use between two times of day."""

    channel: str
    from_time: time
    until_time: time
    section: str


class CompiledDocument(Contract):
    document_id: str
    policies: list[RulePolicy] = Field(default_factory=list)
    channel_rules: list[ChannelRule] = Field(default_factory=list)
    replaces_sections: list[str] = Field(
        default_factory=list, description="Such as 'DW-M02 section 1', when only the text says so"
    )
    unsure_about: list[str] = Field(default_factory=list)


# 7. Compare a caller's later answer with the bank's records


class TransferDirection(StrEnum):
    IN = "IN"
    OUT = "OUT"


class BankRecord(Contract):
    """One transfer on the account that the caller was asked about."""

    id: str
    at: datetime
    direction: TransferDirection
    amount: int = Field(description="Whole Taka")
    other: str = Field(description="The other account or its owner, or CASH")
    memo: str = ""


class CallerAnswerInput(Contract):
    """For answers about an account, such as RECENT_ACTIVITY and SOURCE_OF_MONEY."""

    info: str = Field(description="What the caller was asked for")
    text: str
    asked_at: datetime
    records: list[BankRecord]


class ClaimStatus(StrEnum):
    SUPPORTED = "SUPPORTED"
    CONTRADICTED = "CONTRADICTED"
    NOT_FOUND = "NOT_FOUND"


class CheckedClaim(Contract):
    claim: str = Field(description="One claim from the answer, in English")
    status: ClaimStatus
    record_ids: list[str] = Field(default_factory=list, description="Only ids from the input")


class CallerAnswerReading(Contract):
    """How well the answer fits the records. The backend decides whether that is enough."""

    summary: str = Field(description="One or two English sentences for a bank officer")
    claims: list[CheckedClaim] = Field(default_factory=list)
    unsure_about: list[str] = Field(default_factory=list)


class LLMService(Protocol):
    """Every method raises `LLMUnavailableError` when it has no usable answer."""

    async def understand_message(
        self, message: MessageInput
    ) -> LLMResult[MessageUnderstanding]: ...

    async def read_file(self, file: FileInput) -> LLMResult[FileReading]: ...

    async def review_account(self, account: AccountReviewInput) -> LLMResult[AccountReview]: ...

    async def write_closing(self, closing: ClosingInput) -> LLMResult[ClosingTexts]: ...

    async def answer_question(self, question: QuestionInput) -> LLMResult[Answer]: ...

    async def compile_document(self, document: DocumentInput) -> LLMResult[CompiledDocument]: ...

    async def read_caller_answer(
        self, answer: CallerAnswerInput
    ) -> LLMResult[CallerAnswerReading]: ...

    async def close(self) -> None:
        """Release the connections. Called once, when the backend stops."""
        ...
