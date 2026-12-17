from market_database.domain.shared.exceptions import NaiveTimestamp


def test_naive_timestamp_names_the_field() -> None:
    error = NaiveTimestamp("added_at")
    assert isinstance(error, ValueError)
    assert error.name == "added_at"
    assert "added_at" in str(error)
