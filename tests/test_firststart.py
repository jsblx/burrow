import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from burrow import config, firststart, health, setup_tool, vpn, words
from burrow.vpn.fake import FakeProvider

REPO = Path(__file__).resolve().parent.parent
KEY = "fake-s3cret-key"
SETUP = {
    "provider": "fake",
    "key": KEY,
    "node_name": "home-1",
    "timezone": "Europe/Helsinki",
    "checkin_url": "https://example.invalid/ping",
}


@pytest.fixture(autouse=True)
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("BURROW_ROOT", str(tmp_path))
    write_setup(tmp_path, SETUP)
    return tmp_path


def setup_file(root):
    return root / "boot" / "firmware" / "burrow-setup.json"


def marker(root):
    return root / "var" / "lib" / "burrow" / "first-start.done"


def write_setup(root, setup):
    setup_file(root).parent.mkdir(parents=True, exist_ok=True)
    setup_file(root).write_text(json.dumps(setup), encoding="utf-8")


def files_with(root, text):
    return [path for path in root.rglob("*")
            if path.is_file() and text.encode() in path.read_bytes()]


def snapshot(root):
    return {path: (path.read_bytes(), path.stat().st_mtime_ns)
            for path in root.rglob("*") if path.is_file()}


def assert_finished(root):
    assert marker(root).exists()
    assert not setup_file(root).exists()
    assert files_with(root, KEY) == []
    assert health.evaluate(0).state == "working"


def cli():
    return subprocess.run(
        [sys.executable, "-m", "burrow", "first-start"],
        cwd=REPO, capture_output=True, text=True,
    )


def test_success(root):
    assert files_with(root, KEY) == [setup_file(root)]
    assert firststart.run_first_start() == words.WORKED
    assert_finished(root)
    expected = {k: v for k, v in SETUP.items() if k != "key"}
    assert config.load() == {**expected, "owner_devices": []}


def test_reads_what_the_setup_tool_writes(root):
    setup_tool.prepare("/boot/firmware", "fake", KEY, "home-2",
                       "Europe/Helsinki", "", "MAIN")
    assert firststart.run_first_start() == words.WORKED
    assert_finished(root)
    assert vpn.get("fake").status().name == "home-2"


def test_second_run_is_a_no_op(root):
    firststart.run_first_start()
    write_setup(root, {**SETUP, "node_name": "other"})
    before = snapshot(root)
    assert firststart.run_first_start() == "already"
    assert snapshot(root) == before


def test_bad_key_can_be_retried(root):
    bad = "wrong-s3cret-key"
    write_setup(root, {**SETUP, "key": bad})
    before = setup_file(root).read_bytes()
    for _ in range(2):
        assert firststart.run_first_start() == words.FAILED_SETUP_KEY
        assert not marker(root).exists()
        assert setup_file(root).read_bytes() == before
        assert files_with(root, bad) == [setup_file(root)]

    write_setup(root, SETUP)
    assert firststart.run_first_start() == words.WORKED
    assert_finished(root)


def test_exit_failure_can_be_retried(root, monkeypatch):
    def fail(self, on):
        raise vpn.VpnError(words.FAILED_SWITCH)

    with monkeypatch.context() as patch:
        patch.setattr(FakeProvider, "set_exit", fail)
        assert firststart.run_first_start() == words.FAILED_SWITCH
    assert not marker(root).exists()
    assert files_with(root, KEY) == [setup_file(root)]
    assert firststart.run_first_start() == words.WORKED
    assert_finished(root)


def test_key_is_overwritten_in_place_before_deleting(root):
    # A second name for the same file shows what deleting leaves on the card.
    left = root / "left-on-card"
    os.link(setup_file(root), left)
    size = left.stat().st_size
    assert firststart.run_first_start() == words.WORKED
    assert_finished(root)
    assert left.stat().st_size == size
    assert json.loads(left.read_text(encoding="utf-8")) == {
        k: v for k, v in SETUP.items() if k != "key"}


@pytest.mark.parametrize("left", ["nothing", "no key", "half written"])
def test_finishes_after_a_power_cut_once_joined(root, monkeypatch, left):
    def power_cut(path):
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(firststart, "_write_marker", power_cut)
        with pytest.raises(KeyboardInterrupt):
            firststart.run_first_start()
    assert not setup_file(root).exists()
    if left == "no key":
        write_setup(root, {k: v for k, v in SETUP.items() if k != "key"})
    elif left == "half written":
        setup_file(root).write_text('{"provider": "fa' + KEY)
    assert firststart.run_first_start() == words.WORKED
    assert_finished(root)


@pytest.mark.parametrize("content, message", [
    (None, words.FAILED_SETUP_FILE_MISSING),
    ("{broken", words.FAILED_SETUP_FILE_DAMAGED),
    ("[]", words.FAILED_SETUP_FILE_DAMAGED),
    (json.dumps({**SETUP, "key": ""}), words.FAILED_SETUP_KEY),
    (json.dumps({**SETUP, "key": 5}), words.FAILED_SETUP_KEY),
    (json.dumps({"key": KEY}), words.failed_setting_missing("provider")),
    (json.dumps({**SETUP, "provider": "other"}),
     words.failed_setting_wrong("provider", words.RULE_CHOICE)),
])
def test_unusable_setup_file(root, content, message):
    if content is None:
        setup_file(root).unlink()
    else:
        setup_file(root).write_text(content, encoding="utf-8")
    assert firststart.run_first_start() == message
    assert not marker(root).exists()
    if content is not None:
        assert setup_file(root).read_text(encoding="utf-8") == content


@pytest.mark.parametrize("blocked", ["etc", "var"])
def test_unwritable_disk_keeps_the_key_for_a_retry(root, blocked):
    (root / blocked).write_text("in the way", encoding="utf-8")
    assert firststart.run_first_start() == words.FAILED_SETUP_SAVE
    assert files_with(root, KEY) == [setup_file(root)]
    (root / blocked).unlink()
    assert firststart.run_first_start() == words.WORKED
    assert_finished(root)


def test_command(root):
    write_setup(root, {**SETUP, "key": "wrong-key"})
    result = cli()
    assert (result.returncode, result.stdout, result.stderr) == (
        1, words.FAILED_SETUP_KEY + "\n", "")
    write_setup(root, SETUP)
    for _ in range(2):
        result = cli()
        assert (result.returncode, result.stdout, result.stderr) == (
            0, "Worked\n", "")
    assert_finished(root)


def test_failed_marker_write_leaves_no_marker(root, monkeypatch):
    real = os.fsync

    def disk_full(number):
        if marker(root).exists():
            raise OSError("disk full")
        real(number)

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", disk_full)
        assert firststart.run_first_start() == words.FAILED_SETUP_SAVE
    assert not marker(root).exists()
    assert firststart.run_first_start() == words.WORKED
    assert_finished(root)
