"""One answer to "how is the node doing": a state, a problem code and words."""
from typing import NamedTuple

from burrow import config, paths, vpn, words

_MARKER = "var/lib/burrow/first-start.done"
_SETUP_SECONDS = 600


class Health(NamedTuple):
    state: str  # "starting", "working" or "problem"
    code: int  # 0, or the problem number
    words: str


_STARTING = Health("starting", 0, words.STARTING)
_SETUP_UNFINISHED = Health("problem", 1, words.FAILED_SETUP_UNFINISHED)
_NOT_SIGNED_IN = Health("problem", 2, words.FAILED_NOT_SIGNED_IN)
_NO_CONNECTION = Health("problem", 3, words.FAILED_NO_CONNECTION)
_EXIT_OFF = Health("problem", 4, words.FAILED_EXIT_OFF)
_WORKING = Health("working", 0, words.WORKING)


def read_uptime():
    """Seconds since the computer started.

    Infinity when it cannot be read, so an unfinished setup is reported as a
    problem and never as "starting" for ever.
    """
    try:
        text = paths.p("proc/uptime").read_text(encoding="ascii")
        return float(text.split()[0])
    except (OSError, ValueError, IndexError):
        return float("inf")


def evaluate(now, uptime=read_uptime):
    """Return the Health of the node; the first rule that fits wins.

    No rule depends on the time of day, so `now` does not change the answer.
    """
    if not paths.p(_MARKER).exists():
        return _STARTING if uptime() < _SETUP_SECONDS else _SETUP_UNFINISHED
    try:
        status = vpn.get(config.load()["provider"]).status()
    except Exception:
        # Whatever went wrong, the node must still be able to say something.
        return _NOT_SIGNED_IN
    if not status.joined:
        return _NOT_SIGNED_IN
    if not status.connected:
        return _NO_CONNECTION
    if not status.exit_on:
        return _EXIT_OFF
    return _WORKING
