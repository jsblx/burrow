import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from burrow import config, vpn

REPO = Path(__file__).resolve().parent.parent
SETTINGS = {
    "provider": "fake",
    "node_name": "home-1",
    "timezone": "Europe/Helsinki",
    "checkin_url": "",
}


@pytest.fixture(autouse=True)
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("BURROW_ROOT", str(tmp_path))
    config.save(SETTINGS)
    return tmp_path


def state_file(root):
    return root / "var" / "lib" / "burrow" / "fake-vpn.json"


def set_down(root, down):
    state = json.loads(state_file(root).read_text(encoding="utf-8"))
    state["down"] = down
    state_file(root).write_text(json.dumps(state), encoding="utf-8")


def cli(*args):
    return subprocess.run(
        [sys.executable, "-m", "burrow", "vpn", *args],
        cwd=REPO, capture_output=True, text=True,
    )


def assert_not_joined(status):
    assert (status.joined, status.connected, status.exit_on) == (
        False, False, False)
    assert (status.name, status.address) == ("", "")


def test_full_lifecycle(root):
    provider = vpn.get("fake")
    assert isinstance(provider, vpn.Provider)
    assert_not_joined(provider.status())

    provider.join("fake-secret")
    status = vpn.get("fake").status()
    assert (status.joined, status.connected, status.exit_on) == (
        True, True, False)
    assert status.name == "home-1"
    assert status.address
    assert "fake-secret" not in state_file(root).read_text(encoding="utf-8")

    provider.set_exit(True)
    assert vpn.get("fake").status().exit_on
    provider.join("fake-secret")
    assert provider.status().exit_on
    assert provider.publish(8080) == "http://home-1.fake:8080"

    set_down(root, True)
    status = provider.status()
    assert (status.joined, status.connected) == (True, False)
    assert status.detail
    set_down(root, False)
    assert provider.status().connected

    provider.set_exit(False)
    assert not provider.status().exit_on
    provider.leave()
    assert_not_joined(provider.status())
    provider.leave()


@pytest.mark.parametrize("key", ["", "fake", "FAKE-x", "real-key", None])
def test_join_rejects_key(root, key):
    with pytest.raises(vpn.VpnError) as error:
        vpn.get("fake").join(key)
    if key:
        assert key not in str(error.value)
    assert not state_file(root).exists()


@pytest.mark.parametrize("action", [
    lambda p: p.set_exit(True),
    lambda p: p.publish(80),
])
def test_needs_join_first(action):
    with pytest.raises(vpn.VpnError, match="not set up"):
        action(vpn.get("fake"))


@pytest.mark.parametrize("port", [0, 65536, "80", True])
def test_publish_rejects_bad_port(port):
    provider = vpn.get("fake")
    provider.join("fake-k")
    with pytest.raises(vpn.VpnError):
        provider.publish(port)


@pytest.mark.parametrize("content", [b"{broken", b"[]", b"\xff"])
def test_damaged_state_raises_vpn_error(root, content):
    state_file(root).parent.mkdir(parents=True)
    state_file(root).write_bytes(content)
    with pytest.raises(vpn.VpnError, match="damaged"):
        vpn.get("fake").status()


def test_unwritable_state_raises_vpn_error(root):
    (root / "var").write_text("in the way", encoding="utf-8")
    with pytest.raises(vpn.VpnError):
        vpn.get("fake").join("fake-k")


@pytest.mark.parametrize("name", ["other", "", "Fake"])
def test_unknown_provider(name):
    with pytest.raises(vpn.VpnError, match="does not exist"):
        vpn.get(name)


@pytest.mark.parametrize("name", vpn.PROVIDERS)
def test_every_provider_is_built(name):
    assert isinstance(vpn.get(name), vpn.Provider)


def test_provider_not_built_yet(monkeypatch):
    # Every listed provider is built, so list one that is not.
    monkeypatch.setattr(vpn, "PROVIDERS", (*vpn.PROVIDERS, "later"))
    with pytest.raises(vpn.VpnError, match="not ready"):
        vpn.get("later")


def test_commands():
    vpn.get("fake").join("fake-k")

    result = cli("exit-on")
    assert (result.returncode, result.stdout) == (0, "Worked\n")
    result = cli("status")
    assert result.returncode == 0
    assert "Home internet: on\n" in result.stdout
    assert "Name: home-1\n" in result.stdout
    assert result.stdout.endswith("Worked\n")

    assert cli("exit-off").stdout == "Worked\n"
    assert "Home internet: off\n" in cli("status").stdout

    assert cli("leave").stdout == "Worked\n"
    assert "Set up: no\n" in cli("status").stdout

    result = cli("exit-on")
    assert result.returncode == 1
    assert result.stdout.startswith("Didn't work: ")
    assert result.stderr == ""


@pytest.mark.parametrize("settings", [None, "nordvpn"])
def test_command_failure_is_plain(root, monkeypatch, settings):
    # An empty PATH, so that a real VPN program on this machine is not used.
    monkeypatch.setenv("PATH", str(root))
    if settings:
        config.save({**SETTINGS, "provider": settings})
    else:
        (root / "etc" / "burrow" / "config.json").unlink()
    result = cli("status")
    assert result.returncode == 1
    # One whole failure message: what went wrong, then what to do.
    assert re.fullmatch(r"Didn't work: [^\n]+?\. [^\n]+\.\n", result.stdout)
    assert result.stderr == ""


@pytest.mark.parametrize("args", [(), ("join",), ("status", "extra")])
def test_bad_command_prints_usage(args):
    result = cli(*args)
    assert result.returncode == 2
    assert result.stderr.startswith("usage:")
