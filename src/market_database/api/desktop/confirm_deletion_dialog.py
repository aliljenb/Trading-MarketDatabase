"""Asks the trader to confirm deleting several codes, listing every one of them."""

from collections.abc import Sequence

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)


def confirmation_heading(count: int) -> str:
    if count == 1:
        return "Delete 1 code? It is removed from the subscription and its local price data is deleted."
    return (
        f"Delete {count} codes? They are removed from the subscription and their local price "
        "data is deleted."
    )


class ConfirmDeletionDialog(QDialog):
    def __init__(self, codes: Sequence[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Delete codes")
        self.setModal(True)
        heading = QLabel(confirmation_heading(len(codes)))
        heading.setWordWrap(True)
        self._list = QPlainTextEdit("\n".join(codes))
        self._list.setReadOnly(True)
        self._buttons = QDialogButtonBox()
        self._delete = self._buttons.addButton("Delete", QDialogButtonBox.ButtonRole.AcceptRole)
        self._cancel = self._buttons.addButton("Cancel", QDialogButtonBox.ButtonRole.RejectRole)
        self._cancel.setDefault(True)
        self._delete.setAutoDefault(False)
        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(heading)
        layout.addWidget(self._list)
        layout.addWidget(self._buttons)
        self._heading = heading
        self.resize(420, 360)

    def heading_text(self) -> str:
        return self._heading.text()

    def listed_codes(self) -> list[str]:
        text = self._list.toPlainText()
        return text.split("\n") if text else []


def confirm_deletion(codes: Sequence[str], parent: QWidget | None = None) -> bool:
    """Show the dialog and return whether the trader chose Delete."""
    return ConfirmDeletionDialog(codes, parent).exec() == QDialog.DialogCode.Accepted
