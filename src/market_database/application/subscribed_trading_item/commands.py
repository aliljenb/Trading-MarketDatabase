"""Write use cases of the Subscribed Trading Item aggregate."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from market_database.application.subscribed_trading_item.dto import AddResultDto
from market_database.application.subscribed_trading_item.import_job import ImportJob
from market_database.domain.subscribed_trading_item.entities import SubscribedTradingItem
from market_database.domain.subscribed_trading_item.exceptions import (
    PersistenceError,
    TradingItemStoreError,
    UnknownEodhdCode,
)
from market_database.domain.subscribed_trading_item.import_outcome import ImportOutcome
from market_database.domain.subscribed_trading_item.import_summary import ImportSummary
from market_database.domain.subscribed_trading_item.price_data_store import PriceDataStore
from market_database.domain.subscribed_trading_item.repository import (
    SubscribedTradingItemRepository,
)
from market_database.domain.subscribed_trading_item.trading_item_store_gateway import (
    TradingItemStoreGateway,
)
from market_database.domain.subscribed_trading_item.trading_items_file import TradingItemsFile
from market_database.domain.subscribed_trading_item.value_objects import (
    EodhdCode,
    TradingItemId,
)
from market_database.domain.sync_run.sync_exclusion import SyncExclusion

Clock = Callable[[], datetime]


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class SubscribeResult:
    """The outcomes of one chunk, plus the cause of each `FAILED` code."""

    summary: ImportSummary
    failures: Mapping[str, TradingItemStoreError | PersistenceError]


class SubscribeCodes:
    """Turns one chunk of codes into subscriptions, with an outcome per code."""

    def __init__(
        self,
        repository: SubscribedTradingItemRepository,
        gateway: TradingItemStoreGateway,
        now: Clock = _utc_now,
    ) -> None:
        self._repository = repository
        self._gateway = gateway
        self._now = now

    def execute(self, codes: Sequence[EodhdCode]) -> ImportSummary:
        return self.execute_detailed(codes).summary

    def execute_detailed(self, codes: Sequence[EodhdCode]) -> SubscribeResult:
        outcomes: dict[str, ImportOutcome] = {}
        failures: dict[str, TradingItemStoreError | PersistenceError] = {}

        def fail(
            failed: Sequence[EodhdCode], cause: TradingItemStoreError | PersistenceError
        ) -> None:
            for code in failed:
                outcomes[code.value] = ImportOutcome.FAILED
                failures[code.value] = cause

        wanted = list(dict.fromkeys(codes))
        try:
            present = self._repository.present(wanted)
        except PersistenceError as error:
            fail(wanted, error)
            return SubscribeResult(ImportSummary(outcomes), failures)
        for code in wanted:
            if code in present:
                outcomes[code.value] = ImportOutcome.ALREADY_PRESENT
        missing = [code for code in wanted if code not in present]
        if not missing:
            return SubscribeResult(ImportSummary(outcomes), failures)

        try:
            resolution = self._gateway.resolve(missing)
        except TradingItemStoreError as error:
            fail(missing, error)
            return SubscribeResult(ImportSummary(outcomes), failures)
        ids: dict[EodhdCode, TradingItemId] = {}
        for code in missing:
            if code in resolution.resolved:
                ids[code] = resolution.resolved[code]
            elif code in resolution.unknown:
                outcomes[code.value] = ImportOutcome.REJECTED_UNKNOWN
            else:
                fail([code], TradingItemStoreError("the store gave no answer for the code"))

        if ids:
            try:
                self._gateway.subscribe(list(ids.values()))
            except TradingItemStoreError as error:
                fail(list(ids), error)
                return SubscribeResult(ImportSummary(outcomes), failures)
            for code, trading_item_id in ids.items():
                item = SubscribedTradingItem.subscribed(code, trading_item_id, self._now())
                try:
                    self._repository.add(item)
                except PersistenceError as error:
                    fail([code], error)
                else:
                    outcomes[code.value] = ImportOutcome.ADDED
        return SubscribeResult(ImportSummary(outcomes), failures)


class AddTradingItem:
    """Runs the manual-add use case for one raw input."""

    def __init__(self, subscribe_codes: SubscribeCodes) -> None:
        self._subscribe_codes = subscribe_codes

    def execute(self, raw: str) -> AddResultDto:
        code = EodhdCode.parse(raw)  # MalformedEodhdCode, before any outbound call
        result = self._subscribe_codes.execute_detailed([code])
        outcome = result.summary.outcomes[code.value]
        if outcome is ImportOutcome.REJECTED_UNKNOWN:
            raise UnknownEodhdCode(code.value)
        if outcome is ImportOutcome.FAILED:
            cause = result.failures[code.value]
            raise type(cause)(f"{code.value}: {cause.cause}") from cause
        return AddResultDto(code.value, already_present=outcome is ImportOutcome.ALREADY_PRESENT)


class ImportTradingItemsFile:
    """Starts an Import Job for a submitted file."""

    def __init__(self, subscribe_codes: SubscribeCodes) -> None:
        self._subscribe_codes = subscribe_codes

    def start(self, content: bytes) -> ImportJob:
        """Parse `content` and start the job.

        Raises `UnreadableTradingItemsFile`, `EmptyTradingItemsFile` or `TooManyCodes`
        before anything changes.
        """
        file = TradingItemsFile.parse(content)
        job = ImportJob(file, self._subscribe_codes)
        job.start()
        return job


class DeleteTradingItem:
    """Runs the delete sequence for one code, while no Sync Run is active."""

    def __init__(
        self,
        exclusion: SyncExclusion,
        repository: SubscribedTradingItemRepository,
        gateway: TradingItemStoreGateway,
        price_data: PriceDataStore,
    ) -> None:
        self._exclusion = exclusion
        self._repository = repository
        self._gateway = gateway
        self._price_data = price_data

    def execute(self, raw: str) -> None:
        code = EodhdCode.parse(raw)
        with self._exclusion.hold():
            item = self._repository.get(code)
            if item is None:
                return
            self._gateway.unsubscribe([item.trading_item_id])
            self._price_data.purge(item.trading_item_id)
            self._repository.remove(code)
