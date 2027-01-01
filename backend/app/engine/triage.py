"""Code-only reading of a message when the language model is unsure."""

import re

RELEASE = re.compile(
    r"release|unblock|unfreeze|atke|আটকে|ফ্রিজ তুল|tule den|freeze tule|taka atke",
    re.IGNORECASE,
)
THEFT = re.compile(
    r"stolen|stole\b|theft|thief|fraud|scam|hacked|tricked|unauthori[sz]ed|money (is|was|has) gone"
    r"|\bchuri|\bchor\b|protarona|চুরি|চোর|প্রতারণা|প্রতারক|হ্যাক",
    re.IGNORECASE,
)
QUESTION = re.compile(
    r"\?|koto|limit|charge|fee|কত|সীমা|কিভাবে|how (do|can|much)|what is",
    re.IGNORECASE,
)
BANGLISH = re.compile(
    r"\b(ami|amar|kese|gese|koren|bhai|account theke|pathaisi|hoyeche|hoise|nai)\b",
    re.IGNORECASE,
)


def looks_like_release(text: str) -> bool:
    return RELEASE.search(text) is not None


def looks_like_theft(text: str) -> bool:
    return THEFT.search(text) is not None


def looks_like_question(text: str) -> bool:
    return QUESTION.search(text) is not None


def reply_language(text: str, fallback: str) -> str:
    if re.search(r"[\u0980-\u09ff]", text):
        return "BANGLA"
    if BANGLISH.search(text):
        return "BANGLISH"
    return fallback
