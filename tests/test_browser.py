import hashlib
import json
import os
import stat

import pytest

from burrow import browser, config, vpn, words
from faketool import make_tool

OWNER = "owner-phone"
UNITS = ["burrow-browser.service", "burrow-viewer.service"]
START = ["start", *UNITS]
STOP = ["stop", *UNITS]
NOW = 1_800_000_000.0


class Node:
    """The test's view of the node: its files, its clock and its systemctl."""

    def __init__(self, root, tools):
        self.root = root
        self.tools = tools
        self.now = NOW
        self.home = root / "var/lib/burrow/browser"
        self.profile = self.home / "profile"
        self.session = self.home / "session.json"
        self.systemctl()

    def systemctl(self, start=0, stop=0):
        make_tool(self.tools, "systemctl", {
            tuple(START): ("", start), tuple(STOP): ("", stop)})

    def calls(self):
        log = self.tools / "systemctl.log"
        if not log.exists():
            return []
        return [json.loads(line) for line in log.read_text().splitlines()]

    def saved(self):
        return json.loads(self.session.read_text(encoding="utf-8"))

    def assert_wiped(self):
        assert list(self.home.iterdir()) == []


@pytest.fixture(autouse=True)
def node(tmp_path, monkeypatch):
    root, tools = tmp_path / "root", tmp_path / "tools"
    root.mkdir()
    tools.mkdir()
    monkeypatch.setenv("BURROW_ROOT", str(root))
    monkeypatch.setenv("PATH", f"{tools}{os.pathsep}{os.environ['PATH']}")
    config.save({
        "provider": "fake", "node_name": "home-1", "timezone": "UTC",
        "checkin_url": "", "owner_devices": [OWNER, "owner-laptop"],
    })
    vpn.get("fake").join("fake-k")
    node = Node(root, tools)
    monkeypatch.setattr(browser.time, "time", lambda: node.now)
    return node


def matches(password, stored):
    kind, rounds, salt, digest = stored.split("$")
    assert kind == "pbkdf2_sha256"
    return hashlib.pbkdf2_hmac("sha256", password.encode(),
                               bytes.fromhex(salt), int(rounds)).hex() == digest


def test_start(node):
    url, password = browser.start(OWNER)
    assert url == "http://home-1.fake:6080"
    assert len(password) == 20
    assert node.calls() == [START]
    assert list(node.profile.iterdir()) == []
    assert stat.S_IMODE(node.profile.stat().st_mode) == 0o700
    saved = node.saved()
    stored = saved.pop("password_hash")
    assert saved == {"started": NOW, "last_seen": NOW, "port": 6080}
    assert matches(password, stored)


@pytest.mark.parametrize("requester", ["guest", "", None, "owner", "OWNER-PHONE"])
def test_non_owner_is_refused(node, requester):
    with pytest.raises(browser.BrowserError) as error:
        browser.start(requester)
    assert str(error.value) == words.FAILED_BROWSER_NOT_OWNER
    assert node.calls() == []
    assert not node.home.exists()


def test_non_owner_does_not_disturb_a_running_session(node):
    browser.start(OWNER)
    before = node.saved()
    with pytest.raises(browser.BrowserError):
        browser.start("guest")
    assert node.saved() == before
    assert node.calls() == [START]


def test_password_is_not_stored_in_clear(node):
    _, password = browser.start(OWNER)
    browser.touch()
    files = [path for path in node.root.parent.rglob("*") if path.is_file()]
    assert node.session in files
    assert [f for f in files if password.encode() in f.read_bytes()] == []
    assert stat.S_IMODE(node.session.stat().st_mode) == 0o600


def test_stop_wipes_the_profile(node):
    browser.start(OWNER)
    (node.profile / "Default").mkdir()
    (node.profile / "Default" / "Cookies").write_text("secret")
    browser.stop()
    assert node.calls() == [START, STOP]
    node.assert_wiped()


def test_idle_stop_at_30_minutes_and_not_before(node):
    browser.start(OWNER)
    browser.reap(NOW + 1799.9)
    assert node.calls() == [START]
    assert node.profile.exists() and node.session.exists()
    browser.reap(NOW + 1800)
    assert node.calls() == [START, STOP]
    node.assert_wiped()


def test_touch_restarts_the_idle_time(node):
    browser.start(OWNER)
    before = node.saved()
    node.now = NOW + 1000
    browser.touch()
    assert node.saved() == {**before, "last_seen": NOW + 1000}
    browser.reap(NOW + 2799)
    assert node.session.exists()
    browser.reap(NOW + 2800)
    node.assert_wiped()


def test_touch_and_reap_without_a_session_do_nothing(node):
    browser.touch()
    browser.reap(NOW)
    assert node.calls() == []
    assert not node.home.exists()


def test_second_start_gives_same_url_and_new_password(node):
    url, first = browser.start(OWNER)
    (node.profile / "Cookies").write_text("secret")
    again, second = browser.start("owner-laptop")
    assert again == url
    assert second != first
    stored = node.saved()["password_hash"]
    assert matches(second, stored) and not matches(first, stored)
    # The browser is stopped before its profile is replaced.
    assert node.calls() == [START, STOP, START]
    assert list(node.profile.iterdir()) == []


@pytest.mark.parametrize("content", ["{broken", "[]", "{}",
                                     '{"last_seen": "x"}'])
def test_reap_stops_a_session_with_a_damaged_file(node, content):
    browser.start(OWNER)
    node.session.write_text(content)
    browser.touch()
    browser.reap(NOW)
    assert node.calls() == [START, STOP]
    node.assert_wiped()


def test_failed_unit_start_leaves_nothing(node):
    node.systemctl(start=1)
    with pytest.raises(browser.BrowserError) as error:
        browser.start(OWNER)
    assert str(error.value) == words.FAILED_BROWSER_START
    assert node.calls() == [START, STOP]
    node.assert_wiped()


def test_failed_publish_leaves_nothing_running(node):
    vpn.get("fake").leave()
    with pytest.raises(vpn.VpnError):
        browser.start(OWNER)
    assert node.calls() == [START, STOP]
    node.assert_wiped()


def test_failed_save_is_a_plain_message(node, monkeypatch):
    def fail(session):
        raise OSError("no space")

    monkeypatch.setattr(browser, "_write", fail)
    with pytest.raises(browser.BrowserError) as error:
        browser.start(OWNER)
    assert str(error.value) == words.FAILED_BROWSER_START
    node.assert_wiped()


def test_failed_stop_is_tried_again_by_reap(node):
    browser.start(OWNER)
    node.systemctl(stop=1)
    with pytest.raises(browser.BrowserError) as error:
        browser.reap(NOW + 1800)
    assert str(error.value) == words.FAILED_BROWSER_STOP
    assert node.session.exists()
    node.systemctl()
    browser.reap(NOW + 1860)
    node.assert_wiped()
