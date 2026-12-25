import json
import traceback
from pathlib import Path

import pytest

from burrow import vpn, words
from faketool import make_tool

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "nordvpn"
HEADER = ("# assumed format, replace with a real capture that has all "
          "personal values changed\n")
TOKEN = "s3cret-token-0123456789abcdef"
LIST = ("meshnet", "peer", "list")
ROUTING = ("meshnet", "peer", "routing")
LOCAL = ("meshnet", "peer", "local")
ANDES, URAL = "owner-andes.nord", "owner-ural.nord"


def fixture(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


@pytest.fixture
def tool(monkeypatch, tmp_path):
    """tool(rules) installs the fake; tool.calls() lists the arguments sent."""
    monkeypatch.setenv("BURROW_ROOT", str(tmp_path))
    monkeypatch.setenv("PATH", str(tmp_path))

    def install(rules=None, peers="peers-two.txt"):
        make_tool(tmp_path, "nordvpn", {
            (): ("", 0),
            ("account",): (fixture("account.txt"), 0),
            LIST: (fixture(peers), 0),
            **(rules or {}),
        })
        return vpn.get("nordvpn")

    def calls():
        log = tmp_path / "nordvpn.log"
        if not log.exists():
            return []
        return [json.loads(line)
                for line in log.read_text(encoding="utf-8").splitlines()]

    install.calls = calls
    return install


def changes(tool):
    return [call for call in tool.calls()
            if call != ["account"] and call != list(LIST)]


def test_fixtures_say_they_are_assumed():
    files = list(FIXTURES.iterdir())
    assert files
    assert all(fixture(file.name).startswith(HEADER) for file in files)


def test_join_arguments(tool):
    tool().join(TOKEN)
    assert tool.calls() == [["login", "--token", TOKEN],
                            ["set", "meshnet", "on"]]


def test_join_again_when_already_joined(tool):
    tool({("login",): ("You are already logged in.\n", 1),
          ("set",): ("Meshnet is already enabled.\n", 1)}).join(TOKEN)
    assert ["set", "meshnet", "on"] in tool.calls()


@pytest.mark.parametrize("token", ["", "two words", "nul\0", "line\n", None])
def test_join_rejects_bad_token(tool, token):
    with pytest.raises(vpn.VpnError):
        tool().join(token)
    assert tool.calls() == []


@pytest.mark.parametrize("failing", ["login", "set"])
def test_token_is_never_shown(tool, failing, capfd):
    provider = tool({(failing,): (f"bad token {TOKEN}\n", 1)})
    with pytest.raises(vpn.VpnError) as error:
        provider.join(TOKEN)
    shown = "".join(traceback.format_exception(error.value))
    out, err = capfd.readouterr()
    assert TOKEN not in shown + repr(error.value.args) + out + err


@pytest.mark.parametrize("answer", ["refused\n", "Token already used.\n"])
def test_failed_login_does_not_go_on(tool, answer):
    with pytest.raises(vpn.VpnError):
        tool({("login",): (answer, 1)}).join(TOKEN)
    assert tool.calls() == [["login", "--token", TOKEN]]


@pytest.mark.parametrize("peers, exit_on", [
    ("peers-zero.txt", True),
    ("peers-one.txt", True),  # its external peer has routing disabled
    ("peers-two.txt", True),
    ("peers-two-mixed.txt", False),
])
def test_status(tool, peers, exit_on):
    status = tool(peers=peers).status()
    assert (status.joined, status.connected) == (True, True)
    assert status.exit_on is exit_on
    assert (status.name, status.address) == ("owner-alps.nord", "100.64.10.1")
    assert bool(status.detail) is (peers == "peers-zero.txt")
    assert tool.calls() == [["account"], list(LIST)]


def test_status_not_joined(tool):
    status = tool({("account",): ("You are not logged in.\n", 1)}).status()
    assert (status.joined, status.connected, status.exit_on) == (
        False, False, False)
    assert (status.name, status.address) == ("", "")
    assert status.detail


@pytest.mark.parametrize("answer", [
    ("Meshnet is not enabled.\n", 1), ("", 0), ("something: else\n", 0)])
def test_status_without_a_usable_list(tool, answer):
    provider = tool({LIST: answer})
    status = provider.status()
    assert (status.joined, status.connected, status.exit_on) == (
        True, False, False)
    assert status.detail
    with pytest.raises(vpn.VpnError):
        provider.set_exit(True)
    with pytest.raises(vpn.VpnError):
        provider.publish(80)


def test_parser_ignores_unknown_lines(tool):
    text = ("Notice: update available\n\r-\r \r\nThis device:\n??\n"
            "  hostname:  a.nord \nIP: fd00::1\nNew Thing: x\n"
            "Local Peers:\nCount: 1\nHostname: b.nord\nstray\n"
            "Allows Routing: enabled\n")
    status = tool({LIST: (text, 0)}).status()
    assert (status.name, status.address) == ("a.nord", "fd00::1")
    assert status.exit_on is False  # "Allows Routing" is the other direction


@pytest.mark.parametrize("peers, names", [
    ("peers-zero.txt", []),
    ("peers-one.txt", [ANDES]),
    ("peers-two.txt", [ANDES, URAL]),
])
@pytest.mark.parametrize("on, verb", [(True, "allow"), (False, "deny")])
def test_set_exit_per_peer(tool, peers, names, on, verb):
    tool(peers=peers).set_exit(on)
    assert changes(tool) == [
        call for name in names
        for call in ([*ROUTING, verb, name], [*LOCAL, "deny", name])]


def test_set_exit_already_so(tool):
    tool({ROUTING: ("Routing is already allowed.\n", 1),
          LOCAL: ("Local access is already denied.\n", 1)}).set_exit(True)
    assert len(changes(tool)) == 4


def test_local_access_denied_even_when_routing_fails(tool):
    provider = tool({ROUTING: ("no\n", 1)})
    with pytest.raises(vpn.VpnError):
        provider.set_exit(True)
    assert [call for call in changes(tool) if "local" in call] == [
        [*LOCAL, "deny", ANDES], [*LOCAL, "deny", URAL]]


def test_failed_local_deny_is_reported(tool):
    provider = tool({(*LOCAL, "deny", ANDES): ("no\n", 1)})
    with pytest.raises(vpn.VpnError):
        provider.set_exit(True)
    assert len(changes(tool)) == 4


def test_set_exit_needs_join(tool):
    with pytest.raises(vpn.VpnError, match="not set up"):
        tool({("account",): ("", 1)}).set_exit(True)
    assert changes(tool) == []


def test_publish(tool):
    provider = tool()
    assert provider.publish(8080) == "http://owner-alps.nord:8080"
    assert changes(tool) == []
    for port in (0, 65536, "80", True):
        with pytest.raises(vpn.VpnError):
            provider.publish(port)


@pytest.mark.parametrize("rules", [
    {},
    {("set",): ("You are not logged in.\n", 1),
     ("logout",): ("You are not logged in.\n", 1)},
])
def test_leave(tool, rules):
    tool(rules).leave()
    assert tool.calls() == [["set", "meshnet", "off"], ["logout"]]


def test_leave_signs_out_even_when_the_first_step_fails(tool):
    with pytest.raises(vpn.VpnError):
        tool({("set",): ("no\n", 1)}).leave()
    assert tool.calls()[-1] == ["logout"]


@pytest.mark.parametrize("action", [
    lambda p: p.join(TOKEN),
    lambda p: p.status(),
    lambda p: p.set_exit(True),
    lambda p: p.publish(80),
    lambda p: p.leave(),
])
def test_missing_program(monkeypatch, tmp_path, action):
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(vpn.VpnError) as error:
        action(vpn.get("nordvpn"))
    assert "nord" not in str(error.value).lower()


@pytest.mark.parametrize("rules, action, message", [
    ({}, lambda p: p.join(""), "FAILED_SETUP_KEY"),
    ({("login",): ("no\n", 1)}, lambda p: p.join(TOKEN), "FAILED_JOIN"),
    ({("set",): ("no\n", 1)}, lambda p: p.join(TOKEN), "FAILED_NETWORK_ON"),
    ({("account",): ("", 1)}, lambda p: p.set_exit(True),
     "FAILED_NOT_SET_UP"),
    ({("account",): ("", 1)}, lambda p: p.publish(80), "FAILED_NOT_SET_UP"),
    ({LIST: ("", 1)}, lambda p: p.set_exit(True), "FAILED_NO_CONNECTION"),
    ({LIST: ("", 1)}, lambda p: p.publish(80), "FAILED_NO_CONNECTION"),
    ({ROUTING: ("no\n", 1)}, lambda p: p.set_exit(True),
     "FAILED_SWITCH_EVERY"),
    ({}, lambda p: p.publish(0), "FAILED_SHARE"),
    ({("logout",): ("no\n", 1)}, lambda p: p.leave(), "FAILED_LEAVE"),
])
def test_failures_use_the_catalogue(tool, rules, action, message):
    with pytest.raises(vpn.VpnError) as error:
        action(tool(rules))
    assert str(error.value) == getattr(words, message)


@pytest.mark.parametrize("code, message", [
    (124, "FAILED_TOO_SLOW"), (127, "FAILED_PROGRAM_MISSING")])
def test_no_answer_uses_the_catalogue(tool, code, message):
    with pytest.raises(vpn.VpnError) as error:
        tool({("account",): ("", code)}).status()
    assert str(error.value) == getattr(words, message)


@pytest.mark.parametrize("rules, peers, note", [
    ({("account",): ("", 1)}, "peers-two.txt", "NOT_SET_UP"),
    ({LIST: ("", 1)}, "peers-two.txt", "NO_CONNECTION"),
    ({}, "peers-zero.txt", "NO_OTHER_DEVICES"),
])
def test_status_notes_use_the_catalogue(tool, rules, peers, note):
    assert tool(rules, peers).status().detail == getattr(words, note)


@pytest.mark.parametrize("action", [
    lambda p: p.join(TOKEN),
    lambda p: p.status(),
    lambda p: p.set_exit(True),
    lambda p: p.leave(),
])
def test_program_that_cannot_start(tool, tmp_path, action):
    provider = tool()
    (tmp_path / "nordvpn").chmod(0o644)
    with pytest.raises(vpn.VpnError, match="^Didn't work: "):
        action(provider)
