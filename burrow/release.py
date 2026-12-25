"""burrow's own releases: install a new one, or go back to the one before.

Under opt/burrow/ each release has its folder, releases/<version>, and the
links `current` and `previous` say which one is used and which was used before.
"""
import os
import re
import shutil
import sys
import tarfile
import tempfile
import zlib
from pathlib import PurePosixPath
from typing import NamedTuple

from burrow import paths, words
from burrow.run import run

_HOME = "opt/burrow"
_KEY = "etc/burrow/release-key.pem"
_INCOMING = "var/lib/burrow/incoming"
_KEEP = 3
# The services that stay running, so keep the old code until started again.
_SERVICES = ("burrow-light.service", "burrow-status.service")
_UNIT_FOLDER = "etc/systemd/system"
# Long enough for the status page to say how it went before it is stopped.
_RESTART_DELAY = 10
_CHECK_TIMEOUT = 120
# No leading dot: those names are for work folders in releases/.
_VERSION = re.compile(r"[0-9A-Za-z][0-9A-Za-z.+-]{0,63}")
_BAD_ARCHIVE = (OSError, EOFError, ValueError, tarfile.TarError, zlib.error)


class Outcome(NamedTuple):
    ok: bool
    message: str  # from burrow.words


class _Unusable(ValueError):
    """The archive is not a release that may be unpacked."""


def signature_is_good(archive):
    """True if <archive>.sig is a signature of it by the trusted key.

    Without the key, the signature or the openssl program the answer is False.
    """
    return run(["openssl", "dgst", "-sha256", "-verify", str(paths.p(_KEY)),
                "-signature", f"{archive}.sig", str(archive)],
               timeout=_CHECK_TIMEOUT).code == 0


def current_is_healthy():
    """Ask the code that `current` points to, not the code running now."""
    return run(["env", f"PYTHONPATH={_link('current')}",
                sys.executable, "-P", "-m", "burrow", "health"],
               timeout=_CHECK_TIMEOUT).code == 0


def install(archive_path, verify=signature_is_good,
            health_check=current_is_healthy):
    """Switch to the release in the archive, or leave everything as it was."""
    archive = paths.under_root(archive_path)
    if not archive.is_file():
        return Outcome(False, words.FAILED_UPDATE_MISSING)
    if not _says_yes(verify, archive):
        return Outcome(False, words.FAILED_UPDATE_REFUSED)
    try:
        with tarfile.open(archive, "r:gz") as tar:
            version, members = _checked(tar)
            if version == _release("current"):
                return Outcome(False, words.FAILED_UPDATE_SAME)
            _releases().mkdir(parents=True, exist_ok=True)
            work = tempfile.TemporaryDirectory(
                dir=_releases(), prefix=".work-", ignore_cleanup_errors=True)
            with work as folder:
                new = paths.under_root(folder) / "new"
                _unpack(tar, members, new)
                # A power cut after the switch must not find half-written files.
                os.sync()
                outcome = _switch_to(version, new, health_check)
    except _Unusable:
        return Outcome(False, words.FAILED_UPDATE_UNUSABLE)
    except _BAD_ARCHIVE:
        return Outcome(False, words.FAILED_UPDATE)
    if outcome.ok:
        _prune()
    return outcome


def go_back():
    """Swap `current` and `previous`."""
    current, previous = _release("current"), _release("previous")
    if previous is None or previous == current:
        return Outcome(False, words.FAILED_NO_PREVIOUS)
    before = _links()
    try:
        _point("current", f"releases/{previous}")
        if current is not None:
            _point("previous", f"releases/{current}")
    except OSError:
        try:
            _restore(before)
        except OSError:
            pass
        return Outcome(False, words.FAILED_GO_BACK)
    return Outcome(True, words.WORKED)


def restart_services():
    """Shortly, start the running services again from the release now in use.

    Does nothing where the services are not installed. A failure is not
    reported: the switch itself worked, and a restart of the node does it too.
    """
    units = [name for name in _SERVICES
             if paths.p(_UNIT_FOLDER, name).exists()]
    if not units:
        return
    try:
        run(["systemd-run", f"--on-active={_RESTART_DELAY}",
             "--timer-property=AccuracySec=1s",
             "systemctl", "try-restart", *units])
    except OSError:
        pass


def installed():
    """Return (version, time it was installed), or None without a release."""
    version = _release("current")
    if version is None:
        return None
    # The folder's time, not the link's: a reverted update rewrites the link.
    return version, _link("current").stat().st_mtime


