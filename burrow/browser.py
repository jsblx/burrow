"""The remote browser: started on demand, for the owner's devices only.

Each start is a new session with an empty profile. session.json holds only a
salted hash of the password, in the form
pbkdf2_sha256$<rounds>$<salt, hex>$<hash, hex>.
"""
import contextlib
import fcntl
import hashlib
import json
import os
import secrets
import shlex
import shutil
import string
import tempfile
import time

from burrow import config, paths, vpn, words
from burrow.run import run

PORT = 6080
IDLE_SECONDS = 1800

_PROFILE = "var/lib/burrow/browser/profile"
_SESSION = "var/lib/burrow/browser/session.json"
_LOCK = "var/lib/burrow/browser.lock"
_COMMANDS = "etc/burrow/browser.env"
# The part of the remote browser -> its line in browser.env.
PARTS = {"browser": "BROWSER_COMMAND", "viewer": "VIEWER_COMMAND"}
_UNITS = ("burrow-browser.service", "burrow-viewer.service")
_ALPHABET = string.ascii_letters + string.digits
_PASSWORD_LENGTH = 20
_HASH_ROUNDS = 200_000


class BrowserError(Exception):
    """The remote browser could not do it. The message is from burrow.words."""


def start(requester):
    """Start a new session and return (url, password).

    Also raises ConfigError and VpnError. A failed start leaves nothing running.
    """
    cfg = config.load()
    if not requester or requester not in cfg["owner_devices"]:
        raise BrowserError(words.FAILED_BROWSER_NOT_OWNER)
    provider = vpn.get(cfg["provider"])
    with _locked(words.FAILED_BROWSER_START):
        # A running session, or what a power cut left of one. The browser must
        # not be running while its profile is replaced.
        if paths.p(_SESSION).exists() or paths.p(_PROFILE).exists():
            _stop()
        try:
            return _start(provider)
        except BaseException as error:
            # If this fails too, session.json stays and reap tries again.
            with contextlib.suppress(BrowserError):
                _stop()
            if isinstance(error, OSError):
                raise BrowserError(words.FAILED_BROWSER_START) from None
            raise


def touch():
    """Note that the session is in use now. Without a session, do nothing."""
    with _locked(words.FAILED_BROWSER_SAVE):
        session = _read()
        if session:
            session["last_seen"] = time.time()
            try:
                _write(session)
            except OSError:
                raise BrowserError(words.FAILED_BROWSER_SAVE) from None


def reap(now):
    """Stop the session if it was last seen 30 minutes or more before now.

    `now` is in seconds, as from time.time().
    """
    with _locked(words.FAILED_BROWSER_STOP):
        session = _read()
        if session is None:
            return
        # A damaged file cannot say when it was last seen, so stop to be safe.
        if not session or now - session["last_seen"] >= IDLE_SECONDS:
            _stop()


def stop():
    """Stop the browser and delete everything the session left."""
    with _locked(words.FAILED_BROWSER_STOP):
        _stop()


def command(part):
    """Return the argv that browser.env gives for a part from PARTS.

    A line is NAME=command; quotes group words, as in a shell, but no shell
    runs it. Raises BrowserError if there is no command or no such program.
    """
    try:
        lines = paths.p(_COMMANDS).read_text(encoding="utf-8").splitlines()
        found = {}
        for line in lines:
            name, equals, value = line.strip().partition("=")
            if equals:
                found[name] = value
        argv = shlex.split(found.get(PARTS[part], ""))
    except (OSError, ValueError):
        argv = []
    if not argv or shutil.which(argv[0]) is None:
        raise BrowserError(words.FAILED_BROWSER_COMMAND)
    return argv


def _start(provider):
    profile = paths.p(_PROFILE)
    profile.parent.mkdir(parents=True, exist_ok=True)
    profile.mkdir(mode=0o700)
    password = "".join(
        secrets.choice(_ALPHABET) for _ in range(_PASSWORD_LENGTH))
    now = time.time()
    _write({"started": now, "last_seen": now, "port": PORT,
            "password_hash": _hash(password)})
    _systemctl("start", words.FAILED_BROWSER_START)
    return provider.publish(PORT), password


def _stop():
    _systemctl("stop", words.FAILED_BROWSER_STOP)
    try:
        if paths.p(_PROFILE).exists():
            shutil.rmtree(paths.p(_PROFILE))
        # Last, so that reap tries again if anything above failed.
        paths.p(_SESSION).unlink(missing_ok=True)
    except OSError:
        raise BrowserError(words.FAILED_BROWSER_STOP) from None


def _systemctl(verb, failed):
    try:
        code = run(["systemctl", verb, *_UNITS]).code
    except OSError:
        code = None
    if code != 0:
        raise BrowserError(failed)


def _hash(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("ascii"), salt, _HASH_ROUNDS)
    return f"pbkdf2_sha256${_HASH_ROUNDS}${salt.hex()}${digest.hex()}"


def _read():
    """Return the session, None if there is none, or {} if it is damaged."""
    try:
        session = json.loads(paths.p(_SESSION).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError, RecursionError):
        return {}
    if (not isinstance(session, dict)
            or type(session.get("last_seen")) not in (int, float)):
        return {}
    return session


def _write(session):
    """Replace session.json in one step, readable by its owner only."""
    target = paths.p(_SESSION)
    handle, temp = tempfile.mkstemp(
        dir=target.parent, prefix=".session-", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump(session, out)
        os.replace(temp, target)
    except BaseException:
        os.unlink(temp)
        raise


@contextlib.contextmanager
def _locked(failed):
    """One at a time: a page, the viewer and a timer may all call in here."""
    path = paths.p(_LOCK)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        lock = open(path, "w", encoding="utf-8")
    except OSError:
        raise BrowserError(failed) from None
    with lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield
