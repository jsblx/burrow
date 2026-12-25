import json
import os
import traceback
from pathlib import Path

import pytest

from burrow import config, vpn
from burrow.__main__ import main
from burrow.run import Result
from burrow.vpn import tailscale
from faketool import make_tool

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "tailscale"
KEY = "tskey-auth-kSECRET-{x}"
NAME = "home-1.example-net.ts.net"
STATUS = ["status", "--json"]
JOIN = ["up", f"--auth-key={KEY}", "--hostname=home-1",
        "--advertise-tags=tag:homenode", "--advertise-exit-node"]

ACTIONS = {
    "join": lambda p: p.join(KEY),
    "status": lambda p: p.status(),
    "set_exit": lambda p: p.set_exit(True),
    "publish": lambda p: p.publish(8080),
    "leave": lambda p: p.leave(),
}


@pytest.fixture(autouse=True)
def tools(tmp_path, monkeypatch):
    """An empty directory that is the whole PATH: no real tool can be run."""
    monkeypatch.setenv("BURROW_ROOT", str(tmp_path / "root"))
    config.save({"provider": "tailscale", "node_name": "home-1",
                 "timezone": "Europe/Helsinki", "checkin_url": ""})
    directory = tmp_path / "bin"
    directory.mkdir()
    monkeypatch.setenv("PATH", str(directory))
    return directory


@pytest.fixture
def provider():
    return vpn.get("tailscale")


def fixture(name):
    return (FIXTURES / f"{name}.json").read_text(encoding="utf-8")


def fake(tools, status_out="", /, **codes):
    """A tool that succeeds, except for subcommands given an exit code."""
    make_tool(tools, "tailscale", {
        (): ("", 0),
        ("status",): (status_out, 0),
        **{(command,): ("", code) for command, code in codes.items()},
    })


def calls(tools):
    log = tools / "tailscale.log"
    if not log.exists():
        return []
    return [json.loads(line)
            for line in log.read_text(encoding="utf-8").splitlines()]


def assert_plain(message):
    assert message
    for word in ("tailscale", "tskey", "json", "exit code", "vpn"):
        assert word not in message.lower()


@pytest.mark.parametrize("action, expected", [
    (lambda p: p.join(KEY), JOIN),
    (lambda p: p.status(), STATUS),
    (lambda p: p.set_exit(True), ["set", "--advertise-exit-node=true"]),
    (lambda p: p.set_exit(False), ["set", "--advertise-exit-node=false"]),
    (lambda p: p.leave(), ["logout"]),
])
def test_exact_arguments(tools, provider, action, expected):
    fake(tools, fixture("running"))
    action(provider)
    assert calls(tools) == [expected]


def test_publish(tools, provider):
    fake(tools, fixture("running"))
    assert provider.publish(8080) == f"https://{NAME}"
    assert calls(tools) == [STATUS, ["serve", "--bg", "8080"]]


@pytest.mark.parametrize("name, expected", [
    ("running", (True, True, True, NAME, "100.101.102.103")),
    ("needs-login", (False, False, False, "", "")),
    # This fixture has no ExitNodeOption field.
    ("offline", (True, False, False, NAME, "100.101.102.103")),
])
def test_status_fixtures(tools, provider, name, expected):
    fake(tools, fixture(name))
    status = provider.status()
    assert (status.joined, status.connected, status.exit_on,
            status.name, status.address) == expected
    if status.connected:
        assert status.detail == ""
    else:
        assert_plain(status.detail)


@pytest.mark.parametrize("state, joined", [
    ("NoState", False), ("NeedsLogin", False),
    ("Stopped", True), ("Starting", True),
])
def test_only_running_is_connected(tools, provider, state, joined):
    data = json.loads(fixture("running"))
    data["BackendState"] = state
    fake(tools, json.dumps(data))
    status = provider.status()
    assert (status.joined, status.connected) == (joined, False)
    assert status.detail


@pytest.mark.parametrize("extra", [{}, {"Self": None}, {"Self": {}}])
def test_status_without_node_details(tools, provider, extra):
    fake(tools, json.dumps({"BackendState": "NoState", **extra}))
    status = provider.status()
    assert (status.joined, status.connected, status.exit_on,
            status.name, status.address) == (False, False, False, "", "")


