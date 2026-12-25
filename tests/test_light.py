import subprocess
import sys
from pathlib import Path

import pytest

from burrow import __main__, config, health, light, vpn, words

REPO = Path(__file__).resolve().parent.parent
LED = Path("sys/class/leds/ACT")
ON, OFF = (True, 0.2), (False, 0.2)
PAUSE = (False, 1.5)


@pytest.fixture(autouse=True)
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("BURROW_ROOT", str(tmp_path))
    return tmp_path


def add_led(root):
    """A light as the system offers it: both files exist already."""
    (root / LED).mkdir(parents=True)
    (root / LED / "trigger").write_text("mmc0", encoding="ascii")
    (root / LED / "brightness").write_text("255", encoding="ascii")


def read(root, name):
    return (root / LED / name).read_text(encoding="ascii")


def state(name, code=0):
    return health.Health(name, code, "")


def test_starting_pattern():
    assert light.pattern(state("starting")) == [(True, 1.0), (False, 1.0)]


def test_working_pattern():
    assert light.pattern(state("working")) == [(True, 2.0)]


@pytest.mark.parametrize("code, steps", [
    (1, [ON, OFF, PAUSE]),
    (2, [ON, OFF, ON, OFF, PAUSE]),
    (3, [ON, OFF, ON, OFF, ON, OFF, PAUSE]),
    (4, [ON, OFF, ON, OFF, ON, OFF, ON, OFF, PAUSE]),
    (5, [ON, OFF, ON, OFF, ON, OFF, ON, OFF, ON, OFF, PAUSE]),
])
def test_problem_pattern(code, steps):
    assert light.pattern(state("problem", code)) == steps


def test_apply_writes_brightness(root):
    add_led(root)
    light.apply((True, 0.2))
    assert read(root, "brightness") == "1"
    light.apply((False, 0.2))
    assert read(root, "brightness") == "0"


def test_trigger_is_turned_off_first_and_only_once(root, monkeypatch):
    add_led(root)
    writes = []
    real = light._write

    def record(path, text):
        writes.append((path.relative_to(root), text))
        return real(path, text)

    monkeypatch.setattr(light, "_write", record)
    light.apply((True, 1.0))
    light.apply((False, 1.0))
    assert writes == [(LED / "trigger", "none"), (LED / "brightness", "1"),
                      (LED / "brightness", "0")]
    assert read(root, "trigger") == "none"


def test_missing_light_is_ignored_and_nothing_is_created(root):
    light.apply((True, 1.0))
    assert list(root.iterdir()) == []


@pytest.mark.parametrize("present", ["trigger", "brightness"])
def test_one_missing_file_does_not_stop_the_other(root, present):
    (root / LED).mkdir(parents=True)
    (root / LED / present).write_text("", encoding="ascii")
    light.apply((True, 1.0))
    assert [p.name for p in (root / LED).iterdir()] == [present]
    assert read(root, present) == {"trigger": "none", "brightness": "1"}[present]


def test_command_plays_the_cycles_with_the_given_sleep(root):
    add_led(root)
    (root / "proc").mkdir()
    (root / "proc/uptime").write_text("30.0 30.0\n", encoding="ascii")
    seen = []

    def sleep(seconds):
        seen.append((read(root, "brightness"), seconds))

    assert __main__.main(["light", "--cycles", "2"], sleep=sleep) == 0
    assert seen == [("1", 1.0), ("0", 1.0)] * 2


def test_each_cycle_follows_the_health_of_that_moment(root):
    config.save({"provider": "fake", "node_name": "home-1",
                 "timezone": "Europe/Helsinki", "checkin_url": ""})
    (root / "var/lib/burrow").mkdir(parents=True)
    (root / "var/lib/burrow/first-start.done").write_text("", encoding="ascii")
    provider = vpn.get("fake")
    provider.join("fake-k")
    provider.set_exit(True)
    seen = []

    def sleep(seconds):
        seen.append(seconds)
        provider.set_exit(False)

    light.play(2, sleep)
    assert seen == [2.0] + [0.2] * 8 + [1.5]


def command(*args):
    return subprocess.run(
        [sys.executable, "-m", "burrow", "light", *args],
        cwd=REPO, capture_output=True, text=True,
    )


def test_command_without_a_light_does_not_crash():
    # No cycles, so the real sleep is never called.
    result = command("--cycles", "0")
    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")
    seen = []
    assert __main__.main(["light", "--cycles", "1"], sleep=seen.append) == 0
    assert seen


@pytest.mark.parametrize("args", [
    (), ("--cycles",), ("--cycles", "two"), ("--cycles", "-1"),
    ("--cycles", "1", "extra"),
])
def test_wrong_command_line_prints_usage(args):
    result = command(*args)
    assert (result.returncode, result.stdout) == (2, "")
    assert result.stderr == words.USAGE + "\n"
