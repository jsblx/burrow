"""The status page: how the node is doing, and three buttons.

`app` is a plain WSGI callable. A button press runs one action and then sends
the person back to the page, which shows the result line once.
"""
import datetime
import hmac
import html
import re
import secrets
import socket
import socketserver
import threading
import time
import urllib.parse
import zoneinfo
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer

from burrow import __version__, browser, config, health, release, vpn, words
from burrow.release import Outcome

_FORM_FIELD = "check"
_MAX_FORM = 4096
_MAX_RESULTS = 20
_IDLE_TIMEOUT = 30

# Another site can make a browser post here, but it cannot read this value.
# Hexadecimal, so that it can never happen to spell a word.
_form_secret = secrets.token_hex(32)
# Result lines waiting to be shown. They may hold the browser's password, so
# the address of the page carries only a random name for them.
_results = {}
# Presses come in on separate threads; two updates must not run at once.
_one_action = threading.Lock()

_HEADERS = [
    ("Content-Type", "text/html; charset=utf-8"),
    ("Cache-Control", "no-store"),
    # Another site must not show this page in a frame and borrow a press.
    ("Content-Security-Policy",
     "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; "
     "frame-ancestors 'none'"),
]
_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
:root {{ color-scheme: light dark; }}
body {{ font: 1.2rem/1.5 system-ui, sans-serif; max-width: 32rem;
       margin: 2rem auto; padding: 0 1rem; overflow-wrap: anywhere; }}
button {{ font: inherit; width: 100%; padding: .8rem; margin: .4rem 0; }}
[role=status] {{ border: 2px solid; padding: .8rem; }}
</style>
</head>
<body>
<h1>{title}</h1>
{body}
</body>
</html>
"""


def _start_browser(requester):
    url, password = browser.start(requester)
    return Outcome(True, words.browser_ready(url, password))


def _update(requester):
    archive = release.incoming()
    if archive is None:
        return Outcome(False, words.FAILED_UPDATE_MISSING)
    return _switched(release.install(archive))


def _go_back(requester):
    return _switched(release.go_back())


def _switched(outcome):
    if outcome.ok:
        release.restart_services()
    return outcome


# Each action gets the address the press came from and returns an Outcome.
ACTIONS = {
    "/browser/start": _start_browser,
    "/update": _update,
    "/go-back": _go_back,
}


def app(environ, start_response, actions=ACTIONS):
    method = environ.get("REQUEST_METHOD", "GET")
    path = environ.get("PATH_INFO") or "/"
    if method == "GET" and path == "/":
        return _answer(start_response, "200 OK", _status(environ))
    if method != "POST" or path not in actions:
        return _answer(start_response, "404 Not Found",
                       _line(words.FAILED_NO_PAGE))
    if not _is_own_press(environ):
        return _answer(start_response, "403 Forbidden",
                       _line(words.FAILED_PRESS_REFUSED))
    message = _act(actions[path], environ.get("REMOTE_ADDR", ""))
    start_response("303 See Other", [
        ("Location", "/?result=" + _keep(message)),
        ("Cache-Control", "no-store"), ("Content-Length", "0")])
    return [b""]


def serve(host, port):
    """Serve the page on this one address until stopped."""
    if not host:
        # The system takes an empty address to mean every address.
        raise ValueError("an address is needed")
    server_class = _ServerV6 if ":" in host else _Server
    with server_class((host, port), _Handler) as server:
        server.set_app(app)
        server.serve_forever()


class _Server(socketserver.ThreadingMixIn, WSGIServer):
    """Threads, because browsers also open connections they do not use yet."""

    daemon_threads = True

    def server_bind(self):
        # As in the library, but without looking up the host's name: that can
        # hang when there is no connection, just when the page is needed.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]
        self.setup_environ()


class _ServerV6(_Server):
    address_family = socket.AF_INET6


class _Handler(WSGIRequestHandler):
    timeout = _IDLE_TIMEOUT


def _act(action, requester):
    try:
        with _one_action:
            return action(requester).message
    except (browser.BrowserError, config.ConfigError, vpn.VpnError) as error:
        # All carry a whole sentence from words.
        return str(error)
    except Exception:
        return words.FAILED_ACTION


def _is_own_press(environ):
    if environ.get("HTTP_X_BURROW") == "1":
        return True
    try:
        length = int(environ.get("CONTENT_LENGTH") or 0)
        if not 0 < length <= _MAX_FORM:
            return False
        form = urllib.parse.parse_qs(
            environ["wsgi.input"].read(length).decode("ascii"))
    except (OSError, ValueError):
        return False
    given = form.get(_FORM_FIELD, [""])[0]
    return hmac.compare_digest(given.encode("utf-8", "replace"),
                               _form_secret.encode("ascii"))


def _keep(message):
    name = secrets.token_hex(16)
    _results[name] = message
    for old in list(_results)[:-_MAX_RESULTS]:
        _results.pop(old, None)
    return name


def _take_result(environ):
    query = urllib.parse.parse_qs(environ.get("QUERY_STRING", ""))
    return _results.pop(query.get("result", [""])[0], None)


def _status(environ):
    result = _take_result(environ)
    state = health.evaluate(time.time())
    installed = release.installed()
    version, updated = installed or (__version__, None)
    parts = []
    if result is not None:
        parts.append(_line(result, ' role="status"'))
    parts.append(_line(state.words))
    if state.state == "working":
        parts.append(_line(words.APPEAR_AT_HOME))
    parts.append(_line(words.status_line(
        words.LAST_UPDATE,
        words.NO_UPDATE_YET if updated is None else _when(updated))))
    parts.append(_line(words.status_line(words.VERSION, version)))
    parts.append(_button("/browser/start", words.START_BROWSER))
    if release.incoming() is not None:
        parts.append(_button("/update", words.UPDATE_NOW))
    parts.append(_button("/go-back", words.GO_BACK))
    return "\n".join(parts)


def _when(seconds):
    """The time at home; the computer's own time zone if that is not known."""
    try:
        zone = zoneinfo.ZoneInfo(config.load()["timezone"])
    except (config.ConfigError, zoneinfo.ZoneInfoNotFoundError, OSError,
            ValueError):
        zone = None
    moment = datetime.datetime.fromtimestamp(seconds, datetime.timezone.utc)
    moment = moment.astimezone(zone)
    return f"{moment.day} {moment:%B %Y, %H:%M}"


def _line(text, attributes=""):
    text = re.sub(r"https?://\w\S*", r'<a href="\g<0>">\g<0></a>',
                  html.escape(text))
    return f"<p{attributes}>{text}</p>"


def _button(path, label):
    return (f'<form method="post" action="{path}">'
            f'<input type="hidden" name="{_FORM_FIELD}" '
            f'value="{_form_secret}">'
            f"<button>{html.escape(label)}</button></form>")


def _answer(start_response, status, body):
    page = _PAGE.format(title=html.escape(words.HOME_INTERNET), body=body)
    data = page.encode("utf-8")
    start_response(status, [*_HEADERS, ("Content-Length", str(len(data)))])
    return [data]
