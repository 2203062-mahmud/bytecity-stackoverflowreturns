"""Ids and numbers in the texts that models write."""

import pytest

from app.llm.checks import check_written_text, mentions

FACTS = ["৬০,০০০ Tk was stolen in TX-123", "12,000 Tk is frozen at DW-7"]


@pytest.mark.parametrize("text", ["see TX-123", "tx 123 dekhen", "TX১২৩ দেখুন", "(TX123)"])
def test_an_id_is_found_however_people_write_it(text):
    assert mentions(text, "TX-123")


@pytest.mark.parametrize("text", ["see TX-1234", "see ATX-123", "see 123", ""])
def test_a_different_id_is_not_the_same(text):
    assert not mentions(text, "TX-123")


@pytest.mark.parametrize("text", ["60000 Tk", "১২,০০০ টাকা ফ্রিজ", "60,000 Tk, TX-123", "No numbers"])
def test_a_text_may_repeat_the_facts_in_any_digits(text):
    check_written_text(text, FACTS)


@pytest.mark.parametrize("text", ["61,000 Tk", "See BC-7", "Within 24 hours", "৬১,০০০ টাকা", " "])
def test_a_text_with_an_invented_number_or_id_is_refused(text):
    with pytest.raises(ValueError):
        check_written_text(text, FACTS)
