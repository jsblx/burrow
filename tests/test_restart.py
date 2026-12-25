import json

import pytest

from burrow import restart
from burrow.health import Health
from burrow.run import Result

NOW = 1_800_000_000
DAY = 86400
OFFLINE = Health("problem", 3, "")
WORKING = Health("working", 0, "")


@pytest.fixture(autouse=True)
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("BURROW_ROOT", str(tmp_path))
    return tmp_path


@pytest.fixture(autouse=True)
def reboots(monkeypatch):
    done = []
    monkeypatch.setattr(restart, "reboot", lambda: done.append(True))
    return done


def record(root):
    path = root / "var/lib/burrow/restart.json"
    return json.loads(path.read_text(encoding="utf-8"))


def put(root, name, text):
    target = root / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def every_minute(first, last, health=OFFLINE):
    return [restart.check(health, t) for t in range(first, last + 1, 60)]


def test_no_restart_before_30_minutes(root, reboots):
    assert set(every_minute(NOW, NOW + 1740)) == {"wait"}
    assert restart.check(OFFLINE, NOW + 1799) == "wait"
    assert reboots == []
    assert record(root) == {"problem_since": NOW, "restarted": None}


def test_one_restart(root, reboots):
    answers = every_minute(NOW, NOW + 3 * 3600)
    assert answers.index("restart") == 30
    assert answers.count("restart") == 1
    assert reboots == [True]
    assert record(root)["restarted"] == NOW + 1800


def test_no_second_restart_within_24_hours(reboots):
    every_minute(NOW, NOW + 1800)
    first = NOW + 1800
    every_minute(first + 60, first + DAY - 60)
    assert restart.check(OFFLINE, first + DAY - 1) == "wait"
    assert reboots == [True]
    assert restart.check(OFFLINE, first + DAY) == "restart"
    assert reboots == [True, True]


@pytest.mark.parametrize("other", [
    WORKING,
    Health("starting", 0, ""),
    Health("problem", 2, ""),
    Health("problem", 4, ""),
])
def test_timer_resets_when_health_changes(root, reboots, other):
    every_minute(NOW, NOW + 1740)
    assert restart.check(other, NOW + 1770) == "wait"
    assert record(root)["problem_since"] is None
    assert set(every_minute(NOW + 1800, NOW + 3540)) == {"wait"}
    assert restart.check(OFFLINE, NOW + 3600) == "restart"
    assert reboots == [True]


def test_time_switched_off_does_not_count(root, reboots):
    restart.check(OFFLINE, NOW)
    put(root, "proc/uptime", "90.0 90.0\n")
    later = NOW + 3 * DAY
    assert restart.check(OFFLINE, later) == "wait"
    put(root, "proc/uptime", "1890.0 90.0\n")
    assert restart.check(OFFLINE, later + 1800) == "restart"
    assert reboots == [True]


def test_clock_going_back_starts_the_timer_again(root):
    restart.check(OFFLINE, NOW)
    assert restart.check(OFFLINE, NOW - 5000) == "wait"
    assert record(root)["problem_since"] == NOW - 5000


@pytest.mark.parametrize("text", [
    "", "{broken", "[]", "{}",
    '{"problem_since": "x", "restarted": null}',
    '{"problem_since": null, "restarted": NaN}',
])
def test_damaged_record_allows_no_restart_for_a_day(root, reboots, text):
    put(root, "var/lib/burrow/restart.json", text)
    assert set(every_minute(NOW, NOW + 3600)) == {"wait"}
    assert record(root)["restarted"] == NOW
    assert reboots == []


def test_no_restart_if_it_cannot_be_recorded(reboots, monkeypatch):
    restart.check(OFFLINE, NOW)

    def fail(*args):
        raise OSError("read-only")

    monkeypatch.setattr(restart.os, "replace", fail)
    assert restart.check(OFFLINE, NOW + 1800) == "wait"
    assert reboots == []


def test_healthy_node_writes_nothing(root):
    restart.check(WORKING, NOW)
    assert not (root / "var").exists()


def test_reboot_goes_through_the_runner(monkeypatch):
    monkeypatch.undo()
    calls = []

    def fake(argv):
        calls.append(argv)
        return Result(0, "", "")

    monkeypatch.setattr(restart, "run", fake)
    restart.reboot()
    assert calls == [["systemctl", "reboot"]]
