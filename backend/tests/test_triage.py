"""What code makes of a message on its own, when the models are down or unsure."""

import pytest

from app.engine.triage import looks_like_theft, reply_language


@pytest.mark.parametrize(
    "text",
    ["TX-1 was stolen from me", "Amar taka churi hoyeche", "আমার টাকা চুরি হয়েছে", "I was scammed"],
)
def test_a_theft_is_recognised(text):
    assert looks_like_theft(text)


@pytest.mark.parametrize(
    "text", ["What is the daily limit?", "Please release my money", "Choritro certificate lagbe"]
)
def test_other_messages_are_not_thefts(text):
    assert not looks_like_theft(text)


@pytest.mark.parametrize(
    ("text", "model_says", "language"),
    [
        ("I lost 5,000 taka, please help", "ENGLISH", "ENGLISH"),
        ("amar taka chole gese, kisu koren", "ENGLISH", "BANGLISH"),
        ("আমার টাকা নাই", "ENGLISH", "BANGLA"),
        ("amar taka nai", "BANGLA", "BANGLISH"),
    ],
)
def test_the_reply_is_in_the_callers_language(text, model_says, language):
    assert reply_language(text, model_says) == language


def test_english_with_please_or_taka_stays_english():
    assert reply_language("Please freeze the 5000 taka that was stolen", "ENGLISH") == "ENGLISH"
    assert reply_language("amar taka churi hoyeche", "ENGLISH") == "BANGLISH"
