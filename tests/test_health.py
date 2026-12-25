import json
import subprocess
import sys
from pathlib import Path

import pytest

from burrow import config, health, vpn
from burrow.vpn.fake import FakeProvider

REPO = Path(__file__).resolve().parent.parent
SETTINGS = {
    "provider": "fake",
    "node_name": "home-1",
    "timezone": "Europe/Helsinki",
    "checkin_url": "",
}
NOW = 1_800_000_000
NOT_SIGNED_IN = (
    "problem", 2,
    "Didn't work: not signed in. "
    "Restart the device. If that does not help, set it up again.")
SETUP_UNFINISHED = (
    "Didn't work: setup did not finish. Set up this device again.")


@pytest.fixture(autouse=True)
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("BURROW_ROOT", str(tmp_path))
    config.save(SETTINGS)
    return tmp_path


def put(root, name, text):
    target = root / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def finish_setup(root):
    put(root, "var/lib/burrow/first-start.done", "")


def join(exit_on=True):
    provider = vpn.get("fake")
    provider.join("fake-k")
    provider.set_exit(exit_on)


def set_down(root):
    path = root / "var" / "lib" / "burrow" / "fake-vpn.json"
    state = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**state, "down": True}), encoding="utf-8")


def evaluate(uptime=10_000):
    return health.evaluate(NOW, uptime=lambda: uptime)


@pytest.mark.parametrize("uptime", [0, 599.9])
def test_starting_while_setup_is_young(uptime):
    assert evaluate(uptime) == ("starting", 0, "Starting")


@pytest.mark.parametrize("uptime", [600, 10_000])
def test_setup_did_not_finish(uptime):
    assert evaluate(uptime) == ("problem", 1, SETUP_UNFINISHED)


def test_no_marker_wins_over_a_working_connection():
    join()
    assert evaluate(0).state == "starting"
    assert evaluate(600).code == 1


def test_not_joined(root):
    finish_setup(root)
    assert evaluate() == NOT_SIGNED_IN
    assert evaluate(0) == NOT_SIGNED_IN


def test_status_raises(root):
    finish_setup(root)
    put(root, "var/lib/burrow/fake-vpn.json", "{broken")
    assert evaluate() == NOT_SIGNED_IN


def test_status_raises_something_unexpected(root, monkeypatch):
    finish_setup(root)

    def fail(self):
        raise RuntimeError("boom")

    monkeypatch.setattr(FakeProvider, "status", fail)
    assert evaluate() == NOT_SIGNED_IN


@pytest.mark.parametrize("settings", ["{broken", json.dumps(
    {**SETTINGS, "provider": "tailscale"})])
def test_no_usable_provider(root, monkeypatch, settings):
    # An empty PATH, so a real provider cannot reach a program on this machine.
    empty = root / "no-programs"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    finish_setup(root)
    join()
    put(root, "etc/burrow/config.json", settings)
    assert evaluate() == NOT_SIGNED_IN


@pytest.mark.parametrize("exit_on", [True, False])
def test_no_connection(root, exit_on):
    finish_setup(root)
    join(exit_on)
    set_down(root)
    assert evaluate() == (
        "problem", 3,
        "Didn't work: no connection. "
        "Check the network cable and the router.")


def test_exit_off(root):
    finish_setup(root)
    join(exit_on=False)
    assert evaluate() == (
        "problem", 4,
        "Didn't work: Home internet is switched off on the box. "
        "Switch it on again.")


def test_working(root):
    finish_setup(root)
    join()
    result = evaluate()
    assert (result.state, result.code, result.words) == (
        "working", 0, "Working")


def test_uptime_is_read_under_the_root(root):
    put(root, "proc/uptime", "599.50 1000.00\n")
    assert health.read_uptime() == 599.5
    assert health.evaluate(NOW).state == "starting"


@pytest.mark.parametrize("content", [None, "", "soon\n"])
def test_unreadable_uptime_is_not_starting(root, content):
    if content is not None:
        put(root, "proc/uptime", content)
    assert health.evaluate(NOW).code == 1


def cli():
    return subprocess.run(
        [sys.executable, "-m", "burrow", "health"],
        cwd=REPO, capture_output=True, text=True,
    )


def outcome():
    result = cli()
    return result.returncode, result.stdout, result.stderr


def test_command(root):
    put(root, "proc/uptime", "30.0 30.0\n")
    assert outcome() == (1, "Starting\n", "")
    finish_setup(root)
    assert outcome() == (1, NOT_SIGNED_IN[2] + "\n", "")
    join()
    assert outcome() == (0, "Working\n", "")
