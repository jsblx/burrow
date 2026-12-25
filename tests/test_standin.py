import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from burrow import standin, words
from faketool import make_tool

REPO = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"
KEY = "tskey-auth-s3cret"


@pytest.fixture(autouse=True)
def root(tmp_path, monkeypatch):
    # set_up changes BURROW_ROOT; this puts it back after each test.
    monkeypatch.setenv("BURROW_ROOT", str(tmp_path / "unused"))
    return tmp_path / "node"


def never(question):
    raise AssertionError("asked for a key")


def refused(root, *args, **kwargs):
    with pytest.raises(standin.StandinError) as error:
        standin.set_up(root, *args, **kwargs)
    return str(error.value)


def setup_file(root):
    return root / "boot" / "firmware" / "burrow-setup.json"


def contents(root):
    return {path: path.read_bytes()
            for path in root.rglob("*") if path.is_file()}


def test_creates_the_tree_and_works(root):
    assert standin.set_up(root, ask=never).state == "working"
    for folder in ("boot/firmware", "etc/burrow", "var/lib/burrow/incoming",
                   "opt/burrow/releases"):
        assert (root / folder).is_dir()
    assert os.environ["BURROW_ROOT"] == str(root)


def test_a_second_run_changes_nothing_and_leaves_no_key(root):
    standin.set_up(root)
    before = contents(root)
    assert standin.set_up(root, ask=never).state == "working"
    assert contents(root) == before
    assert not setup_file(root).exists()


def test_a_second_run_reports_how_the_node_is_now(root):
    standin.set_up(root)
    state = root / "var/lib/burrow/fake-vpn.json"
    saved = json.loads(state.read_text())
    state.write_text(json.dumps({**saved, "down": True}))
    assert standin.set_up(root).code == 3


def test_a_real_choice_asks_for_the_key(root, tmp_path, monkeypatch):
    running = (FIXTURES / "tailscale" / "running.json").read_text()
    make_tool(tmp_path, "tailscale", {
        ("up",): ("", 0), ("set",): ("", 0),
        ("status", "--json"): (running, 0)})
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    asked = []

    def ask(question):
        asked.append(question)
        return KEY

    standin.set_up(root, "tailscale", ask)
    assert asked == [words.STEP_KEY + " "]
    calls = (tmp_path / "tailscale.log").read_text().splitlines()
    assert f"--auth-key={KEY}" in json.loads(calls[0])
    assert not setup_file(root).exists()
    for data in contents(root).values():
        assert KEY.encode() not in data
    # Set up already: the key is not asked for again.
    standin.set_up(root, "tailscale", never)


def test_a_wrong_key_is_refused(root):
    assert refused(root, "tailscale", lambda q: "nonsense") == (
        words.FAILED_SETUP_KEY)
    assert not setup_file(root).exists()


def test_no_key_typed_is_refused(root):
    def ask(question):
        raise EOFError

    assert refused(root, "tailscale", ask) == words.FAILED_SETUP_KEY


def test_a_failed_first_start_can_be_run_again(root):
    (root / "var/lib/burrow").mkdir(parents=True)
    state = root / "var/lib/burrow/fake-vpn.json"
    state.write_text("damaged")
    assert refused(root) == words.FAILED_DETAILS_DAMAGED
    state.unlink()
    assert standin.set_up(root).state == "working"
    assert not setup_file(root).exists()


def test_a_folder_set_up_with_another_choice_is_refused(root):
    standin.set_up(root)
    assert refused(root, "tailscale", never) == (
        words.FAILED_STANDIN_OTHER_CHOICE)


def test_an_unknown_choice_makes_nothing(root):
    assert refused(root, "other", never) == words.FAILED_STANDIN_CHOICE
    assert not root.exists()


@pytest.mark.parametrize("folder", ["", "/", "//", "/usr/.."])
def test_the_real_computer_is_never_used(folder):
    assert refused(folder) == words.FAILED_STANDIN_FOLDER


def test_a_file_is_not_a_folder(root):
    root.write_text("")
    assert refused(root) == words.FAILED_STANDIN_FOLDER


def cli(*args, cwd):
    done = subprocess.run(
        [sys.executable, "-m", "burrow", *args], cwd=cwd,
        env={**os.environ, "PYTHONPATH": str(REPO)},
        capture_output=True, text=True, timeout=60)
    return done.returncode, done.stdout, done.stderr


def test_command_takes_a_relative_folder_and_defaults_to_fake(tmp_path):
    assert cli("standin", "--root", "node", cwd=tmp_path) == (
        0, f"{words.WORKED}\n{words.WORKING}\n", "")
    assert (tmp_path / "node/var/lib/burrow/first-start.done").exists()


def test_command_says_why_it_failed(tmp_path):
    assert cli("standin", "--root", "/", cwd=tmp_path) == (
        1, f"{words.FAILED_STANDIN_FOLDER}\n", "")


@pytest.mark.parametrize("args", [
    (), ("--provider", "fake"), ("--root",), ("--root", "a", "extra"),
    ("--roo", "a")])
def test_wrong_command_line_prints_usage(args, tmp_path):
    assert cli("standin", *args, cwd=tmp_path) == (2, "", words.USAGE + "\n")
    assert list(tmp_path.iterdir()) == []
