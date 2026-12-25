import os
import stat

import pytest

from burrow import osupdates

CFG = {
    "provider": "fake",
    "node_name": "home-1",
    "timezone": "Europe/Helsinki",
    "checkin_url": "",
    "owner_devices": [],
}

GOLDEN = {
    "etc/apt/apt.conf.d/20auto-upgrades": (
        'APT::Periodic::Update-Package-Lists "1";\n'
        'APT::Periodic::Unattended-Upgrade "1";\n'
    ),
    "etc/apt/apt.conf.d/52burrow-unattended": (
        "#clear Unattended-Upgrade::Allowed-Origins;\n"
        "#clear Unattended-Upgrade::Origins-Pattern;\n"
        "Unattended-Upgrade::Origins-Pattern {\n"
        '    "origin=Debian,codename=${distro_codename},label=Debian-Security";\n'
        '    "origin=Debian,codename=${distro_codename}-security,'
        'label=Debian-Security";\n'
        "};\n"
        'Unattended-Upgrade::Automatic-Reboot "true";\n'
        'Unattended-Upgrade::Automatic-Reboot-Time "04:00";\n'
        'Unattended-Upgrade::Remove-Unused-Dependencies "true";\n'
    ),
    "etc/systemd/system.conf.d/10-burrow-watchdog.conf": (
        "[Manager]\nRuntimeWatchdogSec=15s\n"
    ),
    "etc/systemd/journald.conf.d/10-burrow.conf": (
        "[Journal]\nStorage=volatile\n"
    ),
}


@pytest.fixture(autouse=True)
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("BURROW_ROOT", str(tmp_path))
    return tmp_path


def tree(root):
    return {
        path.relative_to(root).as_posix(): path.read_bytes().decode("utf-8")
        for path in root.rglob("*") if path.is_file()
    }


def stamps(root):
    return {
        name: (os.stat(root / name).st_ino, os.stat(root / name).st_mtime_ns)
        for name in GOLDEN
    }


def test_golden_content():
    assert osupdates.files(CFG) == GOLDEN


def test_write_puts_exactly_these_files_under_the_root(root):
    old = os.umask(0o077)
    try:
        osupdates.write(CFG)
    finally:
        os.umask(old)
    assert tree(root) == GOLDEN
    for name in GOLDEN:
        assert stat.S_IMODE(os.stat(root / name).st_mode) == 0o644


def test_second_write_changes_nothing(root):
    osupdates.write(CFG)
    before = stamps(root)
    osupdates.write(CFG)
    assert tree(root) == GOLDEN
    assert stamps(root) == before


def test_write_repairs_a_changed_file(root):
    osupdates.write(CFG)
    name = "etc/apt/apt.conf.d/52burrow-unattended"
    (root / name).write_text("changed\n", encoding="utf-8")
    (root / name).chmod(0o600)
    osupdates.write(CFG)
    assert tree(root) == GOLDEN
    assert stat.S_IMODE(os.stat(root / name).st_mode) == 0o644


def test_failed_write_keeps_old_file_and_leaves_no_temp(root, monkeypatch):
    name = "etc/apt/apt.conf.d/20auto-upgrades"
    (root / name).parent.mkdir(parents=True)
    (root / name).write_text("old\n", encoding="utf-8")

    def fail(source, target):
        raise OSError("no space")

    monkeypatch.setattr(osupdates.os, "replace", fail)
    with pytest.raises(OSError):
        osupdates.write(CFG)
    assert tree(root) == {name: "old\n"}
