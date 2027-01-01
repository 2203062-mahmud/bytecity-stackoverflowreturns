"""What code makes of a message on its own, when the models are down or unsure."""

import pytest

from app.engine.triage import looks_like_theft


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
