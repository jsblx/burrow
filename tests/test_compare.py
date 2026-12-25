import json
import subprocess
import sys
from pathlib import Path

import pytest

from burrow import compare, words

REPO = Path(__file__).resolve().parent.parent
A, B = compare.CANDIDATES
MUST = (2, 6, 7, 8, 10)
ALL = range(1, 13)


@pytest.fixture(autouse=True)
def root(monkeypatch, tmp_path):
    monkeypatch.setenv("BURROW_ROOT", str(tmp_path))
    return tmp_path


def results_file(root):
    return root / "var" / "lib" / "burrow" / "compare.json"


def passing(provider, checks, taps=None):
    for number in checks:
        compare.record(provider, number, True, "", taps)


def test_the_twelve_checks():
    assert [(c.id, c.name) for c in compare.CHECKS] == list(enumerate((
        "Join the second phone", "Looks like home", "Speed",
        "Home to another server and back", "Per-app", "Node switched off",
        "Node restarted", "Seven days later", "TV app",
        "Remote browser, owner only", "Home devices unreachable",
        "Idle battery"), start=1))
    assert tuple(c.id for c in compare.CHECKS if c.must_pass) == MUST
    assert all(c.rule for c in compare.CHECKS)


def test_all_checks_are_recorded(root):
    for check in compare.CHECKS:
        compare.record(A, check.id, check.id % 2 == 0, f"note {check.id}",
                       check.id)
    saved = json.loads(results_file(root).read_text(encoding="utf-8"))
    assert saved == [
        {"provider": A, "check_id": n, "passed": n % 2 == 0,
         "note": f"note {n}", "taps": n} for n in ALL]


def test_a_check_done_again_is_appended_and_the_last_counts(root):
    passing(A, MUST)
    compare.record(A, 2, False, "lost it")
    assert len(json.loads(results_file(root).read_text())) == len(MUST) + 1
    assert compare.pick().choice == compare.UNDECIDED


def test_nothing_recorded():
    result = compare.pick()
    assert result.choice == compare.UNDECIDED
    assert result.reason.startswith("neither")


@pytest.mark.parametrize("must", MUST)
def test_neither_qualifies_without_each_must_pass_check(must):
    for name in (A, B):
        passing(name, [n for n in ALL if n != must])
    compare.record(A, must, False, "")
    result = compare.pick()
    assert result.choice == compare.UNDECIDED
    assert f"{A}: {must}." in result.reason
    assert result.reason.endswith(f"{B}: {must}")


@pytest.mark.parametrize("winner, loser", [(A, B), (B, A)])
def test_only_one_qualifies_even_with_fewer_passes(winner, loser):
    passing(winner, MUST, taps=50)
    passing(loser, [n for n in ALL if n != 2], taps=1)
    assert compare.pick() == (winner, "")


@pytest.mark.parametrize("winner, loser", [(A, B), (B, A)])
def test_more_passes_wins_before_fewer_taps(winner, loser):
    passing(winner, ALL, taps=9)
    passing(loser, MUST, taps=0)
    assert compare.pick() == (winner, "")


@pytest.mark.parametrize("winner, loser", [(A, B), (B, A)])
def test_fewer_total_taps_breaks_a_tie(winner, loser):
    passing(winner, ALL, taps=2)
    passing(loser, ALL, taps=2)
    compare.record(loser, 1, True, "", 3)
    assert compare.pick() == (winner, "")


@pytest.mark.parametrize("taps", [None, 4])
def test_still_tied(taps):
    passing(A, ALL, taps)
    passing(B, ALL, taps)
    assert compare.pick() == (compare.UNDECIDED, words.REASON_TIED)


def test_uneven_tap_counts_do_not_decide():
    passing(A, ALL, taps=5)
    passing(B, ALL)
    assert compare.pick() == (compare.UNDECIDED, words.REASON_TAPS_UNEVEN)


def test_the_fake_choice_is_never_picked():
    passing("fake", ALL)
    assert compare.pick().choice == compare.UNDECIDED


@pytest.mark.parametrize("args, message", [
    (("other", 1, True, ""), words.FAILED_RESULT_CHOICE),
    ((A, 0, True, ""), words.FAILED_RESULT_NUMBER),
    ((A, 13, True, ""), words.FAILED_RESULT_NUMBER),
    ((A, True, True, ""), words.FAILED_RESULT_NUMBER),
    ((A, 1, "no", ""), words.FAILED_RESULT_ANSWER),
    ((A, 1, True, None), words.FAILED_RESULT_NOTE),
    ((A, 1, True, "", -1), words.FAILED_RESULT_TAPS),
])
def test_a_wrong_result_is_not_saved(root, args, message):
    with pytest.raises(compare.CompareError) as error:
        compare.record(*args)
    assert str(error.value) == message
    assert not results_file(root).exists()


@pytest.mark.parametrize("content", ["{", "{}", "[1]", '[{"provider": 1}]'])
def test_a_damaged_file_is_reported_and_kept(root, content):
    path = results_file(root)
    path.parent.mkdir(parents=True)
    path.write_text(content)
    for call in (compare.pick, lambda: compare.record(A, 1, True, "")):
        with pytest.raises(compare.CompareError) as error:
            call()
        assert str(error.value) == words.FAILED_RESULTS_DAMAGED
    assert path.read_text() == content


def burrow(*args):
    return subprocess.run(
        [sys.executable, "-m", "burrow", "compare", *args],
        cwd=REPO, capture_output=True, text=True,
    )


def test_commands(root):
    for number in MUST:
        done = burrow("record", A, str(number), "yes", "fine", "--taps", "3")
        assert (done.returncode, done.stdout) == (0, "Worked\n")
    assert burrow("record", A, "3", "no", "slow one").returncode == 0
    saved = json.loads(results_file(root).read_text())
    assert (saved[0]["taps"], saved[-1]["passed"], saved[-1]["note"]) == (
        3, False, "slow one")
    picked = burrow("pick")
    assert (picked.returncode, picked.stdout) == (0, f"Choice: {A}\nWorked\n")


def test_commands_say_undecided_and_refuse_bad_values():
    undecided = burrow("pick")
    assert undecided.returncode == 0
    assert undecided.stdout.startswith("Undecided: neither")
    bad = burrow("record", A, "two", "yes", "")
    assert (bad.returncode, bad.stdout) == (
        1, words.FAILED_RESULT_NUMBER + "\n")


@pytest.mark.parametrize("args", [
    ("record", A, "1", "maybe", ""),
    ("record", A, "1", "yes"),
    ("record", A, "1", "yes", "", "--taps"),
    ("record", A, "1", "yes", "", "--other", "1"),
])
def test_commands_typed_wrongly_print_usage(root, args):
    result = burrow(*args)
    assert (result.returncode, result.stderr) == (2, words.USAGE + "\n")
    assert not results_file(root).exists()
