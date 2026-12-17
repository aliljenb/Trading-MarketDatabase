"""Remembers the window's size and panel widths between app starts."""

from PySide6.QtCore import QByteArray, QSettings
from PySide6.QtWidgets import QSplitter, QWidget

_GEOMETRY = "window/geometry"
_PANELS = "window/panels"


class WindowLayout:
    """Saves and restores one window's layout in the user's app preferences."""

    def __init__(self, preferences: QSettings) -> None:
        self._preferences = preferences

    def restore(self, window: QWidget, panels: QSplitter) -> None:
        """Apply the saved layout; without a usable one, the current layout stays."""
        geometry = self._preferences.value(_GEOMETRY)
        if isinstance(geometry, QByteArray):
            window.restoreGeometry(geometry)
        widths = self._preferences.value(_PANELS)
        if isinstance(widths, QByteArray):
            panels.restoreState(widths)

    def save(self, window: QWidget, panels: QSplitter) -> None:
        self._preferences.setValue(_GEOMETRY, window.saveGeometry())
        self._preferences.setValue(_PANELS, panels.saveState())
        self._preferences.sync()
