import io
import os
import re
import socket
import threading
import urllib.parse

import pytest

from burrow import (__version__, browser, config, health, release, statuspage,
                    vpn, words)
from burrow.release import Outcome
from test_words import BANNED_RE

OWNER = "100.64.0.7"
APPEAR = "You appear to be at: Home"
HEALTHS = [health._STARTING, health._WORKING, health._SETUP_UNFINISHED,
           health._NOT_SIGNED_IN, health._NO_CONNECTION, health._EXIT_OFF]
PATHS = ["/browser/start", "/update", "/go-back"]
LABELS = {"/browser/start": "Start browser", "/update": "Update now",
          "/go-back": "Go back"}


@pytest.fixture(autouse=True)
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("BURROW_ROOT", str(tmp_path))
    config.save({"provider": "fake", "node_name": "home-1",
                 "timezone": "UTC", "checkin_url": "",
                 "owner_devices": [OWNER]})
    set_health(monkeypatch, health._WORKING)
    return tmp_path


def set_health(monkeypatch, state):
    monkeypatch.setattr(health, "evaluate", lambda now: state)


class Actions(dict):
    """Stand-ins for all three actions that record every call."""

    def __init__(self, outcome=Outcome(True, words.WORKED)):
        self.calls = []

        def make(path):
            def action(requester):
                self.calls.append((path, requester))
                if isinstance(outcome, Exception):
                    raise outcome
                return outcome
            return action

        super().__init__({path: make(path) for path in PATHS})


def request(method, target, body=b"", actions=None, **extra):
    path, _, query = target.partition("?")
    environ = {"REQUEST_METHOD": method, "PATH_INFO": path,
               "QUERY_STRING": query, "REMOTE_ADDR": OWNER,
               "CONTENT_LENGTH": str(len(body)),
               "wsgi.input": io.BytesIO(body), **extra}
    seen = []
    args = () if actions is None else (actions,)
    chunks = statuspage.app(
        environ, lambda status, headers: seen.append((status, headers)), *args)
    [(status, headers)] = seen
    return int(status.split()[0]), dict(headers), b"".join(chunks).decode()


def page(target="/"):
    status, headers, text = request("GET", target)
    assert status == 200
    assert headers["Content-Type"] == "text/html; charset=utf-8"
    assert_plain(text)
    return text


def assert_plain(text):
    assert BANNED_RE.findall(text) == []


def lines(text):
    """What the person reads, one entry per paragraph."""
    return [statuspage.html.unescape(re.sub(r"<[^>]*>", "", found))
            for found in re.findall(r"<p[^>]*>(.*?)</p>", text)]


def buttons(text):
    return dict(re.findall(
        r'<form method="post" action="([^"]*)">.*?<button>(.*?)</button>',
        text))


def form_from(text, path):
    [(name, value)] = re.findall(
        rf'action="{path}"><input type="hidden" name="(\w+)" value="(\w+)">',
        text)
    return urllib.parse.urlencode({name: value}).encode()


def press(path, actions=None):
    """Press as a program would; return the page the person lands on."""
    status, headers, _ = request("POST", path, actions=actions,
                                 HTTP_X_BURROW="1")
    assert status == 303
    return page(headers["Location"]), headers["Location"]


def put_incoming(root, name="burrow-2.tar.gz", age=0):
    folder = root / "var/lib/burrow/incoming"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text("x")
    os.utime(folder / name, (1_800_000_000 - age,) * 2)
    return folder / name


def put_release(root, version="1.2.3", installed=1_800_000_000):
    home = root / "opt/burrow"
    (home / "releases" / version).mkdir(parents=True)
    os.utime(home / "releases" / version, (installed, installed))
    (home / "current").symlink_to(f"releases/{version}")


@pytest.mark.parametrize("state", HEALTHS, ids=lambda s: f"{s.state}{s.code}")
def test_page_for_each_health(monkeypatch, state):
    set_health(monkeypatch, state)
    shown = lines(page())
    assert shown[0] == state.words
    assert (APPEAR in shown) == (state.state == "working")


