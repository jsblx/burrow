import ipaddress
import re
import subprocess
import sys
from pathlib import Path

import pytest

from burrow import firewall

REPO = Path(__file__).resolve().parent.parent
GOLDEN = REPO / "tests" / "golden" / "firewall.nft"


def burrow(*args):
    return subprocess.run(
        [sys.executable, "-m", "burrow", *args],
        cwd=REPO, capture_output=True, text=True,
    )


def chain(name):
    """The lines of one chain, in order."""
    text = firewall.ruleset("eth0", "vpn0")
    body = re.search(rf"^\tchain {name} {{\n(.*?)^\t}}$", text, re.M | re.S)
    return [line.strip() for line in body[1].splitlines()]


def test_matches_golden_file():
    golden = GOLDEN.read_text(encoding="utf-8")
    assert firewall.ruleset("eth0", "vpn0") == golden
    assert firewall.ruleset("eth0", "vpn0") == golden


@pytest.mark.parametrize("private", [
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",
    "169.254.0.0/16", "100.64.0.0/10",
])
def test_private_ranges_are_dropped_before_any_allow(private):
    rules = chain("forward")
    drop = next(
        i for i, rule in enumerate(rules)
        if rule.startswith('iifname "vpn0" ip daddr {')
        and private in re.findall(r"[\d./]+", rule)
        and rule.endswith(" drop")
    )
    allows = [i for i, rule in enumerate(rules) if rule.endswith(" accept")]
    assert allows and drop < min(allows)


@pytest.mark.parametrize("name", ["input", "forward"])
def test_default_is_drop(name):
    assert chain(name)[0].endswith("policy drop;")


def test_home_side_rules_are_only_ssh_and_what_ipv6_needs():
    rules = [rule for rule in chain("input") if '"eth0"' in rule]
    assert rules == [
        'iifname "eth0" meta nfproto ipv4 tcp dport 22 accept',
        'iifname "eth0" ip6 saddr { fc00::/7, fe80::/10 } tcp dport 22 accept',
        'iifname "eth0" ip6 hoplimit 255 icmpv6 type '
        '{ nd-router-advert, nd-neighbor-solicit, nd-neighbor-advert } accept',
        'iifname "eth0" ip6 saddr fe80::/10 icmpv6 type mld-listener-query accept',
    ]


# The real nftables is not available in tests. This reads the printed rules and
# decides about one packet, top to bottom, as nftables would. It knows only the
# matches burrow uses and fails on any other, so a new rule cannot go unchecked.

ROUTER = "fe80::1"
ONE_VALUE = {
    'iifname': "iif", 'oifname': "oif", 'ct state': "ct",
    'meta nfproto': "family", 'tcp dport': "tcp_dport",
    'ip6 hoplimit': "hoplimit", 'icmpv6 type': "icmpv6",
}
ADDRESS = {
    'ip daddr': (4, "dst"), 'ip6 daddr': (6, "dst"),
    'ip6 saddr': (6, "src"), 'rt ip6 nexthop': (6, "nexthop"),
}
MATCH = re.compile(
    "(" + "|".join([*ONE_VALUE, *ADDRESS]) + r") (!= )?(\{ [^}]* \}|\S+) "
)


def rule_matches(rule, packet):
    """Whether every match in the rule (without its verdict) fits the packet."""
    rest = rule
    result = True
    while rest:
        match = MATCH.match(rest)
        assert match, f"the test does not know this rule: {rule}"
        rest = rest[match.end():]
        key, negated, raw = match.groups()
        values = [v.strip('" ') for v in raw.strip("{}").split(",")]
        if key in ADDRESS:
            version, field = ADDRESS[key]
            address = ipaddress.ip_address(packet[field])
            if address.version != version:
                result = False  # an IPv6 match never fits IPv4, even with !=
                continue
            fits = any(address in ipaddress.ip_network(v) for v in values)
        else:
            fits = str(packet.get(ONE_VALUE[key])) in values
        result = result and fits != bool(negated)
    return result


