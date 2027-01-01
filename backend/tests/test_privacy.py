from app.engine.privacy import safe_reply


def test_a_relative_does_not_receive_account_details():
    reply = safe_reply(
        "We froze 20000 Tk in NB-7315 for Tasnia Rahman.",
        language="ENGLISH",
        customer_accounts=["NB-1864"],
        owner=False,
        hidden_names=["Tasnia Rahman"],
    )
    assert "NB-7315" not in reply
    assert "20000" not in reply
    assert "Tasnia" not in reply


def test_an_owner_may_hear_about_their_own_account():
    text = "We are checking NB-1864."
    assert (
        safe_reply(
            text,
            language="ENGLISH",
            customer_accounts=["NB-1864"],
            owner=True,
        )
        == text
    )


def test_an_owner_does_not_hear_another_account():
    reply = safe_reply(
        "The money went to NB-7315.",
        language="ENGLISH",
        customer_accounts=["NB-1864"],
        owner=True,
    )
    assert "NB-7315" not in reply
