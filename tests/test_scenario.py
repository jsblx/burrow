"""One story of a stand-in node, from setup to the remote browser going idle.

Everything is in a temporary folder, with the fake VPN, a fake systemctl and a
fake openssl. Any use of the network, here or in a program started from here,
is refused and written down.
"""
import html
import io
import json
import os
import re
import socket
import subprocess
import sys
import tarfile
from pathlib import Path

from burrow import browser, config, health, restart, statuspage, words
from faketool import make_tool

REPO = Path(__file__).resolve().parent.parent
OWNER = "100.64.0.7"
UNITS = ["burrow-browser.service", "burrow-viewer.service"]
START = 1_800_000_000

_GUARD = """\
import socket as _socket


def _no_network(*args, **kwargs):
    with open({log!r}, "a") as out:
        out.write("network used\\n")
    raise OSError("the story must not use the network")


_socket.socket.connect = _no_network
_socket.socket.connect_ex = _no_network
_socket.socket.sendto = _no_network
_socket.getaddrinfo = _no_network
"""


class Story:
    def __init__(self, tmp_path, monkeypatch):
        self.root = tmp_path / "root"
        self.tools = tmp_path / "tools"
        self.network_log = tmp_path / "network.log"
        self.guard = _GUARD.format(log=str(self.network_log))
        self.packed = 0

        self.tools.mkdir()
        make_tool(self.tools, "systemctl", {
            ("reboot",): ("", 0),
            ("start", *UNITS): ("", 0),
            ("stop", *UNITS): ("", 0),
        })
        make_tool(self.tools, "openssl", {("dgst",): ("Verified OK\n", 0)})
        monkeypatch.setenv(
            "PATH", f"{self.tools}{os.pathsep}{os.environ['PATH']}")

        # Python programs started from here load this as they start.
        guard = tmp_path / "guard"
        guard.mkdir()
        (guard / "sitecustomize.py").write_text(self.guard, encoding="utf-8")
        monkeypatch.setenv("PYTHONPATH", str(guard))

        def no_network(*args, **kwargs):
            self.network_log.write_text("network used\n")
            raise OSError("the story must not use the network")

        for name in ("connect", "connect_ex", "sendto"):
            monkeypatch.setattr(socket.socket, name, no_network)
        monkeypatch.setattr(socket, "getaddrinfo", no_network)

        # Unset, so that the first command has only --root to go by.
        monkeypatch.delenv("BURROW_ROOT", raising=False)

    def command(self, *args):
        done = subprocess.run(
            [sys.executable, "-m", "burrow", *args],
            cwd=REPO, capture_output=True, text=True, timeout=60)
        return done.returncode, done.stdout, done.stderr

    def set_down(self, down):
        path = self.root / "var/lib/burrow/fake-vpn.json"
        state = json.loads(path.read_text(encoding="utf-8"))
        state["down"] = down
        path.write_text(json.dumps(state), encoding="utf-8")

    def minute(self, number):
        """What a timer would do, `number` minutes into the story."""
        now = START + number * 60
        return restart.check(health.evaluate(now), now)

    def systemctl_calls(self):
        log = self.tools / "systemctl.log"
        if not log.exists():
            return []
        return [json.loads(line) for line in log.read_text().splitlines()]

    def deliver(self, version, healthy=True):
        """Put a signed release, made from this code, where updates arrive."""
        files = {
            f"burrow/{path.relative_to(REPO / 'burrow').as_posix()}":
                path.read_text(encoding="utf-8")
            for path in (REPO / "burrow").rglob("*.py")}
        files["VERSION"] = f"{version}\n"
        # The health check starts the release without our PYTHONPATH.
        files["burrow/__init__.py"] = self.guard + files["burrow/__init__.py"]
        if not healthy:
            files["burrow/__main__.py"] = "import sys\nsys.exit(1)\n"
        incoming = self.root / "var/lib/burrow/incoming"
        archive = incoming / f"burrow-{version}.tar.gz"
        with tarfile.open(archive, "w:gz") as tar:
            for name, text in files.items():
                data = text.encode("utf-8")
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
        Path(f"{archive}.sig").write_bytes(b"signature")
        # The status page takes the newest file.
        self.packed += 1
        os.utime(archive, (START + self.packed, START + self.packed))

    def links(self):
        home = self.root / "opt/burrow"
        return tuple(
            os.readlink(home / name) if (home / name).is_symlink() else None
            for name in ("current", "previous"))


def request(method, path, query="", **extra):
    """Ask the status page; return (status, headers, body)."""
    sent = {}

    def start_response(status, headers):
        sent.update(status=status, headers=dict(headers))

    environ = {"REQUEST_METHOD": method, "PATH_INFO": path,
               "QUERY_STRING": query, **extra}
    body = b"".join(statuspage.app(environ, start_response)).decode("utf-8")
    return sent["status"], sent["headers"], body