def verdict(chain_name, **packet):
    packet = {"ct": "new", **packet}
    version = ipaddress.ip_address(packet["dst"]).version
    packet["family"] = f"ipv{version}"
    for rule in chain(chain_name)[1:]:
        matches, _, action = rule.rpartition(" ")
        assert action in ("accept", "drop")
        if rule_matches(matches + " " if matches else "", packet):
            return action
    return "drop"


def from_vpn(dst, home="2001:db8:1:2::/64", **packet):
    """A VPN device sends to dst. As in Linux, the next hop of an address on
    the home network is the address itself; of anything else, the router."""
    address = ipaddress.ip_address(dst)
    if address.version == 4:
        nexthop = "192.168.1.1"
    else:
        nexthop = dst if address in ipaddress.ip_network(home) else ROUTER
    src = "100.64.0.9" if address.version == 4 else "fd7a:115c:a1e0::9"
    return verdict("forward", **{
        "iif": "vpn0", "oif": "eth0", "src": src, "dst": dst,
        "nexthop": nexthop, **packet,
    })


@pytest.mark.parametrize("dst", ["93.184.215.14", "2606:4700::1111"])
def test_vpn_reaches_the_internet_over_both(dst):
    assert from_vpn(dst) == "accept"
    assert from_vpn(dst, ct="established") == "accept"


@pytest.mark.parametrize("state", ["new", "established", "related"])
@pytest.mark.parametrize("dst", [
    "10.1.2.3", "172.16.0.1", "172.31.255.255", "192.168.1.20",
    "169.254.1.1", "100.64.0.1", "100.127.255.255",
    "fc00::1", "fd12:3456::20", "fdff:ffff::1",  # unique local
    "fd7a:115c:a1e0::5",                         # the VPN's own range
    "fe80::20", "febf::1",                       # link local
    "ff02::1", "ff05::2", "ff0e::1",             # multicast
])
def test_vpn_never_reaches_private_addresses(dst, state):
    assert from_vpn(dst, ct=state) == "drop"


@pytest.mark.parametrize("dst", [
    "::1", "::ffff:192.168.1.20", "64:ff9b::c0a8:114", "fec0::1",
])
def test_vpn_opens_only_global_ipv6_addresses(dst):
    assert from_vpn(dst) == "drop"


@pytest.mark.parametrize("state", ["new", "established"])
def test_home_ipv6_prefix_stays_blocked_when_it_changes(state):
    before, after = "2001:db8:1:2::/64", "2a02:8000:77:1::/64"
    old_device, new_device = "2001:db8:1:2::20", "2a02:8000:77:1::20"
    assert from_vpn(old_device, home=before, ct=state) == "drop"
    # The same rules, not loaded again, after the provider gave a new prefix.
    assert from_vpn(new_device, home=after, ct=state) == "drop"
    # The old prefix is then someone else's, reached through the router.
    assert from_vpn(old_device, home=after, ct=state) == "accept"


@pytest.mark.parametrize("dst", ["93.184.215.14", "2606:4700::1111"])
def test_vpn_traffic_leaves_only_by_the_home_connection(dst):
    for other in ("wlan0", "vpn0", "tun9"):
        assert from_vpn(dst, oif=other) == "drop"


@pytest.mark.parametrize("src,dst", [
    ("192.168.1.20", "100.64.0.9"),
    ("2001:db8:1:2::20", "fd7a:115c:a1e0::9"),
])
def test_home_side_cannot_open_connections_to_vpn_devices(src, dst):
    packet = dict(iif="eth0", oif="vpn0", src=src, dst=dst, nexthop=dst)
    assert verdict("forward", **packet) == "drop"
    assert verdict("forward", ct="established", **packet) == "accept"
    # Errors such as "packet too big", which IPv6 cannot do without.
    assert verdict("forward", ct="related", **packet) == "accept"


def to_node(src, **packet):
    dst = "192.168.1.5" if "." in src else "2001:db8:1:2::5"
    return verdict("input", iif="eth0", src=src, dst=dst, **packet)


