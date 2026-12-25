import io
import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

from burrow import paths, release, words
from faketool import make_tool

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def root(tmp_path, monkeypatch):
    folder = tmp_path / "root"
    folder.mkdir()
    monkeypatch.setenv("BURROW_ROOT", str(folder))
    return folder


def yes(*args):
    return True


def no(*args):
    return False


def broken(*args):
    raise RuntimeError("boom")


def pack(root, version, extra=(), files=None):
    """Make an archive; `extra` holds (TarInfo, bytes) added as they are."""
    if files is None:
        files = {"VERSION": f"{version}\n", "burrow/code.py": f"# {version}\n"}
    archive = root / f"burrow-{version}.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        for name, text in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(text.encode())
            tar.addfile(info, io.BytesIO(text.encode()))
        for info, data in extra:
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return archive


def install(root, version, verify=yes, health_check=yes):
    return release.install(pack(root, version), verify, health_check)


def home(root):
    return root / "opt" / "burrow"


def links(root):
    return tuple(
        os.readlink(home(root) / name) if (home(root) / name).is_symlink()
        else None for name in ("current", "previous"))


def tree(root):
    """Everything under opt/burrow: folders, files with content, links."""
    found = {}
    for path in home(root).rglob("*"):
        name = path.relative_to(home(root)).as_posix()
        if path.is_symlink():
            found[name] = ("link", os.readlink(path))
        elif path.is_file():
            found[name] = ("file", path.read_bytes())
        else:
            found[name] = ("folder", None)
    return found


def releases(root):
    return sorted(path.name for path in (home(root) / "releases").iterdir())


def test_first_install(root):
    assert install(root, "1.0") == (True, "Worked")
    assert links(root) == ("releases/1.0", None)
    code = home(root) / "current" / "burrow" / "code.py"
    assert code.read_text() == "# 1.0\n"
    assert releases(root) == ["1.0"]


def test_update_keeps_the_old_release_as_previous(root):
    install(root, "1.0")
    seen = []

    def verify(archive):
        seen.append((archive, links(root)))
        return True

    def health_check():
        seen.append(links(root))
        return True

    assert install(root, "1.1", verify, health_check).ok
    assert links(root) == ("releases/1.1", "releases/1.0")
    # Verified before the switch, health-checked after it.
    assert seen == [
        (root / "burrow-1.1.tar.gz", ("releases/1.0", None)),
        ("releases/1.1", "releases/1.0")]


def test_archive_made_with_dot_names(root):
    archive = pack(root, "1.0", files={"./VERSION": "1.0\n", "./burrow/a": ""})
    assert release.install(archive, yes, yes).ok
    assert (home(root) / "current" / "burrow" / "a").exists()


@pytest.mark.parametrize("verify", [no, broken, lambda archive: None])
def test_verify_refusal_changes_nothing(root, verify):
    refused = (False, words.FAILED_UPDATE_REFUSED)
    assert install(root, "1.0", verify) == refused
    assert not home(root).exists()
    install(root, "1.0")
    before = tree(root)
    assert install(root, "1.1", verify) == refused
    assert tree(root) == before


@pytest.mark.parametrize("health_check", [no, broken])
def test_failed_health_check_reverts(root, health_check):
    install(root, "1.0")
    install(root, "1.1")
    before = tree(root)
    outcome = install(root, "1.2", yes, health_check)
    assert not outcome.ok
    assert "Failed, nothing changed" in outcome.message
    assert tree(root) == before


def test_failed_first_install_leaves_no_links(root):
    assert not install(root, "1.0", yes, no).ok
    assert links(root) == (None, None)
    assert releases(root) == []


def test_interrupted_health_check_reverts(root):
    install(root, "1.0")
    before = tree(root)

    def interrupt():
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        install(root, "1.1", yes, interrupt)
    assert tree(root) == before


def test_failed_switch_reverts(root, monkeypatch):
    install(root, "1.0")
    before = tree(root)
    point = release._point

    def fail(name, text):
        if text == "releases/1.1":
            raise OSError("no space")
        point(name, text)

    monkeypatch.setattr(release, "_point", fail)
    assert install(root, "1.1").message == words.FAILED_UPDATE_REVERTED
    assert tree(root) == before


