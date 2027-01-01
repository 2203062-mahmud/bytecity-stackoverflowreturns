"""Finds phone numbers however people write them, so that they can be hidden."""

import re

HIDDEN = "[phone number]"

# Bangla digits, `+880`, spaces, dashes and half-hidden numbers such as `01XXX-345678` all count.
PHONE = re.compile(
    r"(?<!\d)(?:"
    r"(?:(?:\+|00)?[8৮]{2}[ -]?)?[0০][ -]?[1১][\dXx](?:[ -]?[\dXx*]){8}\d*"
    r"|(?:\+|00)?[8৮]{2}[ -]?[1১][\dXx](?:[ -]?[\dXx*]){8}\d*"
    r"|[0০][1১][\dXx][\dXx-]{7,}"  # A digit is missing or was mistyped.
    r"|[1১][3-9৩-৯]\d{8}(?!\d)"  # Without the first 0.
    r")"
)


def mask_phones(text: str) -> str:
    return PHONE.sub(HIDDEN, text)