def press(path):
    """Press a button as the owner and return the result line it shows."""
    status, headers, _ = request(
        "POST", path, REMOTE_ADDR=OWNER, HTTP_X_BURROW="1")
    assert status == "303 See Other"
    _, _, body = request("GET", "/", headers["Location"].split("?", 1)[1])
    line = re.search(r'<p role="status">(.*?)</p>', body, re.DOTALL).group(1)
    return html.unescape(re.sub(r"<[^>]*>", "", line))


def test_the_network_guard_bites(tmp_path, monkeypatch):
    story = Story(tmp_path, monkeypatch)
    attempt = "import socket; socket.create_connection(('127.0.0.1', 9))"
    done = subprocess.run([sys.executable, "-c", attempt],
                          capture_output=True, text=True, timeout=60)
    assert "must not use the network" in done.stderr
    assert story.network_log.exists()
    story.network_log.unlink()
    try:
        socket.create_connection(("127.0.0.1", 9))
    except OSError:
        pass
    assert story.network_log.exists()


def test_the_story(tmp_path, monkeypatch):
    story = Story(tmp_path, monkeypatch)
    root = story.root

    # Setup, first start, working.
    assert story.command("standin", "--root", str(root),
                         "--provider", "fake") == (
        0, f"{words.WORKED}\n{words.WORKING}\n", "")
    monkeypatch.setenv("BURROW_ROOT", str(root))
    assert (root / "var/lib/burrow/first-start.done").exists()
    assert not (root / "boot/firmware/burrow-setup.json").exists()
    for path in root.rglob("*"):
        assert path.is_dir() or b"fake-standin" not in path.read_bytes()
    assert story.command("health") == (0, f"{words.WORKING}\n", "")

    # The provider is marked down: problem 3.
    story.set_down(True)
    state = health.evaluate(START)
    assert (state.state, state.code) == ("problem", 3)
    assert story.command("health") == (
        1, f"{words.FAILED_NO_CONNECTION}\n", "")

    # No restart before 30 minutes, one at 30 minutes.
    assert [story.minute(n) for n in range(30)] == ["wait"] * 30
    assert restart.check(health.evaluate(START), START + 1799) == "wait"
    assert story.systemctl_calls() == []
    assert story.minute(30) == "restart"
    assert story.systemctl_calls() == [["reboot"]]

    # None again within 24 hours, although it stays down.
    day = 24 * 60
    assert {story.minute(n) for n in range(31, 30 + day)} == {"wait"}
    last_second = START + 30 * 60 + 86399
    assert restart.check(health.evaluate(last_second), last_second) == "wait"
    assert story.systemctl_calls() == [["reboot"]]
    # It was only the limit that held it back.
    assert story.minute(30 + day) == "restart"
    assert story.systemctl_calls() == [["reboot"], ["reboot"]]

    # The provider is back: working.
    story.set_down(False)
    assert story.command("health") == (0, f"{words.WORKING}\n", "")
    assert story.minute(31 + day) == "wait"

    # A first release, so that there is one to fall back to.
    story.deliver("1.0")
    assert press("/update") == words.WORKED
    assert story.links() == ("releases/1.0", None)

    # A release whose health check fails is reverted.
    story.deliver("1.1", healthy=False)
    assert press("/update") == words.FAILED_UPDATE_REVERTED
    assert story.links() == ("releases/1.0", None)
    assert not (root / "opt/burrow/releases/1.1").exists()

    # A good release, then go back.
    story.deliver("1.2")
    assert press("/update") == words.WORKED
    assert story.links() == ("releases/1.2", "releases/1.0")
    assert press("/go-back") == words.WORKED
    assert story.links() == ("releases/1.0", "releases/1.2")

    # An owner starts the browser.
    config.save({**config.load(), "owner_devices": [OWNER]})
    shown = press("/browser/start")
    assert shown.startswith(
        "Worked. Open http://burrow-standin.fake:6080 and use this password: ")
    assert story.systemctl_calls()[-1] == ["start", *UNITS]
    session = root / "var/lib/burrow/browser/session.json"
    profile = root / "var/lib/burrow/browser/profile"
    assert profile.is_dir()

    # Idle for 30 minutes, it stops; not a second sooner.
    seen = json.loads(session.read_text(encoding="utf-8"))["last_seen"]
    browser.reap(seen + 1799)
    assert session.exists()
    assert story.systemctl_calls()[-1] == ["start", *UNITS]
    browser.reap(seen + 1800)
    assert not session.exists()
    assert not profile.exists()

    assert story.systemctl_calls() == [
        ["reboot"], ["reboot"], ["start", *UNITS], ["stop", *UNITS]]
    assert not story.network_log.exists()
