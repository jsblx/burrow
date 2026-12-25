"""Tailscale, driven through its command-line program.

What the program prints is never repeated in an error: it can echo the setup
key, and it is not in plain words.
"""
import json
import re

from burrow import words
from burrow.run import run
from burrow.vpn.base import Provider, VpnError, VpnStatus

# Assumed from Tailscale's documentation, not yet checked against the real
# program. Each command line is written only here.
_JOIN = ("tailscale", "up", "--auth-key={key}", "--hostname={name}",
         "--advertise-tags=tag:homenode", "--advertise-exit-node")
_STATUS = ("tailscale", "status", "--json")
_SET_EXIT = ("tailscale", "set", "--advertise-exit-node={on}")
_PUBLISH = ("tailscale", "serve", "--bg", "{port}")
_LEAVE = ("tailscale", "logout")

# Joining waits for the network, which can be slow just after power-on.
_JOIN_TIMEOUT = 120


def _call(command, failed, timeout=30, **values):
    """Run a command line from above and return its output.

    `failed` is the VpnError message for an ordinary failure.
    """
    try:
        result = run([part.format(**values) for part in command],
                     timeout=timeout)
    except OSError:
        raise VpnError(failed) from None
    if result.code == 127:
        raise VpnError(words.FAILED_PROGRAM_MISSING)
    if result.code == 124:
        raise VpnError(words.FAILED_TOO_SLOW)
    if result.code != 0:
        raise VpnError(failed)
    return result.out


def key_looks_right(text):
    """Shape only, assumed. Whatever passes here is also accepted by join."""
    return re.fullmatch(r"tskey-auth-[!-~]+", text) is not None


class TailscaleProvider(Provider):
    def join(self, key):
        # Imported here: config imports this package for its provider list.
        from burrow import config

        # Visible ASCII only: anything else cannot be a key, and some of it
        # cannot be passed to a program at all.
        if not isinstance(key, str) or not re.fullmatch(r"[!-~]+", key):
            raise VpnError(words.FAILED_SETUP_KEY)
        try:
            name = config.load()["node_name"]
        except config.ConfigError as error:
            raise VpnError(str(error)) from None
        _call(_JOIN, words.FAILED_JOIN, timeout=_JOIN_TIMEOUT,
              key=key, name=name)

    def status(self):
        try:
            data = json.loads(_call(_STATUS, words.FAILED_STATUS))
        except (ValueError, RecursionError):
            data = None
        state = data.get("BackendState") if isinstance(data, dict) else None
        if not isinstance(state, str):
            raise VpnError(words.FAILED_STATUS)
        # Before the first join, Self and its fields can be null or absent.
        node = data.get("Self") or {}
        joined = state not in ("NeedsLogin", "NoState")
        connected = state == "Running" and node.get("Online") is True
        if not joined:
            detail = words.NOT_SET_UP
        else:
            detail = "" if connected else words.NO_CONNECTION
        return VpnStatus(
            joined=joined,
            connected=connected,
            exit_on=node.get("ExitNodeOption") is True,
            name=(node.get("DNSName") or "").removesuffix("."),
            address=(node.get("TailscaleIPs") or [""])[0],
            detail=detail,
        )

    def set_exit(self, on):
        _call(_SET_EXIT, words.FAILED_SWITCH, on="true" if on else "false")

    def publish(self, port):
        if type(port) is not int or not 1 <= port <= 65535:
            raise VpnError(words.FAILED_SHARE)
        # Asked first, so that nothing is shared without a URL to return.
        status = self.status()
        if not status.joined:
            raise VpnError(words.FAILED_NOT_SET_UP)
        if not status.name:
            raise VpnError(words.FAILED_SHARE)
        _call(_PUBLISH, words.FAILED_SHARE, port=port)
        return f"https://{status.name}"

    def leave(self):
        _call(_LEAVE, words.FAILED_LEAVE)
