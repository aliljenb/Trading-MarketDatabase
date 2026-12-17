from market_database.domain.subscribed_trading_item.import_outcome import ImportOutcome


def test_exactly_the_seven_outcomes() -> None:
    assert {o.name for o in ImportOutcome} == {
        "ADDED",
        "REQUESTED",
        "ALREADY_PRESENT",
        "REJECTED_MALFORMED",
        "REJECTED_UNKNOWN",
        "REJECTED_UNSUPPORTED",
        "FAILED",
    }
