import subprocess
import sys
from pathlib import Path

import pytest

from burrow import paths

REPO = Path(__file__).resolve().parent.parent


def burrow(*args):
    return subprocess.run(
        [sys.executable, "-m", "burrow", *args],
        cwd=REPO, capture_output=True, text=True,
    )


def test_version():
    result = burrow("version")
    assert (result.returncode, result.stdout, result.stderr) == (0, "0.1.0\n", "")


@pytest.mark.parametrize("args", [(), ("nonsense",), ("version", "extra")])
def test_unknown_command_prints_one_line_usage(args):
    result = burrow(*args)
    assert result.returncode == 2
    assert result.stdout == ""
    assert result.stderr.startswith("usage:")
    assert len(result.stderr.splitlines()) == 1


def test_root_defaults_to_slash(monkeypatch):
    monkeypatch.delenv("BURROW_ROOT", raising=False)
    assert paths.root() == Path("/")


@pytest.mark.parametrize("parts", [("etc", "burrow"), ("/etc", "burrow")])
def test_p_lands_under_temp_root(monkeypatch, tmp_path, parts):
    monkeypatch.setenv("BURROW_ROOT", str(tmp_path))
    assert paths.p(*parts) == tmp_path / "etc" / "burrow"
