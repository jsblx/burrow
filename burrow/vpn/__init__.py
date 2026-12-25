"""The VPN boundary. Only this package may name a VPN vendor."""
from burrow import words
from burrow.vpn.base import Provider, VpnError, VpnStatus

PROVIDERS = ("fake", "tailscale", "nordvpn")


def get(name):
    """Return a provider instance for a name from PROVIDERS."""
    if name == "fake":
        # Imported here so that reading PROVIDERS loads no provider.
        from burrow.vpn.fake import FakeProvider
        return FakeProvider()
    if name == "tailscale":
        from burrow.vpn.tailscale import TailscaleProvider
        return TailscaleProvider()
    if name == "nordvpn":
        from burrow.vpn.nordvpn import NordvpnProvider
        return NordvpnProvider()
    if name in PROVIDERS:
        raise VpnError(words.FAILED_CHOICE_NOT_READY)
    raise VpnError(words.FAILED_CHOICE_UNKNOWN)


def key_looks_right(name, text):
    """Say whether text has the shape of a setup key for a provider name.

    Works before the provider itself is ready. The key is not tried out.
    """
    if name == "fake":
        from burrow.vpn import fake as module
    elif name == "tailscale":
        from burrow.vpn import tailscale as module
    elif name == "nordvpn":
        from burrow.vpn import nordvpn as module
    else:
        raise VpnError(words.FAILED_CHOICE_UNKNOWN)
    return module.key_looks_right(text)
