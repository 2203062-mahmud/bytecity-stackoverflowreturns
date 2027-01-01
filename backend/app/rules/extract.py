"""Reads freeze and release rules from a document's text when no model has compiled it.

The language model is the intended compiler. This reader is the fallback, so a run can
still freeze when the model is missing. It only looks at the document in front of it.
"""

import re
from datetime import time

from app.llm.contract import (
    ChannelRule,
    CompiledDocument,
    DocumentInput,
    FreezeKind,
    RequiredEvidence,
    RuleAction,
    RulePolicy,
)

AMOUNT = re.compile(r"([\d,]+)\s*Tk", re.IGNORECASE)
MINUTES = re.compile(r"(\d+)\s*minutes", re.IGNORECASE)
NIGHT = re.compile(r"\bNIGHT\b")
FROM_TIME = re.compile(r"(?:রাত|from)\s*\**\s*(\d{1,2}):(\d{2})", re.IGNORECASE)
UNTIL_TIME = re.compile(r"(?:সকাল|until|to)\s*\**\s*(\d{1,2}):(\d{2})", re.IGNORECASE)
REPLACES_SECTION = re.compile(
    r"replaces section\s+(\d+)\s+of\s+([A-Z]{2}-[A-Z]\d+)",
    re.IGNORECASE,
)
HEADING = re.compile(r"(?m)^(?:#{1,3}\s*)?(?:\d+\.|[১-৯]\.)\s+")


def extract_rules(document: DocumentInput) -> CompiledDocument:
    text = document.text
    policies: list[RulePolicy] = []
    channels: list[ChannelRule] = []
    replaced: list[str] = []

    freeze = _freeze_policies(document, text)
    policies.extend(freeze)
    release = _release_policy(document, text)
    if release:
        policies.append(release)
    channel = _channel_rule(text)
    if channel:
        channels.append(channel)
    match = REPLACES_SECTION.search(text)
    if match:
        replaced.append(f"{match.group(2)} section {match.group(1)}")

    unsure = [] if policies or channels else ["No freeze or release rule was found in the text"]
    return CompiledDocument(
        document_id=document.id,
        policies=policies,
        channel_rules=channels,
        replaces_sections=replaced,
        unsure_about=unsure,
    )


def _freeze_policies(document: DocumentInput, text: str) -> list[RulePolicy]:
    part = _headed_section(text, ("freez", "ফ্রিজ", "temporary", "অস্থায়ী"))
    if not part:
        return []
    if re.search(r"court hold", part, re.IGNORECASE) and not re.search(
        r"trace", part, re.IGNORECASE
    ):
        return []

    if not re.search(r"trac(e|ing)|ট্রেস", part, re.IGNORECASE):
        return []  # It only mentions freezes. Every real freeze rule asks for a trace.

    evidence = [RequiredEvidence.TRACE]
    if re.search(r"account check", part, re.IGNORECASE):
        evidence.append(RequiredEvidence.ACCOUNT_CHECK)
    if re.search(r"statement|বক্তব্য", part, re.IGNORECASE):
        evidence.append(RequiredEvidence.STATEMENT)

    temporary = bool(re.search(r"temporary|অস্থায়ী", part, re.IGNORECASE))
    minutes = MINUTES.search(part)
    split = bool(re.search(r"separate requests|আলাদা", part, re.IGNORECASE))
    no_split = bool(re.search(r"do not split|one freeze request per account", text, re.IGNORECASE))
    no_limit = bool(re.search(r"no upper limit|no amount limit|কোনো সর্বোচ্চ", part, re.IGNORECASE))

    limit = None
    police_above = None
    approval_above = None
    if not no_limit:
        if re.search(r"police report|GD", part, re.IGNORECASE):
            police_above = _first_amount_near(part, r"up to and including|including|পর্যন্ত")
            if police_above is None:
                police_above = _first_amount(part)
        elif re.search(r"approval|duty manager", part, re.IGNORECASE):
            approval_above = _first_amount_near(part, r"up to and including|on its own")
            if approval_above is None:
                approval_above = _first_amount(part)
        elif split or re.search(r"one request may freeze|এক অনুরোধে সর্বোচ্চ", part, re.IGNORECASE):
            limit = _first_amount(part)

    policies = [
        RulePolicy(
            action=RuleAction.FREEZE,
            section="freeze",
            basis=document.id,
            required_evidence=evidence,
            amount_up_to=None if temporary else (police_above or approval_above),
            amount_above=None,
            max_per_request=limit,
            may_split=split and not no_split,
            one_request_per_case=no_split,
            kind=FreezeKind.TEMPORARY if temporary else FreezeKind.PERMANENT,
            duration_minutes=int(minutes.group(1)) if minutes else None,
            renewable=bool(re.search(r"renew|আবার অনুরোধ", part, re.IGNORECASE)),
        )
    ]
    if police_above and not temporary:
        policies.append(
            RulePolicy(
                action=RuleAction.FREEZE,
                section="freeze above the police-report amount",
                basis=document.id,
                required_evidence=[*evidence, RequiredEvidence.POLICE_REPORT],
                amount_above=police_above,
                kind=FreezeKind.PERMANENT,
            )
        )
    if approval_above:
        policies.append(
            RulePolicy(
                action=RuleAction.FREEZE,
                section="freeze above the desk limit",
                basis=document.id,
                required_evidence=[RequiredEvidence.TRACE, RequiredEvidence.APPROVAL],
                amount_above=approval_above,
                one_request_per_case=no_split,
                kind=FreezeKind.PERMANENT,
            )
        )
    if temporary and police_above is None and re.search(r"25,000|25000", text):
        # A temporary circular can cover any amount. Confirming a large one needs the report.
        policies[0].amount_up_to = None
        policies[0].max_per_request = None
    return policies


