"""The systemd units in system/, and the commands they start."""
import configparser
import json
import os
import shlex
import time
from pathlib import Path

import pytest

from burrow import (__main__, browser, config, light, release, restart,
                    statuspage, vpn, words)
from faketool import make_tool

SYSTEM = Path(__file__).resolve().parent.parent / "system"
SERVICES = ["burrow-browser", "burrow-checkin", "burrow-first-start",
            "burrow-light", "burrow-status", "burrow-viewer", "burrow-watch"]
TIMERS = ["burrow-checkin", "burrow-watch"]
UNITS = ([f"{name}.service" for name in SERVICES]
         + [f"{name}.timer" for name in TIMERS])
BURROW = ["/usr/bin/python3", "-m", "burrow"]
OWNER = "100.64.0.7"


@pytest.fixture(autouse=True)
def root(tmp_path, monkeypatch):
    folder = tmp_path / "root"
    folder.mkdir()
    monkeypatch.setenv("BURROW_ROOT", str(folder))
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    return folder


@pytest.fixture
def served(monkeypatch):
    calls = []
    monkeypatch.setattr(statuspage, "serve",
                        lambda host, port: calls.append((host, port)))
    return calls


def read(name):
    parser = configparser.ConfigParser(strict=False, interpolation=None)
    parser.optionxform = str  # systemd's keys have capitals
    parser.read_string((SYSTEM / name).read_text(encoding="utf-8"))
    return parser


def logged(tmp_path, name):
    log = tmp_path / f"{name}.log"
    if not log.exists():
        return []
    return [json.loads(line)
            for line in log.read_text(encoding="utf-8").splitlines()]


def join_node(owner_devices=()):
    config.save({"provider": "fake", "node_name": "home-1",
                 "timezone": "Europe/Helsinki", "checkin_url": "",
                 "owner_devices": list(owner_devices)})
    vpn.get("fake").join("fake-key")


def write(root, name, text):
    target = root / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


# The units themselves.

def test_the_units_are_all_there():
    found = sorted(path.name for path in SYSTEM.iterdir()
                   if path.suffix in (".service", ".timer"))
    assert found == sorted(UNITS)


@pytest.mark.parametrize("name", SERVICES)
def test_service_has_the_required_keys(name):
    unit = read(f"{name}.service")
    service = unit["Service"]
    assert unit["Unit"]["Description"]
    assert service["ExecStart"]
    assert service["NoNewPrivileges"] == "true"
    # So that an update or "Go back" changes what is run.
    assert service["Environment"] == "PYTHONPATH=/opt/burrow/current"
    if service.get("Type") != "oneshot":
        assert service["Restart"] in ("always", "on-failure")


@pytest.mark.parametrize("name", TIMERS)
def test_timer_has_the_required_keys(name):
    unit = read(f"{name}.timer")
    assert unit["Unit"]["Description"]
    assert unit["Timer"]["OnBootSec"]
    assert unit["Timer"]["OnUnitActiveSec"]
    assert unit["Install"]["WantedBy"] == "timers.target"


@pytest.mark.parametrize("name", TIMERS)
def test_timer_starts_an_existing_service(name):
    target = read(f"{name}.timer")["Timer"]["Unit"]
    assert target == f"{name}.service"
    assert (SYSTEM / target).is_file()
    assert read(target)["Service"]["Type"] == "oneshot"


@pytest.mark.parametrize("name,every", [("checkin", "1h"), ("watch", "5min")])
def test_how_often_the_timers_run(name, every):
    assert read(f"burrow-{name}.timer")["Timer"]["OnUnitActiveSec"] == every


def test_first_start_runs_once_the_network_is_up():
    unit = read("burrow-first-start.service")
    assert unit["Service"]["Type"] == "oneshot"
    assert unit["Unit"]["After"] == "network-online.target"
    assert unit["Unit"]["Wants"] == "network-online.target"


def test_light_and_status_are_always_started_again():
    for name in ("burrow-light.service", "burrow-status.service"):
        unit = read(name)
        assert unit["Service"]["Restart"] == "always"
        assert unit["Unit"]["StartLimitIntervalSec"] == "0"


@pytest.mark.parametrize("name", ["first-start", "light", "status"])
def test_started_at_power_on(name):
    unit = read(f"burrow-{name}.service")
    assert unit["Install"]["WantedBy"] == "multi-user.target"


@pytest.mark.parametrize("part", ["browser", "viewer"])
def test_remote_browser_is_only_started_on_demand(part):
    unit = read(f"burrow-{part}.service")
    assert "Install" not in unit
    assert shlex.split(unit["Service"]["ExecStart"]) == [
        *BURROW, "browser-run", part]
    assert shlex.split(unit["Service"]["ExecStartPre"]) == [
        *BURROW, "browser-check", part]


