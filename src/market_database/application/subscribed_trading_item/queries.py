"""Read use cases of the Subscribed Trading Item aggregate."""

from market_database.application.subscribed_trading_item.dto import SubscribedTradingItemDto
from market_database.domain.subscribed_trading_item.repository import (
    SubscribedTradingItemRepository,
)


class ListSubscribedTradingItems:
    """Returns the internal list for display."""

    def __init__(self, repository: SubscribedTradingItemRepository) -> None:
        self._repository = repository

    def execute(self) -> list[SubscribedTradingItemDto]:
        items = sorted(self._repository.list_all(), key=lambda item: item.code)
        return [
            SubscribedTradingItemDto(
                code=item.code.value,
                trading_item_id=item.trading_item_id.value,
                added_at=item.added_at,
            )
            for item in items
        ]