def test_page_uses_the_real_health(root, monkeypatch):
    monkeypatch.undo()
    monkeypatch.setenv("BURROW_ROOT", str(root))
    assert lines(page())[0] == words.FAILED_SETUP_UNFINISHED


def test_version_and_update_time_without_a_release():
    shown = lines(page())
    assert "Last update: none yet" in shown
    assert f"Version: {__version__}" in shown


def test_version_and_update_time_of_the_release_in_use(root):
    put_release(root)
    shown = lines(page())
    assert "Last update: 15 January 2027, 08:00" in shown
    assert "Version: 1.2.3" in shown


def test_update_time_is_in_the_time_zone_of_the_settings(root):
    put_release(root)
    config.save({**config.load(), "timezone": "Asia/Tokyo"})
    assert "Last update: 15 January 2027, 17:00" in lines(page())


@pytest.mark.parametrize("zone", ["Nowhere/Atall", "../etc", None])
def test_page_works_with_a_wrong_time_zone_or_no_settings(root, zone):
    put_release(root)
    if zone is None:
        (root / "etc/burrow/config.json").unlink()
    else:
        config.save({**config.load(), "timezone": zone})
    assert "Last update: 15 January 2027" in page()


def test_update_button_only_with_an_incoming_file(root):
    others = {path: LABELS[path] for path in ("/browser/start", "/go-back")}
    assert buttons(page()) == others
    put_incoming(root, "burrow-2.tar.gz.sig")
    assert buttons(page()) == others
    archive = put_incoming(root)
    assert buttons(page()) == LABELS
    archive.unlink()
    assert buttons(page()) == others


@pytest.mark.parametrize("path", PATHS)
def test_button_calls_its_action_once(root, path):
    put_incoming(root)
    actions = Actions()
    status, headers, _ = request(
        "POST", path, form_from(page(), path), actions)
    assert status == 303
    target = headers["Location"]
    assert target.partition("?")[0] == "/"
    assert lines(page(target))[0] == "Worked"
    assert actions.calls == [(path, OWNER)]
    # Loading the page again neither repeats the action nor the result.
    assert "Worked" not in lines(page(target))
    assert actions.calls == [(path, OWNER)]


@pytest.mark.parametrize("outcome, line", [
    (Outcome(False, words.FAILED_NO_PREVIOUS), words.FAILED_NO_PREVIOUS),
    (browser.BrowserError(words.FAILED_BROWSER_START),
     words.FAILED_BROWSER_START),
    (config.ConfigError(words.FAILED_SETTINGS_MISSING),
     words.FAILED_SETTINGS_MISSING),
    (vpn.VpnError(words.FAILED_SHARE), words.FAILED_SHARE),
    (RuntimeError("the tunnel <b>"), words.FAILED_ACTION),
])
def test_failed_action_says_what_to_do(outcome, line):
    actions = Actions(outcome)
    text, _ = press("/go-back", actions)
    assert lines(text)[0] == line
    assert line.startswith("Didn't work: ")
    assert len(actions.calls) == 1


def test_result_line_cannot_be_written_by_a_link():
    assert "gift" not in page("/?result=Send+a+gift+card")


@pytest.mark.parametrize("body, extra", [
    (b"", {}),
    (b"check=", {}),
    (b"check=wrong", {}),
    (b"check=%C3%A9", {}),
    (b"\xff\xfe", {}),
    (b"", {"HTTP_X_BURROW": "0"}),
    (b"", {"CONTENT_LENGTH": "many"}),
    (b"", {"CONTENT_LENGTH": "-1"}),
    (b"", {"CONTENT_LENGTH": ""}),
])
@pytest.mark.parametrize("path", PATHS)
def test_press_from_elsewhere_is_refused(path, body, extra):
    actions = Actions()
    status, headers, text = request("POST", path, body, actions, **extra)
    assert status == 403
    assert "Location" not in headers
    assert lines(text) == [words.FAILED_PRESS_REFUSED]
    assert_plain(text)
    assert actions.calls == []


def test_huge_form_is_refused_without_reading_it():
    actions = Actions()
    status, _, _ = request("POST", "/go-back", actions=actions,
                           CONTENT_LENGTH="99999999", **{"wsgi.input": None})
    assert (status, actions.calls) == (403, [])