def test_the_browser_units_are_the_ones_burrow_starts():
    assert all((SYSTEM / unit).is_file() for unit in browser._UNITS)


def test_the_services_restarted_after_an_update_are_those_left_running():
    running = [f"{name}.service" for name in SERVICES
               if read(f"{name}.service")["Service"].get("Restart") == "always"]
    assert sorted(release._SERVICES) == running


# Every ExecStart names a command that exists.

def is_a_command(argv, capsys):
    __main__.main(argv, sleep=lambda seconds: None)
    return words.USAGE not in capsys.readouterr().err


@pytest.mark.parametrize("name", SERVICES)
def test_every_command_in_a_unit_exists(name, monkeypatch, served, capsys):
    # The temporary node is not set up; these keep the rest from really running.
    monkeypatch.setattr(light, "play", lambda cycles, sleep: None)
    monkeypatch.setattr(restart, "reboot", lambda: None)
    service = read(f"{name}.service")["Service"]
    lines = [value for key, value in service.items() if key.startswith("Exec")]
    assert lines
    for line in lines:
        argv = shlex.split(line)
        assert argv[:3] == BURROW
        assert is_a_command(argv[3:], capsys), line


@pytest.mark.parametrize("argv", [
    ["nonsense"], ["light"], ["watch", "x"], ["status-page", "x"],
    ["browser-run"], ["browser-run", "other"], ["browser-check", "other"]])
def test_a_command_that_does_not_exist_is_noticed(argv, capsys):
    assert not is_a_command(argv, capsys)


# watch

def lose_the_connection(root):
    """A node that has had no connection for more than 30 minutes."""
    join_node()
    write(root, "var/lib/burrow/fake-vpn.json",
          json.dumps({"joined": True, "exit_on": True, "down": True}))
    write(root, "var/lib/burrow/first-start.done", "done\n")
    write(root, "proc/uptime", "100000.0 0.0\n")
    write(root, "var/lib/burrow/restart.json", json.dumps(
        {"problem_since": time.time() - 1801, "restarted": None}))


def leave_a_session(root, age):
    write(root, "var/lib/burrow/browser/session.json",
          json.dumps({"last_seen": time.time() - age}))


def test_watch_on_a_quiet_node_does_nothing(tmp_path, capsys):
    make_tool(tmp_path, "systemctl", {(): ("", 0)})
    assert __main__.main(["watch"]) == 0
    assert capsys.readouterr().out == "Worked\n"
    assert logged(tmp_path, "systemctl") == []


def test_watch_stops_an_idle_browser_and_restarts(root, tmp_path):
    make_tool(tmp_path, "systemctl", {(): ("", 0)})
    lose_the_connection(root)
    leave_a_session(root, 1801)
    assert __main__.main(["watch"]) == 0
    assert logged(tmp_path, "systemctl") == [
        ["stop", "burrow-browser.service", "burrow-viewer.service"],
        ["reboot"]]
    assert not (root / "var/lib/burrow/browser/session.json").exists()


def test_watch_leaves_a_browser_in_use(root, tmp_path):
    make_tool(tmp_path, "systemctl", {(): ("", 0)})
    leave_a_session(root, 60)
    assert __main__.main(["watch"]) == 0
    assert logged(tmp_path, "systemctl") == []


def test_watch_checks_for_a_restart_when_the_browser_will_not_stop(
        root, tmp_path, capsys):
    make_tool(tmp_path, "systemctl", {("stop",): ("", 1), ("reboot",): ("", 0)})
    lose_the_connection(root)
    leave_a_session(root, 1801)
    assert __main__.main(["watch"]) == 1
    assert capsys.readouterr().out == words.FAILED_BROWSER_STOP + "\n"
    assert logged(tmp_path, "systemctl")[-1] == ["reboot"]


# status-page

def test_status_page_is_served_on_the_private_address(served):
    join_node()
    assert __main__.main(["status-page"]) == 0
    assert served == [("100.64.0.1", 80)]


def test_status_page_waits_for_setup(served, capsys):
    assert __main__.main(["status-page"]) == 1
    assert capsys.readouterr().out == words.FAILED_SETTINGS_MISSING + "\n"
    config.save({"provider": "fake", "node_name": "home-1",
                 "timezone": "Europe/Helsinki", "checkin_url": ""})
    assert __main__.main(["status-page"]) == 1
    assert capsys.readouterr().out == words.FAILED_NOT_SET_UP + "\n"
    assert served == []


def test_status_page_that_cannot_listen(monkeypatch, capsys):
    def refuse(host, port):
        raise OSError("address in use")

    monkeypatch.setattr(statuspage, "serve", refuse)
    join_node()
    assert __main__.main(["status-page"]) == 1
    assert capsys.readouterr().out == words.FAILED_SHARE + "\n"


