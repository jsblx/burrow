import email.message
import http.client
import inspect
import io
import socket
import urllib.error
import urllib.request
import urllib.response

import pytest

from burrow import __main__, checkin, config, health, words

URL = "https://checks.example/abc123"


class Opener:
    """Stands in for urlopen: records every call, then answers or raises."""

    def __init__(self, error=None):
        self.calls = []
        self.error = error
        self.response = io.BytesIO(b"OK")

    def __call__(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        if self.error:
            raise self.error
        return self.response


def node(state):
    return health.Health(state, 0, "")


@pytest.mark.parametrize("state, url", [
    ("working", URL),
    ("starting", URL + "/fail"),
    ("problem", URL + "/fail"),
])
def test_url_choice(state, url):
    assert checkin.build({"checkin_url": URL}, node(state)) == url


@pytest.mark.parametrize("state", ["working", "starting", "problem"])
def test_no_url_when_unset(state):
    assert checkin.build({"checkin_url": ""}, node(state)) is None


def test_send_uses_a_10_second_timeout_and_closes_the_answer():
    opener = Opener()
    assert checkin.send(URL, opener) is True
    [((request,), kwargs)] = opener.calls
    assert request.full_url == URL
    assert kwargs == {"timeout": 10}
    assert opener.response.closed


def test_default_opener_is_urlopen():
    default = inspect.signature(checkin.send).parameters["opener"].default
    assert default is urllib.request.urlopen


@pytest.mark.parametrize("error", [
    urllib.error.URLError("no route"),
    urllib.error.HTTPError(URL, 500, "error", email.message.Message(), None),
    socket.timeout(),
    ConnectionResetError(),
    http.client.BadStatusLine("junk"),
])
def test_failure_is_swallowed(error):
    assert checkin.send(URL, Opener(error)) is False


def test_bad_address_is_swallowed():
    opener = Opener()
    assert checkin.send("not an address", opener) is False
    assert opener.calls == []


def test_request_carries_no_extra_data():
    """Run the real urllib machinery up to the point of connecting."""
    sent = []

    class Capture(urllib.request.HTTPSHandler):
        def https_open(self, request):
            sent.append(request)
            answer = urllib.response.addinfourl(
                io.BytesIO(), email.message.Message(), request.full_url, 200)
            answer.msg = "OK"
            return answer

    assert checkin.send(URL, urllib.request.build_opener(Capture).open) is True
    [request] = sent
    assert request.full_url == URL
    assert request.get_method() == "GET"
    assert request.data is None
    # Everything urllib would put on the wire, its own additions included.
    assert dict(request.header_items()) == {
        "Host": "checks.example",
        "User-agent": "check-in",
    }


@pytest.fixture
def command(monkeypatch, tmp_path):
    """Run `checkin` in a temp root; nothing can reach the network."""
    monkeypatch.setenv("BURROW_ROOT", str(tmp_path))
    sent = []
    outcome = {"ok": True}

    def fake_send(url):
        sent.append(url)
        return outcome["ok"]

    monkeypatch.setattr(checkin, "send", fake_send)

    def run(url=URL, state="working", ok=True):
        if url is not None:
            config.save({"provider": "fake", "node_name": "home-1",
                         "timezone": "Europe/Helsinki", "checkin_url": url})
        outcome["ok"] = ok
        monkeypatch.setattr(health, "evaluate", lambda now: node(state))
        return __main__.main(["checkin"])

    run.sent = sent
    return run


@pytest.mark.parametrize("state, url", [
    ("working", URL), ("problem", URL + "/fail")])
def test_command_sends_the_chosen_url(command, capsys, state, url):
    assert command(state=state) == 0
    assert command.sent == [url]
    assert capsys.readouterr().out == words.WORKED + "\n"


def test_command_sends_nothing_when_unset(command, capsys):
    assert command(url="") == 0
    assert command.sent == []
    assert capsys.readouterr().out == words.CHECKIN_NOT_SET_UP + "\n"


def test_command_reports_a_failed_send(command, capsys):
    assert command(ok=False) == 1
    assert capsys.readouterr().out == words.FAILED_CHECKIN + "\n"


def test_command_without_settings_sends_nothing(command, capsys):
    assert command(url=None) == 1
    assert command.sent == []
    assert capsys.readouterr().out == words.FAILED_SETTINGS_MISSING + "\n"
