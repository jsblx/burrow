"""The board's green light shows how the node is doing."""
import os
import time

from burrow import health, paths

_LED = "sys/class/leds/ACT"
# Trigger files already set to "none" by this process.
_taken_over = set()


def pattern(state):
    """Return one cycle of the light for a Health, as (on, seconds) steps."""
    if state.state == "starting":
        return [(True, 1.0), (False, 1.0)]
    if state.state == "working":
        return [(True, 2.0)]
    return [(True, 0.2), (False, 0.2)] * state.code + [(False, 1.5)]


def _write(path, text):
    """Write to a file that is already there; do nothing if it is not."""
    try:
        # No O_CREAT: a board without this light must not gain a plain file.
        handle = os.open(path, os.O_WRONLY | os.O_TRUNC)
    except FileNotFoundError:
        return False
    with os.fdopen(handle, "w", encoding="ascii") as stream:
        stream.write(text)
    return True


def apply(step):
    """Switch the light as the step says; the caller does the waiting."""
    trigger = paths.p(_LED, "trigger")
    # Until "none" is written, the system blinks the light for its own reasons.
    if trigger not in _taken_over and _write(trigger, "none"):
        _taken_over.add(trigger)
    _write(paths.p(_LED, "brightness"), "1" if step[0] else "0")


def play(cycles, sleep=time.sleep):
    """Play whole cycles, asking about the node's health before each one."""
    for _ in range(cycles):
        for step in pattern(health.evaluate(time.time())):
            apply(step)
            sleep(step[1])
