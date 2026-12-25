"""Settings files that keep the operating system patched and running."""
import os
import tempfile

from burrow import paths

_AUTO_UPGRADES = """\
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
"""

# apt adds to lists set by earlier files, and the system's own file also allows
# ordinary updates, so both lists are cleared before the security ones are set.
_UNATTENDED = """\
#clear Unattended-Upgrade::Allowed-Origins;
#clear Unattended-Upgrade::Origins-Pattern;
Unattended-Upgrade::Origins-Pattern {
    "origin=Debian,codename=${distro_codename},label=Debian-Security";
    "origin=Debian,codename=${distro_codename}-security,label=Debian-Security";
};
Unattended-Upgrade::Automatic-Reboot "true";
Unattended-Upgrade::Automatic-Reboot-Time "04:00";
Unattended-Upgrade::Remove-Unused-Dependencies "true";
"""

_WATCHDOG = """\
[Manager]
RuntimeWatchdogSec=15s
"""

# The log is kept in memory only, to spare the card.
_JOURNAL = """\
[Journal]
Storage=volatile
"""


def files(cfg):
    """Return {path under the root: content}. No setting changes them yet."""
    return {
        "etc/apt/apt.conf.d/20auto-upgrades": _AUTO_UPGRADES,
        "etc/apt/apt.conf.d/52burrow-unattended": _UNATTENDED,
        "etc/systemd/system.conf.d/10-burrow-watchdog.conf": _WATCHDOG,
        "etc/systemd/journald.conf.d/10-burrow.conf": _JOURNAL,
    }


def write(cfg):
    """Write the files under the root. A file already right is left alone."""
    for name, content in files(cfg).items():
        target = paths.p(name)
        data = content.encode("utf-8")
        try:
            if target.read_bytes() == data:
                target.chmod(0o644)
                continue
        except FileNotFoundError:
            pass
        target.parent.mkdir(parents=True, exist_ok=True)
        _replace(target, data)


def _replace(target, data):
    """Swap in the new content in one step, so a power cut leaves no half file."""
    handle, temp = tempfile.mkstemp(
        dir=target.parent, prefix=".burrow-", suffix=".tmp"
    )
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(data)
            out.flush()
            os.fchmod(out.fileno(), 0o644)
            os.fsync(out.fileno())
        os.replace(temp, target)
    except BaseException:
        os.unlink(temp)
        raise
