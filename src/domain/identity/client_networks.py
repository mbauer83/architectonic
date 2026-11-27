"""Which client addresses a deployment accepts logins and tokens from, and which address a request has.

The address is observed, never assumed. It is the peer the connection came from — unless that peer is a
proxy the deployment declared, in which case it is what that proxy reports: the last address in its
forwarding header that is not itself a declared proxy. A header from any other peer is ignored, because
whoever sends a request can write anything into it.
"""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass

_Network = ipaddress.IPv4Network | ipaddress.IPv6Network
_Address = ipaddress.IPv4Address | ipaddress.IPv6Address


class ClientNetworkInvalid(ValueError):
    """A configured range that is not an address or a CIDR network."""


def _networks(ranges: tuple[str, ...]) -> tuple[_Network, ...]:
    try:
        return tuple(ipaddress.ip_network(item, strict=False) for item in ranges)
    except ValueError as exc:
        raise ClientNetworkInvalid(f"Not an address range: {exc}") from exc


def _address(text: str) -> _Address | None:
    try:
        address = ipaddress.ip_address(text.strip().strip("[]"))
    except ValueError:
        return None
    mapped = address.ipv4_mapped if isinstance(address, ipaddress.IPv6Address) else None
    return mapped or address


def _within(address: _Address, networks: tuple[_Network, ...]) -> bool:
    return any(address.version == network.version and address in network for network in networks)


@dataclass(frozen=True, slots=True)
class ClientNetworks:
    """The declared proxies and the accepted client ranges of one deployment."""

    accepted: tuple[_Network, ...]
    proxies: tuple[_Network, ...]

    @classmethod
    def of(cls, *, accepted: tuple[str, ...], proxies: tuple[str, ...]) -> ClientNetworks:
        return cls(accepted=_networks(accepted), proxies=_networks(proxies))

    def client_address(self, peer: str | None, forwarded: str | None) -> str | None:
        """The address the request came from, or None when the connection names none that can be read."""
        observed = _address(peer) if peer else None
        if observed is None:
            return None
        if forwarded and _within(observed, self.proxies):
            for hop in reversed(forwarded.split(",")):
                reported = _address(hop)
                if reported is None:
                    return None
                if not _within(reported, self.proxies):
                    return str(reported)
        return str(observed)

    def admits(self, client_address: str | None) -> bool:
        """Whether a login or a token from `client_address` is accepted. No configured range accepts all."""
        if not self.accepted:
            return True
        address = _address(client_address) if client_address else None
        return address is not None and _within(address, self.accepted)
