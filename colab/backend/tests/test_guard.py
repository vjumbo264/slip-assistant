from slip_backend.guard import NumberLedger, StreamGuard, contains_forbidden, sanitize_text, SAFE_SENTENCE, UNBACKED_SENTENCE


def test_forbidden_detected():
    for t in [
        "This is a sure bet.",
        "A banker pick",
        "guaranteed win",
        "It's a lock",
        "you can't lose",
        "cannot fail",
        "can't fail",
        "fixed match today",
        "100% win",
        "risk-free slip",
        "Sure-bet!",
    ]:
        assert contains_forbidden(t), t
    for t in ["The locked predictions", "Blockbuster game", "No pick is certain", "bankruptcy"]:
        assert not contains_forbidden(t), t


def test_sanitize_replaces_sentence():
    out = sanitize_text("Here you go. This is a sure bet! Good luck.")
    assert SAFE_SENTENCE in out and "sure bet" not in out and "Here you go." in out


def test_unbacked_percentages_replaced():
    ledger = NumberLedger()
    ledger.add_text('{"chance":"23%"} total 3.4')
    assert "23%" in sanitize_text("Your chance is 23%.", ledger)
    assert "23.4%" in sanitize_text("Your chance is 23.4%.", ledger)  # within rounding
    assert UNBACKED_SENTENCE in sanitize_text("Your chance is 80%.", ledger)
    assert "80" not in sanitize_text("Your chance is 80 percent.", ledger)


def test_stream_guard_across_chunks():
    ledger = NumberLedger()
    g = StreamGuard(ledger)
    out = []
    for c in ["Hello the", "re. This is a su", "re bet. Fine.", " Last one"]:
        out += g.feed(c)
    out += g.flush()
    joined = "".join(out)
    assert "sure bet" not in joined and SAFE_SENTENCE in joined and "Last one" in joined and joined.startswith("Hello there.")