@pytest.mark.parametrize("out", ["", "{broken", "[]", "{}", "[" * 200_000])
def test_unreadable_status(tools, provider, out):
    fake(tools, out)
    with pytest.raises(vpn.VpnError) as error:
        provider.status()
    assert_plain(str(error.value))


@pytest.mark.parametrize("action, command", [
    ("join", "up"), ("status", "status"), ("set_exit", "set"),
    ("publish", "serve"), ("publish", "status"), ("leave", "logout"),
])
def test_failed_command_raises_plain_error(tools, provider, action, command):
    fake(tools, fixture("running"), **{command: 1})
    with pytest.raises(vpn.VpnError) as error:
        ACTIONS[action](provider)
    assert calls(tools)[-1][0] == command
    assert_plain(str(error.value))


@pytest.mark.parametrize("action", ACTIONS)
def test_missing_program(provider, action):
    with pytest.raises(vpn.VpnError, match="missing") as error:
        ACTIONS[action](provider)
    assert_plain(str(error.value))


@pytest.mark.parametrize("action", ACTIONS)
def test_program_that_cannot_start(tools, provider, action):
    (tools / "tailscale").write_text("not executable", encoding="utf-8")
    with pytest.raises(vpn.VpnError) as error:
        ACTIONS[action](provider)
    assert_plain(str(error.value))


def test_timeout(monkeypatch, provider):
    monkeypatch.setattr(tailscale, "run", lambda argv, **kwargs: Result(
        124, "", f"{argv}: timed out\n"))
    with pytest.raises(vpn.VpnError, match="too long") as error:
        provider.join(KEY)
    assert_plain(str(error.value))


@pytest.mark.parametrize("rules", [
    {},  # no rule: the fake tool repeats its arguments on stderr
    {("up",): (f"invalid key: {KEY}\n", 1)},
    {("up",): (f"joined with {KEY}\n", 0)},
])
def test_key_is_never_shown(tools, provider, rules, caplog, capfd):
    caplog.set_level(0)
    make_tool(tools, "tailscale", rules)
    shown = ""
    try:
        provider.join(KEY)
    except vpn.VpnError as error:
        assert error.__cause__ is None and error.__context__ is None
        shown = repr(error) + "".join(traceback.format_exception(error))
    assert calls(tools) == [JOIN]
    captured = capfd.readouterr()
    assert "SECRET" not in shown + caplog.text + captured.out + captured.err
    for path in Path(os.environ["BURROW_ROOT"]).rglob("*"):
        assert path.is_dir() or b"SECRET" not in path.read_bytes()


@pytest.mark.parametrize(
    "key", ["", None, "SECRET key", "SECRET\n", "SECRET\0", "SECRET\udc80"])
def test_impossible_key_is_refused_before_any_call(tools, provider, key):
    fake(tools)
    with pytest.raises(vpn.VpnError, match="not accepted") as error:
        provider.join(key)
    assert "SECRET" not in str(error.value)
    assert calls(tools) == []


def test_join_without_settings(tools, provider):
    fake(tools)
    (Path(os.environ["BURROW_ROOT"]) / "etc/burrow/config.json").unlink()
    with pytest.raises(vpn.VpnError, match="settings"):
        provider.join(KEY)
    assert calls(tools) == []


@pytest.mark.parametrize("port", [0, 65536, "80", True])
def test_publish_rejects_bad_port(tools, provider, port):
    fake(tools, fixture("running"))
    with pytest.raises(vpn.VpnError):
        provider.publish(port)
    assert calls(tools) == []


def test_publish_needs_join_first(tools, provider):
    fake(tools, fixture("needs-login"))
    with pytest.raises(vpn.VpnError, match="not set up"):
        provider.publish(8080)
    assert calls(tools) == [STATUS]


def test_publish_needs_a_name(tools, provider):
    fake(tools, '{"BackendState": "Running", "Self": {"Online": true}}')
    with pytest.raises(vpn.VpnError):
        provider.publish(8080)
    assert calls(tools) == [STATUS]


def test_commands_use_this_provider(tools, capsys):
    fake(tools, fixture("running"), logout=1)
    assert main(["vpn", "status"]) == 0
    out = capsys.readouterr().out
    assert "Home internet: on\n" in out and out.endswith("Worked\n")
    assert main(["vpn", "leave"]) == 1
    assert capsys.readouterr().out.startswith("Didn't work: ")