# browser-run and browser-check

@pytest.mark.parametrize("part,setting", [
    ("browser", "BROWSER_COMMAND"), ("viewer", "VIEWER_COMMAND")])
def test_browser_part_runs_the_command_from_the_file(
        root, tmp_path, part, setting):
    tool = make_tool(tmp_path, "program", {(): ("", 3)})
    write(root, "etc/burrow/browser.env",
          f"# a note\n\n{setting}={shlex.quote(str(tool))} --size=1 'two words'\n")
    assert __main__.main(["browser-check", part]) == 0
    assert logged(tmp_path, "program") == []  # checking runs nothing
    assert __main__.main(["browser-run", part]) == 3
    assert logged(tmp_path, "program") == [["--size=1", "two words"]]


@pytest.mark.parametrize("content", [
    None, "", "BROWSER_COMMAND=\n", "# BROWSER_COMMAND=true\n",
    "VIEWER_COMMAND=true\n", "BROWSER_COMMAND=burrow-no-such-program\n",
    "BROWSER_COMMAND=true 'unfinished\n", "BROWSER_COMMAND=\udcff\n"])
@pytest.mark.parametrize("command", ["browser-check", "browser-run"])
def test_browser_part_without_a_usable_command(
        root, content, command, capsys):
    if content is not None:
        (root / "etc/burrow").mkdir(parents=True)
        (root / "etc/burrow/browser.env").write_bytes(
            content.encode("utf-8", "surrogateescape"))
    assert __main__.main([command, "browser"]) == 1
    assert capsys.readouterr().out == words.FAILED_BROWSER_COMMAND + "\n"


@pytest.mark.parametrize("part", ["browser", "viewer"])
def test_the_file_as_shipped_has_no_commands(root, part):
    write(root, "etc/burrow/browser.env",
          (SYSTEM / "browser.env").read_text(encoding="utf-8"))
    with pytest.raises(browser.BrowserError):
        browser.command(part)


# The running services are started again after an update or "Go back".

RESTART = ["--on-active=10", "--timer-property=AccuracySec=1s",
           "systemctl", "try-restart",
           "burrow-light.service", "burrow-status.service"]


def two_releases(root):
    for version in ("1.0", "1.1"):
        (root / "opt/burrow/releases" / version).mkdir(parents=True)
    (root / "opt/burrow/current").symlink_to("releases/1.1")
    (root / "opt/burrow/previous").symlink_to("releases/1.0")


def install_units(root):
    for name in release._SERVICES:
        write(root, f"etc/systemd/system/{name}", "")


def go_back_on_the_page():
    environ = {"REQUEST_METHOD": "POST", "PATH_INFO": "/go-back",
               "REMOTE_ADDR": OWNER, "HTTP_X_BURROW": "1"}
    statuspage.app(environ, lambda status, headers: None)


def go_back_on_the_command_line():
    __main__.main(["go-back"])


@pytest.mark.parametrize("go_back", [
    go_back_on_the_page, go_back_on_the_command_line])
def test_a_switch_restarts_the_running_services(root, tmp_path, go_back):
    make_tool(tmp_path, "systemd-run", {(): ("", 0)})
    two_releases(root)
    install_units(root)
    go_back()
    assert logged(tmp_path, "systemd-run") == [RESTART]


@pytest.mark.parametrize("go_back", [
    go_back_on_the_page, go_back_on_the_command_line])
def test_no_switch_no_restart(root, tmp_path, go_back):
    make_tool(tmp_path, "systemd-run", {(): ("", 0)})
    install_units(root)
    go_back()  # there is no earlier version
    assert logged(tmp_path, "systemd-run") == []


def test_no_restart_where_the_services_are_not_installed(root, tmp_path):
    make_tool(tmp_path, "systemd-run", {(): ("", 0)})
    two_releases(root)
    go_back_on_the_command_line()
    assert logged(tmp_path, "systemd-run") == []


@pytest.mark.parametrize("update", ["page", "command line"])
def test_an_update_restarts_the_running_services(
        root, tmp_path, monkeypatch, update):
    make_tool(tmp_path, "systemd-run", {(): ("", 0)})
    install_units(root)
    write(root, "var/lib/burrow/incoming/new.tar.gz", "")
    monkeypatch.setattr(release, "install",
                        lambda archive: release.Outcome(True, words.WORKED))
    if update == "page":
        statuspage.app({"REQUEST_METHOD": "POST", "PATH_INFO": "/update",
                        "HTTP_X_BURROW": "1"}, lambda status, headers: None)
    else:
        __main__.main(["update", "new.tar.gz"])
    assert logged(tmp_path, "systemd-run") == [RESTART]
