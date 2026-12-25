"""Build the node's firewall rules as nftables text. Nothing is applied here."""
import re

from burrow import words

# Home and other private networks that VPN devices must never reach.
PRIVATE_RANGES = (
    "10.0.0.0/8",
    "172.16.0.0/12",
    "192.168.0.0/16",
    "169.254.0.0/16",
    "100.64.0.0/10",
)
PRIVATE_RANGES_IPV6 = (
    "fc00::/7",   # unique local; includes the VPN's own addresses
    "fe80::/10",  # link local
    "ff00::/8",   # multicast
)

# "table" then "delete table" replaces an earlier copy of our own table in the
# same step, and works on first load too. Other programs' tables are left alone.
#
# The drops are the first forward rules, so they also cut connections that were
# already open.
#
# Home devices can also have public IPv6 addresses, from a prefix that the
# internet provider changes now and then, so it cannot be listed here. The next
# hop tells them apart: a device on the home network is reached directly, so its
# next hop is its own address; the internet is reached through the router, whose
# next hop is always link local (fe80::/10) when the router announces itself.
# The kernel looks this up for every packet, so a new prefix needs no reload.
# A gateway set by hand to a public address gives no IPv6, never an open home.
#
# Home IPv6 has no address translation in front of it, so SSH over IPv6 is only
# taken from local addresses, not from the internet. Neighbour discovery must
# have hop limit 255, which proves that it was sent on the same cable. Errors
# such as "packet too big" come in as "related".
_TEMPLATE = """\
table inet burrow
delete table inet burrow

table inet burrow {{
	chain input {{
		type filter hook input priority filter; policy drop;
		iifname "lo" accept
		ct state established,related accept
		iifname "{vpn}" accept
		iifname "{lan}" meta nfproto ipv4 tcp dport 22 accept
		iifname "{lan}" ip6 saddr {{ fc00::/7, fe80::/10 }} tcp dport 22 accept
		iifname "{lan}" ip6 hoplimit 255 icmpv6 type {{ nd-router-advert, nd-neighbor-solicit, nd-neighbor-advert }} accept
		iifname "{lan}" ip6 saddr fe80::/10 icmpv6 type mld-listener-query accept
	}}

	chain forward {{
		type filter hook forward priority filter; policy drop;
		iifname "{vpn}" ip daddr {{ {private} }} drop
		iifname "{vpn}" ip6 daddr {{ {private_ipv6} }} drop
		iifname "{vpn}" meta nfproto ipv6 rt ip6 nexthop != fe80::/10 drop
		ct state established,related accept
		iifname "{vpn}" oifname "{lan}" meta nfproto ipv4 accept
		iifname "{vpn}" oifname "{lan}" ip6 daddr 2000::/3 accept
	}}

	chain postrouting {{
		type nat hook postrouting priority srcnat; policy accept;
		oifname "{lan}" masquerade
	}}
}}
"""


class FirewallError(ValueError):
    """The network connection names cannot be used."""


def _check_name(which, name):
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        raise FirewallError(words.failed_connection_name(which))


def ruleset(lan_if, vpn_if):
    """Return the nftables text, or raise FirewallError on a bad name."""
    _check_name("lan", lan_if)
    _check_name("vpn", vpn_if)
    if lan_if == vpn_if:
        # Otherwise "allow everything from the VPN" would open the home side.
        raise FirewallError(words.FAILED_SAME_CONNECTION)
    return _TEMPLATE.format(
        lan=lan_if,
        vpn=vpn_if,
        private=", ".join(PRIVATE_RANGES),
        private_ipv6=", ".join(PRIVATE_RANGES_IPV6),
    )
