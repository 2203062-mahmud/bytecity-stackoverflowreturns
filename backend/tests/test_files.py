from app.engine.files import facts_from_text
from app.rules.text import pdf_text


def test_a_report_text_yields_the_transfer_and_amount():
    transfers, amounts = facts_from_text("GD copy for TX-1067154, amount 20,000 Tk")
    assert transfers == ["TX-1067154"]
    assert 20000 in amounts


def test_empty_pdf_bytes_are_not_invented():
    assert pdf_text(b"%PDF-1.4\n%%EOF") == ""
