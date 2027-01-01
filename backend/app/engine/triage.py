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
# Not "taka", "please" or "account": people write those in English too.
BANGLISH = re.compile(
    r"\b(ami|amar|amake|amader|apni|apnar|apnara|apu|bhai|vai|kese|gese|geche|gelo|koren|korbo|korsi"
    r"|korchi|korlam|kori|koro|korun|kisu|kichu|keno|kivabe|kibhabe|theke|hoise|hoyeche|hobe|hoy"
    r"|hajar|pathaisi|pathiyechi|pathailam|disi|diyechi|dilam|den|din|nai|nei|ase|ache|ekta|ekjon"
    r"|eta|ota|oita|koto|kothay|kobe|bolse|boleche|bollo|churi|chor|ferot|bhul|tader|tar|sob|ekhon)\b",
    re.IGNORECASE,
)
ENOUGH_WORDS = 2  # One word can be a name or a typing error.


def looks_like_release(text: str) -> bool:
    return RELEASE.search(text) is not None


def looks_like_theft(text: str) -> bool:
    return THEFT.search(text) is not None


def looks_like_question(text: str) -> bool:
    return QUESTION.search(text) is not None


def reply_language(text: str, model_says: str) -> str:
    """The letters decide first, then the words, and the model only when both leave doubt."""
    if re.search(r"[\u0985-\u09b9]", text):  # Not the digits: Banglish uses them too.
        return "BANGLA"
    words = {word.lower() for word in BANGLISH.findall(text)}
    if len(words) >= ENOUGH_WORDS or (words and model_says != "ENGLISH"):
        return "BANGLISH"
    return "BANGLISH" if model_says == "BANGLA" else model_says
