"""The VPN boundary. Only this package may name a VPN vendor."""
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
    if name in PROVIDERS:
        raise VpnError("This VPN choice is not ready yet. "
                       "Choose another one in the settings.")
    raise VpnError("The settings name a VPN choice that does not exist. "
                   "Choose another one in the settings.")
