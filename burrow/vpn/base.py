"""What every VPN provider offers: join, status, set_exit, publish, leave."""
from abc import ABC, abstractmethod
from dataclasses import dataclass


class VpnError(Exception):
    """A VPN action failed. The message is plain words a person can read."""


@dataclass
class VpnStatus:
    joined: bool
    connected: bool
    exit_on: bool
    name: str
    address: str
    detail: str


class Provider(ABC):
    """Every method raises VpnError when it cannot do its job."""

    @abstractmethod
    def join(self, key) -> None:
        """Add this node to the private network using a setup key."""

    @abstractmethod
    def status(self) -> VpnStatus:
        """Say how things are now."""

    @abstractmethod
    def set_exit(self, on: bool) -> None:
        """Offer this node as the exit for other devices, or stop."""

    @abstractmethod
    def publish(self, port: int) -> str:
        """Share a local port and return the URL owners open."""

    @abstractmethod
    def leave(self) -> None:
        """Remove this node from the private network."""
