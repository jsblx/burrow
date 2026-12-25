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