def test_page_cannot_be_framed_or_stored():
    _, headers, _ = request("GET", "/")
    assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]
    assert headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("method, path", [
    ("GET", "/nope"), ("GET", "/go-back"), ("GET", "/browser/start"),
    ("GET", "/update"), ("GET", "//"), ("POST", "/nope"), ("POST", "/")])
def test_any_other_path_is_not_found(method, path):
    actions = Actions()
    status, _, text = request(method, path, actions=actions,
                              HTTP_X_BURROW="1")
    assert (status, actions.calls) == (404, [])
    assert lines(text) == [words.FAILED_NO_PAGE]
    assert_plain(text)


# The real actions, with only their own work replaced.

def test_start_browser_shows_address_and_password_once(monkeypatch):
    asked = []

    def start(requester):
        asked.append(requester)
        return "http://home-1.fake:6080", "Secret123"

    monkeypatch.setattr(browser, "start", start)
    text, target = press("/browser/start")
    assert lines(text)[0] == ("Worked. Open http://home-1.fake:6080 and use "
                              "this password: Secret123")
    assert '<a href="http://home-1.fake:6080">' in text
    assert "Secret123" not in target
    assert "Secret123" not in page(target)
    assert asked == [OWNER]


def test_start_browser_refuses_another_device():
    status, headers, _ = request("POST", "/browser/start", HTTP_X_BURROW="1",
                                 REMOTE_ADDR="100.64.0.8")
    assert status == 303
    assert (lines(page(headers["Location"]))[0]
            == words.FAILED_BROWSER_NOT_OWNER)


def test_update_installs_the_newest_incoming_file(root, monkeypatch):
    put_incoming(root, "z-old.tar.gz", age=100)
    newest = put_incoming(root, "a-new.tar.gz", age=50)
    put_incoming(root, "a-new.tar.gz.sig")
    installed = []

    def install(archive):
        installed.append(archive)
        return Outcome(True, words.WORKED)

    monkeypatch.setattr(release, "install", install)
    assert lines(press("/update")[0])[0] == "Worked"
    assert installed == [newest]


def test_update_without_a_file():
    assert lines(press("/update")[0])[0] == words.FAILED_UPDATE_MISSING


def test_go_back_changes_the_version_shown(root):
    put_release(root)
    (root / "opt/burrow/releases/1.1.0").mkdir()
    (root / "opt/burrow/previous").symlink_to("releases/1.1.0")
    shown = lines(press("/go-back")[0])
    assert shown[0] == "Worked"
    assert "Version: 1.1.0" in shown


def test_actions_never_overlap():
    first_is_in, go_on = threading.Event(), threading.Event()
    order = []

    def slow(requester):
        first_is_in.set()
        assert go_on.wait(10)
        order.append("slow")
        return Outcome(True, words.WORKED)

    def quick(requester):
        order.append("quick")
        return Outcome(True, words.WORKED)

    actions = {"/update": slow, "/go-back": quick}
    threads = [threading.Thread(target=request, args=("POST", path),
                                kwargs={"actions": actions,
                                        "HTTP_X_BURROW": "1"})
               for path in ("/update", "/go-back")]
    threads[0].start()
    assert first_is_in.wait(10)
    threads[1].start()
    threads[1].join(0.1)
    assert order == []
    go_on.set()
    for thread in threads:
        thread.join(10)
    assert order == ["slow", "quick"]


@pytest.mark.parametrize("host", ["127.0.0.1", "::1"])
def test_serve_binds_only_to_the_address_given(monkeypatch, host):
    bound = []

    def look(server):
        bound.append((server.socket.getsockname()[0], server.get_app()))

    def no_lookup(*args):
        raise AssertionError("looked up a name")

    monkeypatch.setattr(statuspage._Server, "serve_forever", look)
    monkeypatch.setattr(socket, "getfqdn", no_lookup)
    statuspage.serve(host, 0)
    assert bound == [(host, statuspage.app)]


def test_serve_refuses_an_empty_address():
    with pytest.raises(ValueError):
        statuspage.serve("", 0)