@pytest.mark.parametrize("src", ["192.168.1.20", "fe80::20", "fd12::20"])
def test_home_side_may_open_ssh_and_no_other_port(src):
    assert to_node(src, tcp_dport=22) == "accept"
    for port in (21, 80, 443):
        assert to_node(src, tcp_dport=port) == "drop"
    assert to_node(src) == "drop"


def test_ssh_is_not_open_to_the_ipv6_internet():
    assert to_node("2606:4700::1111", tcp_dport=22) == "drop"


@pytest.mark.parametrize("kind", [
    "nd-router-advert", "nd-neighbor-solicit", "nd-neighbor-advert",
])
def test_neighbour_discovery_is_let_in_only_from_the_same_cable(kind):
    # Untracked is what Linux calls these. A router lowers the hop limit, so
    # 255 proves that the message was not sent from further away.
    assert to_node("fe80::1", ct="untracked", icmpv6=kind, hoplimit=255) == "accept"
    assert to_node("fe80::1", ct="untracked", icmpv6=kind, hoplimit=254) == "drop"


def test_other_icmpv6():
    query = dict(ct="untracked", icmpv6="mld-listener-query", hoplimit=1)
    assert to_node("fe80::1", **query) == "accept"
    assert to_node("2606:4700::1111", **query) == "drop"
    assert to_node("fe80::1", icmpv6="packet-too-big", ct="related") == "accept"
    for kind in ("echo-request", "nd-redirect"):
        assert to_node("fe80::1", icmpv6=kind, hoplimit=255) == "drop"


def test_masquerade_covers_both_families():
    assert "table inet burrow {" in firewall.ruleset("eth0", "vpn0")
    assert chain("postrouting")[1:] == ['oifname "eth0" masquerade']


@pytest.mark.parametrize("name", ["eth0", "wg-home_1", "A", "-x"])
def test_good_names(name):
    assert f'iifname "{name}" meta nfproto ipv4 tcp' in firewall.ruleset(
        name, "vpn0")
    assert f'iifname "{name}" accept' in firewall.ruleset("lan0", name)


@pytest.mark.parametrize("bad", [
    "", "eth 0", "eth0\n", 'eth0" accept', "eth0;", "eth*", "eth0.1",
    "{lan}", "\u00e9th0", "eth\u0661", None, 5,
])
def test_bad_name_is_rejected(bad):
    with pytest.raises(firewall.FirewallError, match="lan connection name"):
        firewall.ruleset(bad, "vpn0")
    with pytest.raises(firewall.FirewallError, match="vpn connection name"):
        firewall.ruleset("eth0", bad)


def test_same_name_twice_is_rejected():
    with pytest.raises(firewall.FirewallError, match="different"):
        firewall.ruleset("eth0", "eth0")


@pytest.mark.parametrize("args", [
    ("--lan", "eth0", "--vpn", "vpn0"),
    ("--vpn", "vpn0", "--lan", "eth0"),
])
def test_command_prints_the_rules(args):
    result = burrow("firewall", *args)
    assert (result.returncode, result.stderr) == (0, "")
    assert result.stdout == GOLDEN.read_text(encoding="utf-8")


def test_command_rejects_bad_name():
    result = burrow("firewall", "--lan", "eth0;", "--vpn", "vpn0")
    assert (result.returncode, result.stdout) == (2, "")
    assert "lan connection name" in result.stderr
    assert len(result.stderr.splitlines()) == 1


@pytest.mark.parametrize("args", [
    (),
    ("--lan", "eth0"),
    ("--lan", "eth0", "--vpn"),
    ("--lan", "eth0", "--lan", "eth1"),
    ("--lan", "eth0", "--vpn", "vpn0", "extra"),
    ("--lan", "eth0", "--other", "vpn0"),
])
def test_command_usage(args):
    result = burrow("firewall", *args)
    assert (result.returncode, result.stdout) == (2, "")
    assert result.stderr.startswith("usage:")
    assert len(result.stderr.splitlines()) == 1
