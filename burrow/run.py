"""The one place burrow starts external programs, so tests can fake them."""
import subprocess
from typing import NamedTuple


class Result(NamedTuple):
    code: int
    out: str
    err: str


def run(argv, input=None, timeout=30, capture=True):
    """Run argv without a shell. 127: program missing. 124: timed out.

    With capture=False the program writes where burrow does and out and err
    come back empty: for one that runs for long, so its output is not held.
    """
    try:
        done = subprocess.run(
            argv,
            # Never None: the program must not wait on burrow's own stdin.
            input="" if input is None else input,
            timeout=timeout, capture_output=capture,
            encoding="utf-8", errors="replace",
        )
    except FileNotFoundError:
        return Result(127, "", f"{argv[0]}: not found\n")
    except subprocess.TimeoutExpired:
        return Result(124, "", f"{argv[0]}: timed out after {timeout} s\n")
    return Result(done.returncode, done.stdout or "", done.stderr or "")