def test_says_so_when_the_old_version_cannot_be_put_back(root, monkeypatch):
    install(root, "1.0")

    def fail(links):
        raise OSError("no space")

    monkeypatch.setattr(release, "_restore", fail)
    assert install(root, "1.1", yes, no) == (False, words.FAILED_UPDATE_STUCK)


def link(kind, target):
    info = tarfile.TarInfo("burrow/link")
    info.type = kind
    info.linkname = target
    return info


@pytest.mark.parametrize("member", [
    tarfile.TarInfo("/etc/evil"),
    tarfile.TarInfo("../evil"),
    tarfile.TarInfo("burrow/../../evil"),
    link(tarfile.SYMTYPE, "/etc"),
    link(tarfile.LNKTYPE, "../../evil"),
    link(tarfile.FIFOTYPE, ""),
], ids=lambda member: member.name + member.linkname)
def test_unsafe_archive_is_rejected(root, member):
    install(root, "1.0")
    archive = pack(root, "1.1", extra=[(member, b"")])
    before = sorted(root.rglob("*")), tree(root)
    assert release.install(archive, yes, yes) == (
        False, words.FAILED_UPDATE_UNUSABLE)
    assert (sorted(root.rglob("*")), tree(root)) == before


@pytest.mark.parametrize("files", [
    {"burrow/a": ""}, {"sub/VERSION": "1.1"}, {"VERSION": ""},
    {"VERSION": ".."}, {"VERSION": "../../evil"}, {"VERSION": "/evil"},
    {"VERSION": ".work-1"}, {"VERSION": "1.1\n1.2"}, {"VERSION": "é"},
])
def test_archive_without_a_proper_version_is_rejected(root, files):
    install(root, "1.0")
    before = tree(root)
    archive = pack(root, "bad", files=files)
    assert release.install(archive, yes, yes) == (
        False, words.FAILED_UPDATE_UNUSABLE)
    assert tree(root) == before


