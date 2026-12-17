from market_database.domain.subscribed_trading_item.import_outcome import ImportOutcome


def test_exactly_the_five_outcomes() -> None:
    assert {o.name for o in ImportOutcome} == {
        "ADDED",
        "ALREADY_PRESENT",
        "REJECTED_MALFORMED",
        "REJECTED_UNKNOWN",
        "FAILED",
    }
