"""The commands on the stand-in page act on the folder they are meant for.

burrow takes the VPN from the settings in BURROW_ROOT, so a command with the
wrong folder changes the other VPN.
"""
import re
from pathlib import Path

import pytest

DOCS = Path(__file__).resolve().parent.parent / "docs"
TITLE = "# The stand-in: trying burrow without a Pi\n"


@pytest.fixture(scope="module")
def page():
    """The page, or the note that holds its text until it is folded in."""
    for path in (DOCS / "standin.md", *sorted((DOCS / "changes").glob("*.md"))):
        if path.exists():
            _, title, text = path.read_text(encoding="utf-8").partition(TITLE)
            if title:
                return text
    raise AssertionError("the stand-in page is missing")


def step(page, number):
    return re.search(rf"^{number}\. .*?(?=^\d+\. |^\S|\Z)", page,
                     re.DOTALL | re.MULTILINE).group()


def ending(page):
    return page[page.index("\nTo finish"):]


def folders(page):
    """The folder that each real VPN is set up in."""
    found = re.findall(r'standin --root "([^"]+)" --provider (\w+)', page)
    assert len(found) == len(dict(found)), "one folder used for two VPNs"
    return {provider: folder for folder, provider in found}


def used(text, command):
    """The folders that `command` is run with in this text."""
    text = text.replace("\\\n", " ")
    return re.findall(
        rf'BURROW_ROOT="([^"]+)"\s+python3 -m burrow {command}', text)


def test_each_vpn_has_its_own_named_folder(page):
    assert folders(page).keys() == {"tailscale", "nordvpn"}


def test_new_nordvpn_devices_are_allowed_in_the_nordvpn_folder(page):
    assert used(step(page, 8), "vpn exit-on") == [folders(page)["nordvpn"]]


def test_the_ending_leaves_each_vpn_with_its_own_folder(page):
    assert sorted(used(ending(page), "vpn leave")) == sorted(
        folders(page).values())


def test_changing_vpn_leaves_the_first_and_keeps_its_folder(page):
    text = step(page, 6)
    assert used(text, "vpn leave") == [folders(page)["tailscale"]]
    assert "keep the folder" in " ".join(text.split())
    assert "end of this page" not in " ".join(text.split())


def test_results_of_both_are_in_one_folder_deleted_only_after_the_pick(page):
    assert len(set(used(page, "compare (?:record|pick)"))) == 1
    text = " ".join(ending(page).split())
    assert re.search(r"[Dd]elete the folders only after .*compare pick", text)
