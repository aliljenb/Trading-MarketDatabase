"""Write use cases of the Subscribed Trading Item aggregate."""

from collections.abc import Callable, Generator, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from market_database.application.subscribed_trading_item.deletion_job import (
    CodeDeleter,
    DeletionJob,
)
from market_database.application.subscribed_trading_item.dto import AddResultDto
from market_database.application.subscribed_trading_item.import_job import ImportJob
from market_database.domain.subscribed_trading_item.entities import SubscribedTradingItem
from market_database.domain.subscribed_trading_item.exceptions import (
    LookupFailed,
    PersistenceError,
    RequestNotPermitted,
    TradingItemStoreError,
    UnknownEodhdCode,
    UnsupportedEodhdCode,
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
    """The outcomes of one step, plus the cause of each rejected or failed code."""

    summary: ImportSummary
    causes: Mapping[str, Exception]


class _Step:
    """Collects the outcomes and causes of the codes one step decided."""

    def __init__(self) -> None:
        self._outcomes: dict[str, ImportOutcome] = {}
        self._causes: dict[str, Exception] = {}

    def decide(self, code: EodhdCode, outcome: ImportOutcome) -> None:
        self._outcomes[code.value] = outcome

    def refuse(self, code: EodhdCode, outcome: ImportOutcome, cause: Exception) -> None:
        self._outcomes[code.value] = outcome
        self._causes[code.value] = cause

    def fail(self, codes: Iterable[EodhdCode], cause: Exception) -> None:
        for code in codes:
            self.refuse(code, ImportOutcome.FAILED, cause)

    def is_empty(self) -> bool:
        return not self._outcomes

    def result(self) -> SubscribeResult:
        return SubscribeResult(ImportSummary(self._outcomes), dict(self._causes))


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

    def execute(self, codes: Sequence[EodhdCode]) -> Generator[SubscribeResult, None, None]:
        """Yield the results of the chunk's steps; together they cover every code once.

        A result comes only after the codes it covers are stored, so a caller that stops asking
        leaves no code subscribed but not stored. Codes the store does not resolve are requested
        one at a time, and the caller can stop between two requests.
        """
        step = _Step()
        wanted = list(dict.fromkeys(codes))
        try:
            present = self._repository.present(wanted)
        except PersistenceError as error:
            step.fail(wanted, error)
            yield step.result()
            return
        for code in wanted:
            if code in present:
                step.decide(code, ImportOutcome.ALREADY_PRESENT)
        missing = [code for code in wanted if code not in present]
        unresolved: list[EodhdCode] = []
        if missing:
            try:
                resolution = self._gateway.resolve(missing)
            except TradingItemStoreError as error:
                step.fail(missing, error)
                yield step.result()
                return
            ids: dict[EodhdCode, TradingItemId] = {}
            for code in missing:
                if code in resolution.resolved:
                    ids[code] = resolution.resolved[code]
                elif code in resolution.unknown:
                    unresolved.append(code)
                else:
                    step.fail([code], LookupFailed("the store gave no answer for the code"))
            self._subscribe_and_store(ids, step)
        if not step.is_empty():
            yield step.result()
        yield from self._request_each(unresolved)

    def _subscribe_and_store(self, ids: Mapping[EodhdCode, TradingItemId], step: _Step) -> None:
        if not ids:
            return
        try:
            self._gateway.subscribe(list(ids.values()))
        except TradingItemStoreError as error:
            step.fail(ids, error)
            return
        for code, trading_item_id in ids.items():
            self._store(code, trading_item_id, ImportOutcome.ADDED, step)

    def _request_each(self, codes: Sequence[EodhdCode]) -> Iterator[SubscribeResult]:
        for position, code in enumerate(codes):
            step = _Step()
            try:
                trading_item_id = self._gateway.request(code)
            except RequestNotPermitted as error:
                # Every further request would be refused for the same reason.
                step.fail(codes[position:], error)
                yield step.result()
                return
            except UnknownEodhdCode as error:
                step.refuse(code, ImportOutcome.REJECTED_UNKNOWN, error)
            except UnsupportedEodhdCode as error:
                step.refuse(code, ImportOutcome.REJECTED_UNSUPPORTED, error)
            except TradingItemStoreError as error:
                step.fail([code], error)
            else:
                self._store(code, trading_item_id, ImportOutcome.REQUESTED, step)
            yield step.result()

    def _store(
        self,
        code: EodhdCode,
        trading_item_id: TradingItemId,
        outcome: ImportOutcome,
        step: _Step,
    ) -> None:
        item = SubscribedTradingItem.subscribed(code, trading_item_id, self._now())
        try:
            self._repository.add(item)
        except PersistenceError as error:
            step.fail([code], error)
        else:
            step.decide(code, outcome)


class AddTradingItem:
    """Runs the manual-add use case for one raw input."""

    def __init__(self, subscribe_codes: SubscribeCodes) -> None:
        self._subscribe_codes = subscribe_codes

    @staticmethod
    def validate(raw: str) -> None:
        """Raise `MalformedEodhdCode` if `raw` is not a well-formed code; no outbound call."""
        EodhdCode.parse(raw)

    def execute(self, raw: str) -> AddResultDto:
        code = EodhdCode.parse(raw)  # MalformedEodhdCode, before any outbound call
        summary = ImportSummary()
        causes: dict[str, Exception] = {}
        for result in self._subscribe_codes.execute([code]):
            summary = summary.merge(result.summary)
            causes.update(result.causes)
        outcome = summary.outcomes[code.value]
        match outcome:
            case ImportOutcome.ADDED:
                return AddResultDto(code.value, "added")
            case ImportOutcome.REQUESTED:
                return AddResultDto(code.value, "requested")
            case ImportOutcome.ALREADY_PRESENT:
                return AddResultDto(code.value, "already_present")
            case _:
                cause = causes[code.value]
                failure = self._named(code, cause)
                if failure is cause:
                    raise cause
                raise failure from cause

    @staticmethod
    def _named(code: EodhdCode, cause: Exception) -> Exception:
        """A failure that names the code; a refusal already does."""
        if isinstance(cause, TradingItemStoreError | PersistenceError):
            return type(cause)(f"{code.value}: {cause.cause}")
        return cause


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


class DeleteTradingItems:
    """Starts a Deletion Job for the codes selected in one action."""

    def __init__(self, deleter: CodeDeleter) -> None:
        self._deleter = deleter

    def start(self, codes: Sequence[str]) -> DeletionJob:
        """Remove duplicates (keeping the first-seen order) and start the job on a copy."""
        job = DeletionJob(list(dict.fromkeys(codes)), self._deleter)
        job.start()
        return job
