import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from burrow import config, setup_tool, vpn, words

REPO = Path(__file__).resolve().parent.parent
GB = 10**9
HEX = "0123456789abcdefABCDEF" + "0" * 42
CARD = {"removable": True, "size_bytes": 32 * GB, "mounted_system": False}
GOOD = {
    "provider": "fake",
    "key": "fake-secret",
    "node_name": "home-1",
    "timezone": "Europe/Helsinki",
    "checkin_url": "https://example.invalid/ping",
    "label": "MAIN",
}


@pytest.fixture(autouse=True)
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("BURROW_ROOT", str(tmp_path))
    return tmp_path


@pytest.fixture
def card(root):
    folder = root / "card"
    folder.mkdir()
    return folder


def names(folder):
    return sorted(path.name for path in folder.iterdir())


def setup_file(folder):
    return json.loads(
        (folder / "burrow-setup.json").read_text(encoding="utf-8"))


def assert_plain_failure(text):
    assert re.fullmatch(r"Didn't work: [^\n]+?\. [^\n]+\.", text)


GOOD_KEYS = [
    ("fake", "fake-1"),
    ("tailscale", "tskey-auth-kAbc123-XyZ"),
    ("nordvpn", HEX),
]


@pytest.mark.parametrize("provider, key", GOOD_KEYS)
@pytest.mark.parametrize("wrap", ["{}", "  {}\n", "\t{}\r\n"])
def test_good_key(provider, key, wrap):
    assert setup_tool.check_key(provider, wrap.format(key)) == (
        True, words.KEY_LOOKS_RIGHT)


def test_every_provider_has_a_key_check():
    assert {provider for provider, _ in GOOD_KEYS} == set(vpn.PROVIDERS)


@pytest.mark.parametrize("provider, key", [
    ("fake", ""),
    ("fake", "fake-"),
    ("fake", "real-1"),
    ("fake", None),
    ("tailscale", ""),
    ("tailscale", "tskey-auth-"),
    ("tailscale", "tskey-api-abc"),
    ("tailscale", "x tskey-auth-abc"),
    ("tailscale", "tskey-auth-abc def"),
    ("tailscale", "fake-1"),
    ("nordvpn", ""),
    ("nordvpn", HEX[:-1]),
    ("nordvpn", HEX + "0"),
    ("nordvpn", "g" + HEX[1:]),
    ("nordvpn", "tskey-auth-abc"),
])
def test_bad_key(provider, key):
    ok, message = setup_tool.check_key(provider, key)
    assert ok is False
    assert_plain_failure(message)
    if key:
        assert key not in message


def test_key_for_unknown_provider():
    assert setup_tool.check_key("other", "fake-1") == (
        False, words.FAILED_CHOICE_UNKNOWN)


@pytest.mark.parametrize("size", [1, 32 * GB, 256 * GB])
def test_safe_card(size):
    assert setup_tool.card_is_safe({**CARD, "size_bytes": size}) == (
        True, words.CARD_IS_SAFE)


@pytest.mark.parametrize("change, message", [
    ({"removable": False}, words.FAILED_CARD),
    ({"size_bytes": 256 * GB + 1}, words.FAILED_CARD_TOO_BIG),
    ({"size_bytes": 2000 * GB}, words.FAILED_CARD_TOO_BIG),
    ({"mounted_system": True}, words.FAILED_CARD_SYSTEM),
    ({"removable": None}, words.FAILED_CARD),
    ({"size_bytes": None}, words.FAILED_CARD_SIZE_UNKNOWN),
    ({"size_bytes": 0}, words.FAILED_CARD_SIZE_UNKNOWN),
    ({"mounted_system": None}, words.FAILED_CARD_SYSTEM),
])
def test_unsafe_card(change, message):
    assert setup_tool.card_is_safe({**CARD, **change}) == (False, message)
    assert_plain_failure(message)


@pytest.mark.parametrize("field", CARD)
def test_card_with_a_missing_fact_is_refused(field):
    device = {k: v for k, v in CARD.items() if k != field}
    assert setup_tool.card_is_safe(device)[0] is False


def test_prepare_main(card):
    setup_tool.prepare(card, **{**GOOD, "key": " fake-secret\n"})
    assert names(card) == ["BURROW-MAIN.txt", "burrow-setup.json"]
    assert setup_file(card) == {
        "provider": "fake",
        "key": "fake-secret",
        "node_name": "home-1",
        "timezone": "Europe/Helsinki",
        "checkin_url": "https://example.invalid/ping",
    }
    marker = (card / "BURROW-MAIN.txt").read_text(encoding="utf-8")
    assert "MAIN" in marker
    assert "secret" not in marker


def test_prepare_spare(card):
    setup_tool.prepare(card, **{**GOOD, "label": "SPARE"})
    assert names(card) == ["BURROW-SPARE.txt", "burrow-setup.json"]
    assert setup_file(card)["node_name"] == "home-1-spare"


def test_prepared_settings_can_be_saved_and_the_key_joins(card):
    # What first start will do with the file.
    setup_tool.prepare(card, **{**GOOD, "label": "SPARE"})
    data = setup_file(card)
    key = data.pop("key")
    config.save(data)
    provider = vpn.get(data["provider"])
    provider.join(key)
    assert provider.status().name == "home-1-spare"