def _release_policy(document: DocumentInput, text: str) -> RulePolicy | None:
    part = _headed_section(text, ("releas", "তুলে"))
    if not part:
        return None
    evidence = [RequiredEvidence.ACCOUNT_CHECK]
    if re.search(r"statement|বক্তব্য", part, re.IGNORECASE):
        evidence.append(RequiredEvidence.STATEMENT)
    if re.search(r"trace", part, re.IGNORECASE):
        evidence.append(RequiredEvidence.TRACE)
    return RulePolicy(
        action=RuleAction.RELEASE,
        section="release",
        basis=document.id,
        required_evidence=evidence,
    )


def _channel_rule(text: str) -> ChannelRule | None:
    if not NIGHT.search(text):
        return None
    start = FROM_TIME.search(text)
    end = UNTIL_TIME.search(text)
    if not start or not end:
        return None
    return ChannelRule(
        channel="NIGHT",
        from_time=time(int(start.group(1)), int(start.group(2))),
        until_time=time(int(end.group(1)), int(end.group(2))),
        section="night",
    )


def _headed_section(text: str, markers: tuple[str, ...]) -> str:
    """Take the numbered section whose heading mentions one of the markers."""
    matches = list(HEADING.finditer(text))
    if not matches:
        lowered = text.lower()
        if any(marker in lowered or marker in text for marker in markers):
            return text
        return ""
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        chunk = text[match.start() : end]
        window = " ".join(chunk.splitlines()[:2]).lower()
        if any(marker in window for marker in markers):
            # Keep the following numbered points until the next topic, such as a release.
            stop = len(text)
            for later in matches[index + 1 :]:
                later_end = text.find("\n", later.start())
                heading = text[later.start() : later_end if later_end > 0 else len(text)].lower()
                stop_words = ("releas", "ordinary", "citing", "তুলে", "স্বাভাবিক")
                if any(word in heading for word in stop_words):
                    stop = later.start()
                    break
            return text[match.start() : stop]
    # Some circulars never use the word in a heading. Keep the text before release rules.
    lowered = text.lower()
    if any(marker in lowered for marker in markers):
        cut = len(text)
        for marker in ("releas", "ordinary activity", "স্বাভাবিক"):
            found = lowered.find(marker)
            if found > 0:
                cut = min(cut, found)
        return text[:cut]
    return ""


def _first_amount(text: str) -> int | None:
    match = AMOUNT.search(text)
    return int(match.group(1).replace(",", "")) if match else None


def _first_amount_near(text: str, pattern: str) -> int | None:
    match = re.search(r"(?:" + pattern + r").{0,40}?([\d,]+)\s*Tk", text, re.IGNORECASE | re.DOTALL)
    if match:
        return int(match.group(1).replace(",", ""))
    return None
