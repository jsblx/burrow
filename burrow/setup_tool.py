"""Laptop setup tool: the checks and the files that go on a card.

Nothing here finds, erases or writes a disk. prepare() only puts two small
files into a folder that already exists, normally the mounted card.
"""
import json
import os
import tempfile
from pathlib import Path
from typing import NamedTuple

from burrow import config, paths, vpn, words

LABELS = ("MAIN", "SPARE")
MAX_CARD_BYTES = 256 * 10**9

# First start reads this file; its fields are the ones written in prepare().
_SETUP_FILE = "burrow-setup.json"
_SPARE_SUFFIX = "-spare"


class SetupError(Exception):
    """A card could not be prepared. The message comes from burrow.words."""


class Step(NamedTuple):
    text: str
    worked: str
    didnt_work: str


def check_key(provider, text):
    """Return (ok, message). Checks the shape only, not that the key works."""
    try:
        good = isinstance(text, str) and vpn.key_looks_right(
            provider, text.strip())
    except vpn.VpnError as error:
        return False, str(error)
    return (True, words.KEY_LOOKS_RIGHT) if good else (
        False, words.FAILED_SETUP_KEY)


def card_is_safe(device):
    """Return (ok, message). A fact that is missing or odd counts as unsafe."""
    if device.get("mounted_system") is not False:
        return False, words.FAILED_CARD_SYSTEM
    if device.get("removable") is not True:
        return False, words.FAILED_CARD
    size = device.get("size_bytes")
    if type(size) is not int or size <= 0:
        return False, words.FAILED_CARD_SIZE_UNKNOWN
    if size > MAX_CARD_BYTES:
        return False, words.FAILED_CARD_TOO_BIG
    return True, words.CARD_IS_SAFE


def prepare(mount_dir, provider, key, node_name, timezone, checkin_url, label):
    """Write the setup file and the label marker, or raise SetupError."""
    if label not in LABELS:
        raise SetupError(words.FAILED_LABEL)
    good, message = check_key(provider, key)
    if not good:
        raise SetupError(message)
    settings = {
        "provider": provider,
        "node_name": node_name,
        "timezone": timezone,
        "checkin_url": checkin_url,
    }
    try:
        config.validated(settings)
        if label == "SPARE":
            settings["node_name"] = node_name + _SPARE_SUFFIX
            config.validated(settings)
    except config.ConfigError as error:
        # The name was fine until the ending was added, so it is too long.
        if settings["node_name"] != node_name:
            raise SetupError(words.FAILED_SPARE_NAME) from None
        raise SetupError(str(error)) from None
    # An empty name would otherwise mean the current folder.
    if not str(mount_dir):
        raise SetupError(words.FAILED_CARD_MISSING)
    folder = _under_root(mount_dir)
    # Never created: a missing folder means that the card is not there.
    if not folder.is_dir():
        raise SetupError(words.FAILED_CARD_MISSING)
    try:
        # Old markers go first and the new one comes last, so a card never
        # carries two labels or a label for settings it does not have.
        for old in LABELS:
            _marker(folder, old).unlink(missing_ok=True)
        _write(folder / _SETUP_FILE,
               json.dumps({**settings, "key": key.strip()}, indent=2) + "\n")
        _write(_marker(folder, label), words.card_marker(label) + "\n")
    except OSError:
        raise SetupError(words.FAILED_CARD_WRITE) from None


def steps():
    """Return what the person does, in order, with both outcomes of each."""
    return [
        Step(words.STEP_KEY, words.STEP_KEY_WORKED, words.FAILED_SETUP_KEY),
        Step(words.STEP_INSERT_MAIN, words.STEP_INSERT_WORKED,
             words.FAILED_CARD),
        Step(words.STEP_PREPARE_MAIN, words.STEP_PREPARE_MAIN_WORKED,
             words.FAILED_CARD_WRITE),
        Step(words.STEP_SWAP, words.STEP_INSERT_WORKED, words.FAILED_CARD),
        Step(words.STEP_PREPARE_SPARE, words.STEP_PREPARE_SPARE_WORKED,
             words.FAILED_CARD_WRITE),
        Step(words.STEP_FINISH, words.STEP_FINISH_WORKED,
             words.FAILED_CARD_REMOVE),
    ]


def _under_root(folder):
    """A folder already under the root is kept; any other is moved there."""
    folder = Path(os.path.abspath(folder))
    if folder.is_relative_to(os.path.abspath(paths.root())):
        return folder
    return paths.p(folder)


def _marker(folder, label):
    return folder / f"BURROW-{label}.txt"


def _write(target, text):
    """Swap in the new content in one step; no half file, no stray key."""
    handle, temp = tempfile.mkstemp(
        dir=target.parent, prefix=".burrow-", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(text)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temp, target)
    except BaseException:
        os.unlink(temp)
        raise
