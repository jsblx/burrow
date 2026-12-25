"""NordVPN Meshnet, driven through the `nordvpn` program.

The command lines and the output format are assumed from documentation, not
from a real capture. The program's own output is never put in an error or a
status, because it could repeat the setup token.
"""
import re
from dataclasses import dataclass, field

from burrow import words
from burrow.run import run
from burrow.vpn.base import Provider, VpnError, VpnStatus

_LOGIN = ("nordvpn", "login", "--token")  # then the token
_MESHNET_ON = ("nordvpn", "set", "meshnet", "on")
_MESHNET_OFF = ("nordvpn", "set", "meshnet", "off")
_LOGOUT = ("nordvpn", "logout")
_ACCOUNT = ("nordvpn", "account")
_PEER_LIST = ("nordvpn", "meshnet", "peer", "list")
_ROUTING_ALLOW = ("nordvpn", "meshnet", "peer", "routing", "allow")  # then peer
_ROUTING_DENY = ("nordvpn", "meshnet", "peer", "routing", "deny")  # then peer
_LOCAL_DENY = ("nordvpn", "meshnet", "peer", "local", "deny")  # then peer

# Assumed: a command asking for what is already so fails, saying one of these.
# Exact phrases, so that "token already used" is not taken for success.
_ALREADY_SO = {
    _LOGIN: ("already logged in",),
    _MESHNET_ON: ("already enabled",),
    _MESHNET_OFF: ("already disabled", "not enabled", "not logged in"),
    _LOGOUT: ("not logged in",),
    _ROUTING_ALLOW: ("already allowed",),
    _ROUTING_DENY: ("already denied",),
    _LOCAL_DENY: ("already denied",),
}

_SECTIONS = {
    "this device:": "device",
    "local peers:": "local",
    "external peers:": "external",
}


@dataclass
class _Listing:
    device: dict = field(default_factory=dict)
    peers: list = field(default_factory=list)  # local peers only


def _parse(text):
    """Read the peer list. Keys are lower case; unknown lines do no harm."""
    listing = _Listing()
    section = None
    for line in text.splitlines():
        line = line.strip()
        if line.lower() in _SECTIONS:
            section = _SECTIONS[line.lower()]
            continue
        key, colon, value = line.partition(":")
        key, value = key.strip().lower(), value.strip()
        if not colon:
            continue
        if section == "device":
            listing.device.setdefault(key, value)
        elif section == "local":
            if key == "hostname":
                listing.peers.append({})
            if listing.peers:
                listing.peers[-1].setdefault(key, value)
    return listing


def _call(argv):
    """Run the program; raise only when it gave no answer at all."""
    try:
        result = run(list(argv))
    except OSError:
        raise VpnError(words.FAILED_PROGRAM_MISSING) from None
    if result.code == 127:
        raise VpnError(words.FAILED_PROGRAM_MISSING)
    if result.code == 124:
        raise VpnError(words.FAILED_TOO_SLOW)
    return result


def _done(command, *args):
    """Run a change. True if it worked or was already so."""
    result = _call((*command, *args))
    said = (result.out + result.err).lower()
    return result.code == 0 or any(
        phrase in said for phrase in _ALREADY_SO[command])


def _joined():
    return _call(_ACCOUNT).code == 0


def _listing():
    result = _call(_PEER_LIST)
    return _parse(result.out) if result.code == 0 else _Listing()


def key_looks_right(text):
    """Shape only, assumed: 64 hexadecimal characters."""
    return re.fullmatch(r"[0-9a-fA-F]{64}", text) is not None


class NordvpnProvider(Provider):
    def join(self, token):
        if not isinstance(token, str) or not re.fullmatch(r"[!-~]+", token):
            raise VpnError(words.FAILED_SETUP_KEY)
        if not _done(_LOGIN, token):
            raise VpnError(words.FAILED_JOIN)
        if not _done(_MESHNET_ON):
            raise VpnError(words.FAILED_NETWORK_ON)

    def status(self):
        if not _joined():
            return VpnStatus(False, False, False, "", "",
                             words.NOT_SET_UP)
        listing = _listing()
        name = listing.device.get("hostname", "")
        connected = name != ""
        if not connected:
            detail = words.NO_CONNECTION
        elif not listing.peers:
            detail = words.NO_OTHER_DEVICES
        else:
            detail = ""
        return VpnStatus(
            joined=True,
            connected=connected,
            # With no peers "every peer" holds, but only if the list was read.
            exit_on=all(peer.get("allow routing", "").lower() == "enabled"
                        for peer in listing.peers)
            if listing.peers else connected,
            name=name,
            address=listing.device.get("ip", ""),
            detail=detail,
        )

    def set_exit(self, on):
        if not _joined():
            raise VpnError(words.FAILED_NOT_SET_UP)
        listing = _listing()
        if not listing.peers and not listing.device.get("hostname"):
            raise VpnError(words.FAILED_NO_CONNECTION)
        routing = _ROUTING_ALLOW if on else _ROUTING_DENY
        worked = True
        # One failure must not leave the other settings undone.
        for peer in listing.peers:
            for command in (routing, _LOCAL_DENY):
                try:
                    worked = _done(command, peer["hostname"]) and worked
                except VpnError:
                    worked = False
        if not worked:
            raise VpnError(words.FAILED_SWITCH_EVERY)

    def publish(self, port):
        if type(port) is not int or not 1 <= port <= 65535:
            raise VpnError(words.FAILED_SHARE)
        status = self.status()
        if not status.joined:
            raise VpnError(words.FAILED_NOT_SET_UP)
        if not status.connected:
            raise VpnError(words.FAILED_NO_CONNECTION)
        # No vendor feature is needed: linked devices reach the port by name.
        return f"http://{status.name}:{port}"

    def leave(self):
        # Sign out even if the first step fails or gives no answer.
        failed = False
        for command in (_MESHNET_OFF, _LOGOUT):
            try:
                failed = not _done(command) or failed
            except VpnError:
                failed = True
        if failed:
            raise VpnError(words.FAILED_LEAVE)
