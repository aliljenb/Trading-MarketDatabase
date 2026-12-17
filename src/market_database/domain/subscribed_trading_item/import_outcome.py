"""The possible results for one submitted code."""

from enum import Enum


class ImportOutcome(Enum):
    ADDED = "ADDED"
    REQUESTED = "REQUESTED"
    ALREADY_PRESENT = "ALREADY_PRESENT"
    REJECTED_MALFORMED = "REJECTED_MALFORMED"
    REJECTED_UNKNOWN = "REJECTED_UNKNOWN"
    REJECTED_UNSUPPORTED = "REJECTED_UNSUPPORTED"
    FAILED = "FAILED"
