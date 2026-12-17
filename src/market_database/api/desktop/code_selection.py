"""Tracks which of the listed codes the trader has selected."""

from collections.abc import Sequence


class CodeSelection:
    """The selected codes and the starting point of a range. Plain Python, no Qt."""

    def __init__(self) -> None:
        self._codes: list[str] = []
        self._selected: set[str] = set()
        self._anchor: str | None = None

    def replace_items(self, codes: Sequence[str]) -> None:
        """Set the listed codes: still-listed selected codes stay selected, new ones are not."""
        self._codes = list(codes)
        self._selected &= set(self._codes)
        if self._anchor not in self._selected and self._anchor not in self._codes:
            self._anchor = None

    def toggle(self, code: str) -> None:
        if code not in self._codes:
            return
        self._selected ^= {code}
        self._anchor = code

    def select_range(self, code: str, checked: bool) -> None:
        """Give every code from the last toggled one to `code` the state `checked`."""
        if code not in self._codes:
            return
        if self._anchor is None or self._anchor not in self._codes:
            self._set(code, checked)
            return
        start, end = sorted((self._codes.index(self._anchor), self._codes.index(code)))
        for listed in self._codes[start : end + 1]:
            self._set(listed, checked)
        self._anchor = code

    def is_selected(self, code: str) -> bool:
        return code in self._selected

    def selected(self) -> list[str]:
        return [code for code in self._codes if code in self._selected]

    @property
    def count(self) -> int:
        return len(self._selected)

    def _set(self, code: str, checked: bool) -> None:
        if checked:
            self._selected.add(code)
        else:
            self._selected.discard(code)
        self._anchor = code
