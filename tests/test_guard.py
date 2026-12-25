"""Only burrow/vpn/ (and the tests) may name a VPN vendor."""
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
VENDOR_WORDS = ("tailscale", "nordvpn", "meshnet")
ALLOWED = (("burrow", "vpn"), ("tests",))


def test_no_vendor_names_outside_the_boundary():
    checked = []
    found = []
    for path in REPO.rglob("*.py"):
        parts = path.relative_to(REPO).parts
        if any(parts[:len(prefix)] == prefix for prefix in ALLOWED):
            continue
        checked.append("/".join(parts))
        text = path.read_text(encoding="utf-8", errors="replace").lower()
        found += [f"{checked[-1]}: {word}"
                  for word in VENDOR_WORDS if word in text]
    assert "burrow/config.py" in checked
    assert found == []
