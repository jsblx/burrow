"""Restart the node when it has had no connection for a long time."""
import json
import math
import os
import tempfile

from burrow import paths
from burrow.health import read_uptime
from burrow.run import run

_RECORD = "var/lib/burrow/restart.json"
_NO_CONNECTION = 3
_PROBLEM_SECONDS = 1800
_BETWEEN_SECONDS = 86400


def reboot():
    """Restart the computer. Tests replace this."""
    return run(["systemctl", "reboot"])


def check(health, now):
    """Decide, and restart the computer if that is the answer."""
    answer = decide(health, now)
    if answer == "restart":
        reboot()
    return answer


def decide(health, now):
    """Return "restart" or "wait" for this Health at time `now` (seconds).

    "restart" is noted as done before it is returned: the computer may be gone
    before anything can be written afterwards. If the note cannot be saved the
    answer is "wait", as nothing would stop the next restart.
    """
    since, restarted, damaged = _load()
    old = (since, restarted)
    if damaged:
        # A restart may have just happened, so allow none for a day.
        restarted = now
    answer = "wait"
    if health.state != "problem" or health.code != _NO_CONNECTION:
        since = None
    elif since is None or since > now or since < now - read_uptime():
        # Not seen before, the clock went back, or the computer was off or
        # restarting since then: it has not been a problem all that time.
        since = now
    elif (now - since >= _PROBLEM_SECONDS
          and (restarted is None or now - restarted >= _BETWEEN_SECONDS)):
        since, restarted, answer = None, now, "restart"
    # Written only on a change, to spare the card.
    if damaged or (since, restarted) != old:
        try:
            _save(since, restarted)
        except OSError:
            return "wait"
    return answer


def _is_time(value):
    return value is None or (
        type(value) in (int, float) and math.isfinite(value))


def _load():
    """Return (problem first seen, last restart, record is damaged)."""
    try:
        data = json.loads(paths.p(_RECORD).read_text(encoding="utf-8"))
        since, restarted = data["problem_since"], data["restarted"]
    except FileNotFoundError:
        return None, None, False
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return None, None, True
    if not (_is_time(since) and _is_time(restarted)):
        return None, None, True
    return since, restarted, False


def _save(since, restarted):
    """Replace the record in one step, so a power cut leaves no half file."""
    target = paths.p(_RECORD)
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(
        dir=target.parent, prefix=".restart-", suffix=".tmp"
    )
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump({"problem_since": since, "restarted": restarted}, out)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temp, target)
    except BaseException:
        os.unlink(temp)
        raise
