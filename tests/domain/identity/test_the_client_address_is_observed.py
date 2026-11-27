"""Which address a request came from, and whether a deployment accepts it.

Regression shape for SC19: a forwarding header believed from any peer lets a client write its own
address, and an allow-list read from the peer behind a proxy sees the proxy for everyone.
"""

from __future__ import annotations

import pytest

from src.domain.identity.client_networks import ClientNetworkInvalid, ClientNetworks

_OFFICE_AND_VPN = ("10.20.0.0/16", "192.168.7.0/24", "fd00:7::/64")


def _networks(*, proxies: tuple[str, ...] = ()) -> ClientNetworks:
    return ClientNetworks.of(accepted=_OFFICE_AND_VPN, proxies=proxies)


def test_without_a_declared_proxy_the_peer_is_the_client_whatever_a_header_says() -> None:
    networks = _networks()

    assert networks.client_address("203.0.113.9", "10.20.1.1") == "203.0.113.9"
    assert not networks.admits(networks.client_address("203.0.113.9", "10.20.1.1"))


def test_a_declared_proxy_is_believed() -> None:
    networks = _networks(proxies=("172.18.0.2",))

    assert networks.client_address("172.18.0.2", "10.20.1.1") == "10.20.1.1"


def test_only_the_hop_the_proxy_itself_added_is_believed() -> None:
    """A client can prepend anything; the proxy appends what it saw."""
    networks = _networks(proxies=("172.18.0.2",))

    assert networks.client_address("172.18.0.2", "10.20.1.1, 203.0.113.9") == "203.0.113.9"


def test_a_chain_of_declared_proxies_is_walked_from_the_near_end() -> None:
    networks = _networks(proxies=("172.18.0.0/24",))

    assert networks.client_address("172.18.0.2", "10.20.1.1, 172.18.0.3") == "10.20.1.1"


def test_a_proxy_reporting_nothing_readable_names_no_client() -> None:
    networks = _networks(proxies=("172.18.0.2",))

    assert networks.client_address("172.18.0.2", "unknown") is None
    assert not networks.admits(None)


@pytest.mark.parametrize("address", ["10.20.0.1", "10.20.255.254", "192.168.7.40", "fd00:7::12", "::ffff:10.20.3.4"])
def test_the_office_and_the_vpn_ranges_are_both_accepted(address: str) -> None:
    assert _networks().admits(address)


@pytest.mark.parametrize("address", ["10.21.0.1", "192.168.8.1", "203.0.113.9", "fd00:8::1", "", "not-an-address"])
def test_any_other_address_is_refused(address: str) -> None:
    assert not _networks().admits(address)


def test_no_configured_range_accepts_every_address() -> None:
    assert ClientNetworks.of(accepted=(), proxies=()).admits("203.0.113.9")


def test_a_range_that_is_not_one_is_refused_at_configuration() -> None:
    with pytest.raises(ClientNetworkInvalid):
        ClientNetworks.of(accepted=("10.20.0.0/33",), proxies=())