def incoming():
    """The newest archive waiting to be installed, or None."""
    try:
        found = [(path.stat().st_mtime_ns, path)
                 for path in paths.p(_INCOMING).iterdir()
                 if path.is_file() and path.suffix != ".sig"
                 and not path.name.startswith(".")]
    except OSError:
        return None
    return max(found)[1] if found else None


def _says_yes(question, *args):
    """Only a plain True counts; a question that breaks is answered no."""
    try:
        return question(*args) is True
    except Exception:
        return False


def _checked(tar):
    """Return (version, members), or raise _Unusable before any is unpacked."""
    members = tar.getmembers()
    version = None
    for member in members:
        path = PurePosixPath(member.name)
        if path.is_absolute() or ".." in path.parts:
            raise _Unusable
        # A link could lead out of the folder, and a release needs none.
        if not (member.isfile() or member.isdir()):
            raise _Unusable
        if path == PurePosixPath("VERSION") and member.isfile():
            version = tar.extractfile(member).read(200)
    if version is None:
        raise _Unusable
    version = version.decode("ascii", "replace").strip()
    if not _VERSION.fullmatch(version):
        raise _Unusable
    return version, members


def _unpack(tar, members, folder):
    """Owners and special permissions in the archive are not taken over."""
    _make_folder(folder)
    for member in members:
        target = folder / member.name
        if member.isdir():
            _make_folder(target)
            continue
        _make_folder(target.parent)
        # "x": the same file twice is an error, not a silent replacement.
        with open(target, "xb") as out:
            shutil.copyfileobj(tar.extractfile(member), out)
        target.chmod(0o755 if member.mode & 0o100 else 0o644)


def _make_folder(folder):
    if not folder.is_dir():
        _make_folder(folder.parent)
        folder.mkdir()
        folder.chmod(0o755)


def _switch_to(version, new, health_check):
    """Put the unpacked folder in place and use it, if it proves healthy."""
    target = _releases() / version
    old = new.with_name("old")
    before = _links()
    current = _release("current")
    healthy = False
    try:
        if os.path.lexists(target):
            os.rename(target, old)
        os.rename(new, target)
        if current is not None:
            _point("previous", f"releases/{current}")
        _point("current", f"releases/{version}")
        healthy = _says_yes(health_check)
    except OSError:
        pass
    finally:
        # Also when interrupted: an unproven release never stays in use.
        undone = healthy or _undo(before, target, new, old)
    if healthy:
        return Outcome(True, words.WORKED)
    return Outcome(False, words.FAILED_UPDATE_REVERTED if undone
                   else words.FAILED_UPDATE_STUCK)


def _undo(before, target, new, old):
    """Return whether everything is as it was before _switch_to."""
    try:
        _restore(before)
        if not new.exists():
            os.rename(target, new)
        if os.path.lexists(old):
            os.rename(old, target)
    except OSError:
        return False
    return True


def _prune():
    """Delete all but the newest releases; the two in use always stay."""
    in_use = {_release("current"), _release("previous")} - {None}
    try:
        found = list(_releases().iterdir())
        spare = [path for path in found if path.name not in in_use
                 and not path.name.startswith(".")]
        spare.sort(key=lambda path: path.lstat().st_mtime_ns, reverse=True)
    except OSError:
        return  # The update itself worked; the next one tries again.
    # Work folders are left only by an update that was cut off.
    left_over = [path for path in found if path.name.startswith(".work-")]
    for path in spare[_KEEP - len(in_use):] + left_over:
        shutil.rmtree(path, ignore_errors=True)


def _releases():
    return paths.p(_HOME, "releases")


def _link(name):
    return paths.p(_HOME, name)


def _links():
    """What each link says now, to be put back by _restore."""
    return {name: os.readlink(_link(name)) if _link(name).is_symlink()
            else None for name in ("current", "previous")}


def _restore(links):
    for name, text in links.items():
        if text is None:
            _link(name).unlink(missing_ok=True)
        else:
            _point(name, text)


def _release(name):
    """The version a link leads to, or None if it leads to no release."""
    text = _links()[name]
    if text is None or not _link(name).is_dir():
        return None
    return PurePosixPath(text).name


def _point(name, text):
    """Change a link in one step, so that it always leads somewhere."""
    temp = _link(f".{name}.new")
    temp.unlink(missing_ok=True)
    temp.symlink_to(text)
    os.replace(temp, _link(name))
