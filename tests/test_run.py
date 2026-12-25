import json
import os
import sys
import time

import pytest

from burrow.run import Result, run
from faketool import make_tool


@pytest.fixture
def tools(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    return tmp_path


def logged(tools, name):
    lines = (tools / f"{name}.log").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]


def test_output_exit_code_and_log(tools):
    make_tool(tools, "vpntool", {
        ("status",): ("all good\n", 0),
        ("status", "--json"): ('{"up": false}', 3),
    })
    assert run(["vpntool", "status"]) == Result(0, "all good\n", "")
    assert run(["vpntool", "status", "--json", "x"]) == Result(
        3, '{"up": false}', "")
    assert logged(tools, "vpntool") == [["status"], ["status", "--json", "x"]]


def test_unmatched_call_fails_and_is_logged(tools):
    make_tool(tools, "vpntool", {("status",): ("", 0)})
    result = run(["vpntool", "leave"])
    assert (result.code, result.out) == (1, "")
    assert "no rule" in result.err
    assert logged(tools, "vpntool") == [["leave"]]


def test_no_shell(tools):
    make_tool(tools, "vpntool", {(): ("", 0)})
    args = ["a b", "$HOME", "; exit 9", "two\nlines", ""]
    assert run(["vpntool", *args]).code == 0
    assert logged(tools, "vpntool") == [args]


def test_input_and_stderr():
    code = ("import sys; sys.stderr.write('warn'); "
            "sys.stdout.write(sys.stdin.read())")
    assert run([sys.executable, "-c", code], input="key") == Result(
        0, "key", "warn")
    assert run([sys.executable, "-c", code]) == Result(0, "", "warn")


def test_undecodable_output_does_not_raise():
    code = "import sys; sys.stdout.buffer.write(bytes([255]))"
    assert run([sys.executable, "-c", code]) == Result(0, "\ufffd", "")


def test_missing_program(tools):
    result = run(["burrow-no-such-program"])
    assert (result.code, result.out) == (127, "")
    assert "burrow-no-such-program" in result.err


def test_timeout():
    start = time.monotonic()
    result = run([sys.executable, "-c", "import time; time.sleep(60)"],
                 timeout=0.5)
    assert (result.code, result.out) == (124, "")
    assert "timed out" in result.err
    assert time.monotonic() - start < 30


def test_output_that_is_not_captured(capfd):
    code = ("import sys; print('out'); print('warn', file=sys.stderr); "
            "sys.exit(3)")
    assert run([sys.executable, "-c", code], timeout=None,
               capture=False) == Result(3, "", "")
    assert capfd.readouterr() == ("out\n", "warn\n")
