"""The twelve comparison checks, their results, and the choice between VPNs.

Results are kept in var/lib/burrow/compare.json as a list, oldest first. A
check done again is added at the end, and the last result is the one counted.
CompareError messages come from burrow.words and never repeat the bad value.
"""
import json
import os
import tempfile
from typing import NamedTuple

from burrow import paths, words
from burrow.vpn import PROVIDERS

_PATH = "var/lib/burrow/compare.json"

UNDECIDED = "undecided"

# The choices pick() compares. The fake one may be recorded, never picked.
CANDIDATES = tuple(name for name in PROVIDERS if name != "fake")


class Check(NamedTuple):
    id: int
    name: str
    rule: str
    must_pass: bool


class Pick(NamedTuple):
    choice: str  # a name from CANDIDATES, or UNDECIDED
    reason: str  # why it is undecided; empty when a choice was made


_MUST_PASS = (2, 6, 7, 8, 10)

CHECKS = tuple(
    Check(number, name, rule, number in _MUST_PASS)
    for number, (name, rule) in enumerate((
        (words.CHECK_JOIN_NAME, words.CHECK_JOIN_RULE),
        (words.CHECK_HOME_NAME, words.CHECK_HOME_RULE),
        (words.CHECK_SPEED_NAME, words.CHECK_SPEED_RULE),
        (words.CHECK_SERVER_NAME, words.CHECK_SERVER_RULE),
        (words.CHECK_APP_NAME, words.CHECK_APP_RULE),
        (words.CHECK_OFF_NAME, words.CHECK_OFF_RULE),
        (words.CHECK_RESTART_NAME, words.CHECK_RESTART_RULE),
        (words.CHECK_WEEK_NAME, words.CHECK_WEEK_RULE),
        (words.CHECK_TV_NAME, words.CHECK_TV_RULE),
        (words.CHECK_BROWSER_NAME, words.CHECK_BROWSER_RULE),
        (words.CHECK_DEVICES_NAME, words.CHECK_DEVICES_RULE),
        (words.CHECK_BATTERY_NAME, words.CHECK_BATTERY_RULE),
    ), start=1)
)


class CompareError(Exception):
    """A result is wrong, or the saved results cannot be used."""


def _validated(provider, check_id, passed, note, taps):
    """Return the result as it is saved, or raise CompareError."""
    # type() rather than isinstance: True must not count as check 1 or 1 tap.
    if not isinstance(provider, str) or provider not in PROVIDERS:
        raise CompareError(words.FAILED_RESULT_CHOICE)
    if type(check_id) is not int or not 1 <= check_id <= len(CHECKS):
        raise CompareError(words.FAILED_RESULT_NUMBER)
    if type(passed) is not bool:
        raise CompareError(words.FAILED_RESULT_ANSWER)
    if not isinstance(note, str):
        raise CompareError(words.FAILED_RESULT_NOTE)
    if taps is not None and (type(taps) is not int or taps < 0):
        raise CompareError(words.FAILED_RESULT_TAPS)
    return {"provider": provider, "check_id": check_id, "passed": passed,
            "note": note, "taps": taps}


def _load():
    """Return the saved results; none saved yet is an empty list."""
    try:
        data = json.loads(paths.p(_PATH).read_text(encoding="utf-8"))
        if not isinstance(data, list):
            raise ValueError
        return [_validated(**entry) for entry in data]
    except FileNotFoundError:
        return []
    except OSError:
        raise CompareError(words.FAILED_RESULTS_UNREADABLE) from None
    except (ValueError, TypeError, RecursionError, CompareError):
        raise CompareError(words.FAILED_RESULTS_DAMAGED) from None


def _save(results):
    """Replace the file in one step, so a power cut leaves no half file."""
    target = paths.p(_PATH)
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(
        dir=target.parent, prefix=".compare-", suffix=".tmp"
    )
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump(results, out, indent=2)
            out.write("\n")
            out.flush()
            os.fsync(out.fileno())
        os.replace(temp, target)
    except BaseException:
        os.unlink(temp)
        raise


def record(provider, check_id, passed, note, taps=None):
    """Add one result. A damaged file is reported and left as it is."""
    result = _validated(provider, check_id, passed, note, taps)
    results = _load()
    try:
        _save(results + [result])
    except OSError:
        raise CompareError(words.FAILED_RESULTS_SAVE) from None


def pick():
    """Return the Pick that the saved results lead to."""
    latest = {name: {} for name in PROVIDERS}
    for result in _load():
        latest[result["provider"]][result["check_id"]] = result

    passed = {name: {number for number, result in latest[name].items()
                     if result["passed"]}
              for name in CANDIDATES}
    missing = {name: [check.id for check in CHECKS
                      if check.must_pass and check.id not in passed[name]]
               for name in CANDIDATES}
    qualified = [name for name in CANDIDATES if not missing[name]]

    if not qualified:
        details = []
        for name in CANDIDATES:
            details += [name, ", ".join(map(str, missing[name]))]
        return Pick(UNDECIDED, words.reason_neither(*details))
    if len(qualified) == 1:
        return Pick(qualified[0], "")

    first, second = qualified
    if len(passed[first]) != len(passed[second]):
        return Pick(max(qualified, key=lambda name: len(passed[name])), "")

    # Totals only compare if taps were counted on the same checks for both;
    # otherwise the one with fewer counts would win by having less counted.
    taps = {name: {number: result["taps"]
                   for number, result in latest[name].items()
                   if result["taps"] is not None}
            for name in qualified}
    if taps[first].keys() != taps[second].keys():
        return Pick(UNDECIDED, words.REASON_TAPS_UNEVEN)
    totals = {name: sum(taps[name].values()) for name in qualified}
    if totals[first] != totals[second]:
        return Pick(min(qualified, key=totals.get), "")
    return Pick(UNDECIDED, words.REASON_TIED)
