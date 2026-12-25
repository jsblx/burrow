"""Tailscale, driven through its command-line program.

What the program prints is never repeated in an error: it can echo the setup
key, and it is not in plain words.
"""
import json
import re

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

_NOT_JOINED = "Home internet is not set up yet. Run first-time setup."
_NO_CONNECTION = "No connection. Check the network cable and the router."
_BAD_KEY = "The setup key was not accepted. Make a new key and try again."
_BAD_STATUS = ("The connection could not be checked. "
               "Restart the device and try again.")
_NOT_SHARED = ("The page could not be shared. "
               "Restart the device and try again.")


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
        raise VpnError("A program that Home internet needs is missing. "
                       "Set up this device again.")
    if result.code == 124:
        raise VpnError("This took too long. Check the network cable and the "
                       "router, then try again.")
    if result.code != 0:
        raise VpnError(failed)
    return result.out


class TailscaleProvider(Provider):
    def join(self, key):
        # Imported here: config imports this package for its provider list.
        from burrow import config

        # Visible ASCII only: anything else cannot be a key, and some of it
        # cannot be passed to a program at all.
        if not isinstance(key, str) or not re.fullmatch(r"[!-~]+", key):
            raise VpnError(_BAD_KEY)
        try:
            name = config.load()["node_name"]
        except config.ConfigError as error:
            raise VpnError(str(error)) from None
        _call(_JOIN, "This device could not join. Check the network cable and "
              "the router. If they are fine, make a new setup key and try "
              "again.", timeout=_JOIN_TIMEOUT, key=key, name=name)

    def status(self):
        try:
            data = json.loads(_call(_STATUS, _BAD_STATUS))
        except (ValueError, RecursionError):
            data = None
        state = data.get("BackendState") if isinstance(data, dict) else None
        if not isinstance(state, str):
            raise VpnError(_BAD_STATUS)
        # Before the first join, Self and its fields can be null or absent.
        node = data.get("Self") or {}
        joined = state not in ("NeedsLogin", "NoState")
        connected = state == "Running" and node.get("Online") is True
        if not joined:
            detail = _NOT_JOINED
        else:
            detail = "" if connected else _NO_CONNECTION
        return VpnStatus(
            joined=joined,
            connected=connected,
            exit_on=node.get("ExitNodeOption") is True,
            name=(node.get("DNSName") or "").removesuffix("."),
            address=(node.get("TailscaleIPs") or [""])[0],
            detail=detail,
        )

    def set_exit(self, on):
        _call(_SET_EXIT, "Home internet could not be turned on or off. "
              "Restart the device and try again.",
              on="true" if on else "false")

    def publish(self, port):
        if type(port) is not int or not 1 <= port <= 65535:
            raise VpnError(_NOT_SHARED)
        # Asked first, so that nothing is shared without a URL to return.
        status = self.status()
        if not status.joined:
            raise VpnError(_NOT_JOINED)
        if not status.name:
            raise VpnError(_NOT_SHARED)
        _call(_PUBLISH, _NOT_SHARED, port=port)
        return f"https://{status.name}"

    def leave(self):
        _call(_LEAVE, "This device could not be removed. Check the network "
              "cable and the router, then try again.")
