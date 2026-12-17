from market_database.api.desktop.code_selection import CodeSelection

CODES = ["A.US", "B.US", "C.US", "D.US", "E.US"]


def selection() -> CodeSelection:
    result = CodeSelection()
    result.replace_items(CODES)
    return result


def test_toggle_on_and_off() -> None:
    s = selection()
    s.toggle("B.US")
    assert s.selected() == ["B.US"] and s.count == 1
    s.toggle("B.US")
    assert s.selected() == [] and s.count == 0


def test_range_downwards_and_upwards() -> None:
    s = selection()
    s.toggle("B.US")
    s.select_range("D.US", True)
    assert s.selected() == ["B.US", "C.US", "D.US"]
    s = selection()
    s.toggle("D.US")
    s.select_range("B.US", True)
    assert s.selected() == ["B.US", "C.US", "D.US"]


def test_range_can_deselect() -> None:
    s = selection()
    s.toggle("A.US")
    s.select_range("E.US", True)
    assert s.count == 5
    s.select_range("C.US", False)
    assert s.selected() == ["A.US", "B.US"]


def test_range_without_a_starting_point_acts_as_a_plain_click() -> None:
    s = selection()
    s.select_range("C.US", True)
    assert s.selected() == ["C.US"]


def test_a_starting_point_that_left_the_list_is_forgotten() -> None:
    s = selection()
    s.toggle("B.US")
    s.replace_items(["A.US", "C.US", "D.US"])
    s.select_range("D.US", True)
    assert s.selected() == ["D.US"]


def test_replace_items_keeps_the_still_listed_selection_and_does_not_select_new_codes() -> None:
    s = selection()
    s.toggle("A.US")
    s.toggle("C.US")
    s.replace_items(["C.US", "F.US", "A.US"])
    assert s.selected() == ["C.US", "A.US"]
    assert not s.is_selected("F.US")
    s.replace_items(["F.US"])
    assert s.count == 0


def test_selected_is_in_list_order() -> None:
    s = selection()
    s.toggle("D.US")
    s.toggle("A.US")
    assert s.selected() == ["A.US", "D.US"]