@pytest.mark.parametrize("damage", [
    lambda data: b"not an archive", lambda data: data[:len(data) // 2],
    lambda data: b""])
def test_damaged_archive_changes_nothing(root, damage):
    install(root, "1.0")
    before = tree(root)
    archive = pack(root, "1.1")
    archive.write_bytes(damage(archive.read_bytes()))
    assert not release.install(archive, yes, yes).ok
    assert tree(root) == before


def test_same_file_twice_changes_nothing(root):
    install(root, "1.0")
    before = tree(root)
    archive = pack(root, "1.1", extra=[(tarfile.TarInfo("VERSION"), b"1.1")])
    assert release.install(archive, yes, yes) == (False, words.FAILED_UPDATE)
    assert tree(root) == before


def test_missing_archive(root):
    assert release.install("no-such-file", yes, yes) == (
        False, words.FAILED_UPDATE_MISSING)


def test_special_permissions_are_not_taken_over(root):
    tool = tarfile.TarInfo("burrow/tool")
    tool.mode = 0o6777
    release.install(pack(root, "1.0", extra=[(tool, b"")]), yes, yes)
    current = home(root) / "current"
    assert (current / "burrow/tool").stat().st_mode & 0o7777 == 0o755
    assert (current / "VERSION").stat().st_mode & 0o7777 == 0o644
    assert current.stat().st_mode & 0o7777 == 0o755


def test_version_in_use_is_not_installed_again(root):
    install(root, "1.0")
    install(root, "1.1")
    before = tree(root)
    assert install(root, "1.1") == (False, words.FAILED_UPDATE_SAME)
    assert tree(root) == before


@pytest.mark.parametrize("healthy", [True, False])
def test_update_again_after_going_back(root, healthy):
    install(root, "1.0")
    install(root, "1.1")
    release.go_back()
    before = tree(root)
    archive = pack(root, "1.1", files={"VERSION": "1.1", "new": ""})
    outcome = release.install(archive, yes, lambda: healthy)
    assert outcome.ok is healthy
    if healthy:
        assert links(root) == ("releases/1.1", "releases/1.0")
        assert (home(root) / "current" / "new").exists()
        assert releases(root) == ["1.0", "1.1"]
    else:
        assert tree(root) == before


def test_go_back_twice_returns_to_the_start(root):
    install(root, "1.0")
    install(root, "1.1")
    before = tree(root)
    assert release.go_back() == (True, "Worked")
    assert links(root) == ("releases/1.0", "releases/1.1")
    assert release.go_back() == (True, "Worked")
    assert tree(root) == before


def test_go_back_without_a_previous_release(root):
    nothing = (False, words.FAILED_NO_PREVIOUS)
    assert release.go_back() == nothing
    install(root, "1.0")
    before = tree(root)
    assert release.go_back() == nothing
    assert tree(root) == before
    # A link that leads nowhere must not be switched to.
    (home(root) / "previous").symlink_to("releases/0.9")
    assert release.go_back() == nothing
    assert links(root)[0] == "releases/1.0"


def test_failed_go_back_changes_nothing(root, monkeypatch):
    install(root, "1.0")
    install(root, "1.1")
    before = tree(root)
    point = release._point

    def fail(name, text):
        if (name, text) == ("previous", "releases/1.1"):
            raise OSError("no space")
        point(name, text)

    monkeypatch.setattr(release, "_point", fail)
    assert release.go_back() == (False, words.FAILED_GO_BACK)
    assert tree(root) == before


def test_pruning_keeps_the_three_newest(root):
    for version in ("1.0", "1.1", "1.2"):
        install(root, version)
    assert releases(root) == ["1.0", "1.1", "1.2"]
    install(root, "1.3")
    assert releases(root) == ["1.1", "1.2", "1.3"]


def test_pruning_never_deletes_current_or_previous(root):
    for version in ("1.0", "1.1", "1.2"):
        install(root, version)
    # Make the release that is about to be `previous` look the oldest.
    os.utime(home(root) / "releases" / "1.2", (1, 1))
    install(root, "1.3")
    assert links(root) == ("releases/1.3", "releases/1.2")
    assert releases(root) == ["1.1", "1.2", "1.3"]


def test_pruning_clears_what_a_power_cut_left(root):
    install(root, "1.0")
    (home(root) / "releases" / ".work-x" / "new").mkdir(parents=True)
    install(root, "1.1")
    assert releases(root) == ["1.0", "1.1"]


def test_signature_is_checked_with_the_trusted_key(root, tmp_path, monkeypatch):
    tools = tmp_path / "tools"
    tools.mkdir()
    monkeypatch.setenv("PATH", str(tools))
    archive = root / "a.tar.gz"
    assert release.signature_is_good(archive) is False  # no openssl
    make_tool(tools, "openssl", {("dgst",): ("Verified OK\n", 0)})
    assert release.signature_is_good(archive) is True
    make_tool(tools, "openssl", {("dgst",): ("Verification failure\n", 1)})
    assert release.signature_is_good(archive) is False
    calls = (tools / "openssl.log").read_text().splitlines()
    assert json.loads(calls[0]) == [
        "dgst", "-sha256", "-verify",
        str(paths.p("etc/burrow/release-key.pem")),
        "-signature", f"{archive}.sig", str(archive)]


def cli(*args):
    done = subprocess.run([sys.executable, "-m", "burrow", *args],
                          cwd=REPO, capture_output=True, text=True)
    return done.returncode, done.stdout, done.stderr


def test_commands(root, tmp_path, monkeypatch):
    make_tool(tmp_path, "openssl", {(): ("", 0)})
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")

    def archive(version, code):
        # The health check must run the new release's code, not this one's.
        return str(pack(root, version, files={
            "VERSION": version, "burrow/__init__.py": "",
            "burrow/__main__.py":
                f"import sys\nsys.exit({code} if sys.argv[1:] == ['health']"
                " else 9)\n"}))

    assert cli("update", archive("1.0", 0)) == (0, "Worked\n", "")
    assert cli("go-back") == (1, words.FAILED_NO_PREVIOUS + "\n", "")
    assert cli("update", archive("1.1", 1)) == (
        1, words.FAILED_UPDATE_REVERTED + "\n", "")
    assert links(root) == ("releases/1.0", None)
    assert cli("update", archive("1.2", 0)) == (0, "Worked\n", "")
    assert cli("go-back") == (0, "Worked\n", "")
    assert links(root) == ("releases/1.0", "releases/1.2")


@pytest.mark.parametrize("args", [
    ("update",), ("update", "a", "b"), ("go-back", "extra")])
def test_wrong_command_line_prints_usage(args):
    assert cli(*args) == (2, "", words.USAGE + "\n")
