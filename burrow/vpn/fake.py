"""A pretend VPN for tests and the stand-in harness.

State is kept in var/lib/burrow/fake-vpn.json, so it lasts between commands.
Setting "down": true in that file makes the node look disconnected.
The setup key is checked and never stored.
"""
import json
import os
import re
import tempfile

from burrow import paths, words
from burrow.vpn.base import Provider, VpnError, VpnStatus

_PATH = "var/lib/burrow/fake-vpn.json"
_ADDRESS = "100.64.0.1"


def _read():
    try:
        state = json.loads(paths.p(_PATH).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, RecursionError):
        state = None
    if not isinstance(state, dict):
        raise VpnError(words.FAILED_DETAILS_DAMAGED)
    return state


def _write(state):
    target = paths.p(_PATH)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        handle, temp = tempfile.mkstemp(
            dir=target.parent, prefix=".fake-vpn-", suffix=".tmp")
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as out:
                json.dump(state, out)
            os.replace(temp, target)
        except BaseException:
            os.unlink(temp)
            raise
    except OSError:
        raise VpnError(words.FAILED_DETAILS_SAVE) from None


def _joined_state():
    state = _read()
    if state.get("joined") is not True:
        raise VpnError(words.FAILED_NOT_SET_UP)
    return state


def key_looks_right(text):
    return re.fullmatch(r"fake-[!-~]+", text) is not None


class FakeProvider(Provider):
    def join(self, key):
        # Imported here: config imports this package for its provider list.
        from burrow import config

        if not isinstance(key, str) or not key.startswith("fake-"):
            raise VpnError(words.FAILED_SETUP_KEY)
        try:
            name = config.load()["node_name"]
        except config.ConfigError as error:
            raise VpnError(str(error)) from None
        state = _read()
        state.update(joined=True, name=name,
                     exit_on=state.get("exit_on") is True)
        _write(state)

    def status(self):
        state = _read()
        if state.get("joined") is not True:
            return VpnStatus(False, False, False, "", "", words.NOT_SET_UP)
        connected = state.get("down") is not True
        return VpnStatus(
            joined=True,
            connected=connected,
            exit_on=state.get("exit_on") is True,
            name=state.get("name", ""),
            address=_ADDRESS,
            detail="" if connected else words.NO_CONNECTION,
        )

    def set_exit(self, on):
        state = _joined_state()
        state["exit_on"] = bool(on)
        _write(state)

    def publish(self, port):
        state = _joined_state()
        if type(port) is not int or not 1 <= port <= 65535:
            raise VpnError(words.FAILED_SHARE)
        return f"http://{state.get('name', '')}.fake:{port}"

    def leave(self):
        state = _read()
        # "down" describes the pretend network, not this node's membership.
        _write({"down": True} if state.get("down") is True else {})