def test_card_can_be_prepared_again_with_the_other_label(card):
    (card / "other.txt").write_text("kept", encoding="utf-8")
    setup_tool.prepare(card, **GOOD)
    setup_tool.prepare(card, **{**GOOD, "label": "SPARE"})
    assert names(card) == [
        "BURROW-SPARE.txt", "burrow-setup.json", "other.txt"]


def test_longest_name_for_a_spare(card):
    name = "a" * 24
    setup_tool.prepare(card, **{**GOOD, "node_name": name, "label": "SPARE"})
    assert setup_file(card)["node_name"] == name + "-spare"
    with pytest.raises(setup_tool.SetupError) as error:
        setup_tool.prepare(
            card, **{**GOOD, "node_name": name + "a", "label": "SPARE"})
    assert str(error.value) == words.FAILED_SPARE_NAME


@pytest.mark.parametrize("label", ["MAIN", "SPARE"])
@pytest.mark.parametrize("change", [
    {"provider": "other"},
    {"key": "wrong"},
    {"node_name": "My Home"},
    {"node_name": None},
    {"timezone": ""},
    {"checkin_url": "http://example.invalid"},
])
def test_prepare_refuses_bad_details_and_writes_nothing(card, label, change):
    with pytest.raises(setup_tool.SetupError) as error:
        setup_tool.prepare(card, **{**GOOD, "label": label, **change})
    assert_plain_failure(str(error.value))
    assert names(card) == []


@pytest.mark.parametrize("label", ["", "main", "../x", None])
def test_prepare_refuses_other_labels(card, label):
    with pytest.raises(setup_tool.SetupError) as error:
        setup_tool.prepare(card, **{**GOOD, "label": label})
    assert str(error.value) == words.FAILED_LABEL
    assert names(card) == []


def test_missing_folder_is_not_created(root):
    with pytest.raises(setup_tool.SetupError) as error:
        setup_tool.prepare(root / "card", **GOOD)
    assert str(error.value) == words.FAILED_CARD_MISSING
    assert names(root) == []


def test_empty_folder_name_is_not_the_current_folder(card, monkeypatch):
    monkeypatch.chdir(card)
    with pytest.raises(setup_tool.SetupError) as error:
        setup_tool.prepare("", **GOOD)
    assert str(error.value) == words.FAILED_CARD_MISSING
    assert names(card) == []


def test_failed_write_leaves_no_key_behind(card, monkeypatch):
    def full(*args):
        raise OSError("card full")
    monkeypatch.setattr(os, "replace", full)
    with pytest.raises(setup_tool.SetupError) as error:
        setup_tool.prepare(card, **GOOD)
    assert str(error.value) == words.FAILED_CARD_WRITE
    assert names(card) == []


def test_folder_outside_the_root_is_taken_under_it(root):
    folder = root / "media" / "card"
    folder.mkdir(parents=True)
    setup_tool.prepare("/media/card", **GOOD)
    assert "burrow-setup.json" in names(folder)


def test_every_step_has_both_outcomes():
    steps = setup_tool.steps()
    assert steps
    for step in steps:
        assert step.text.endswith(".")
        assert re.fullmatch(r"Worked\. [^\n]+\.", step.worked)
        assert_plain_failure(step.didnt_work)
    assert len({step.text for step in steps}) == len(steps)


def test_steps_do_the_main_card_before_the_spare():
    texts = [step.text for step in setup_tool.steps()]
    assert texts.index(words.STEP_KEY) == 0
    assert (texts.index(words.STEP_PREPARE_MAIN)
            < texts.index(words.STEP_SWAP)
            < texts.index(words.STEP_PREPARE_SPARE))


def cli(*args, cwd=REPO):
    return subprocess.run(
        [sys.executable, "-m", "burrow", "setup", *args], cwd=cwd,
        env={**os.environ, "PYTHONPATH": str(REPO)},
        capture_output=True, text=True,
    )


ARGS = ("--provider", "fake", "--key", "fake-secret", "--node-name", "home-1",
        "--timezone", "Europe/Helsinki")


def test_command(card):
    result = cli("--dir", str(card), *ARGS, "--label", "SPARE",
                 "--checkin-url", "https://example.invalid/ping")
    assert (result.returncode, result.stdout, result.stderr) == (
        0, "Worked\n", "")
    assert names(card) == ["BURROW-SPARE.txt", "burrow-setup.json"]
    assert setup_file(card)["node_name"] == "home-1-spare"
    assert setup_file(card)["checkin_url"] == "https://example.invalid/ping"


def test_command_takes_a_relative_folder_and_no_checkin(root, card):
    result = cli("--dir", "card", *ARGS, "--label", "MAIN", cwd=root)
    assert result.returncode == 0
    assert setup_file(card)["checkin_url"] == ""


def test_command_failure_is_plain(root):
    result = cli("--dir", str(root / "none"), *ARGS, "--label", "MAIN")
    assert (result.returncode, result.stdout, result.stderr) == (
        1, words.FAILED_CARD_MISSING + "\n", "")


@pytest.mark.parametrize("args", [
    (),
    ("--dir", "card"),
    ("--dir", "card", *ARGS, "--label"),
    ("--dir", "card", *ARGS, "--label", "MAIN", "extra"),
    ("--dir", "card", *ARGS, "--label", "MAIN", "--other", "x"),
])
def test_wrong_command_prints_usage(args):
    result = cli(*args)
    assert (result.returncode, result.stdout, result.stderr) == (
        2, "", words.USAGE + "\n")
