"""Stops a reply from telling someone what they may not see."""

import re

ACCOUNT = re.compile(r"\b(?:BC|DW|NB|OH|SK)-\d+\b")
PHONE = re.compile(r"(?:\+?88)?01[\dXx-]{8,}")
AMOUNT = re.compile(r"\b\d{1,3}(?:,\d{3})+\s*Tk\b|\b\d{4,}\s*Tk\b", re.IGNORECASE)

SAFE = {
    "BANGLA": "আপনার অনুরোধ পেয়েছি। পরবর্তী ধাপ আপনার ব্যাংক জানাবে।",
    "BANGLISH": "Apnar onurodh peyechi. Poroborti dhap apnar bank janabe.",
    "ENGLISH": "We received your request. Your bank will tell you the next step.",
}


def caller_may_see_account(customer_accounts: list[str], account_id: str) -> bool:
    return account_id in customer_accounts


def safe_reply(
    text: str,
    *,
    language: str,
    customer_accounts: list[str],
    owner: bool,
    hidden_names: list[str] | None = None,
) -> str:
    """Return the reply if it is safe, otherwise a short reply with no account details."""
    if owner:
        leaked_accounts = [
            account for account in ACCOUNT.findall(text) if account not in customer_accounts
        ]
        if not leaked_accounts and not _has_hidden_name(text, hidden_names or []):
            return text
        return SAFE.get(language, SAFE["ENGLISH"])
    if ACCOUNT.search(text) or PHONE.search(text) or AMOUNT.search(text):
        return SAFE.get(language, SAFE["ENGLISH"])
    if _has_hidden_name(text, hidden_names or []):
        return SAFE.get(language, SAFE["ENGLISH"])
    return text


def _has_hidden_name(text: str, names: list[str]) -> bool:
    lowered = text.lower()
    return any(name and name.lower() in lowered for name in names)
