"""The stand-in: a whole node kept in one folder, to try burrow without a Pi.

With the fake choice nothing outside the folder is touched. With a real one
this computer really joins that private network.
"""
import getpass
import os
import time

from burrow import config, firststart, health, paths, setup_tool, vpn, words

NODE_NAME = "burrow-standin"

_TIMEZONE = "UTC"
# The fake choice accepts any key of this shape, so there is none to ask for.
_FAKE_KEY = "fake-standin"
_CARD = "boot/firmware"
_FOLDERS = (
    _CARD,
    "etc/burrow",
    "var/lib/burrow/incoming",
    "opt/burrow/releases",
)
_MARKER = "var/lib/burrow/first-start.done"


class StandinError(Exception):
    """The stand-in could not be set up. The message is from burrow.words."""


def set_up(root, provider="fake", ask=getpass.getpass):
    """Set up a node in the folder `root`, unless done, and return its Health.

    Sets BURROW_ROOT, for this process and the programs it starts. `ask` is
    given a question and returns the setup key of a real choice.
    """
    # An empty name would mean the current folder, and "/" the real computer.
    if not root or os.path.realpath(root) == os.path.realpath(os.sep):
        raise StandinError(words.FAILED_STANDIN_FOLDER)
    if provider not in vpn.PROVIDERS:
        raise StandinError(words.FAILED_STANDIN_CHOICE)
    os.environ["BURROW_ROOT"] = os.path.abspath(root)
    try:
        if paths.p(_MARKER).exists():
            # No new setup file: first start would leave its key in place.
            _check_choice(provider)
        else:
            _first_start(provider, ask)
    except OSError:
        raise StandinError(words.FAILED_STANDIN_FOLDER) from None
    return health.evaluate(time.time())


def _check_choice(provider):
    """Do not report on one choice when another was asked for."""
    try:
        saved = config.load()["provider"]
    except config.ConfigError as error:
        raise StandinError(str(error)) from None
    if saved != provider:
        raise StandinError(words.FAILED_STANDIN_OTHER_CHOICE)


def _first_start(provider, ask):
    for folder in _FOLDERS:
        paths.p(folder).mkdir(parents=True, exist_ok=True)
    try:
        key = _FAKE_KEY if provider == "fake" else ask(words.STEP_KEY + " ")
        setup_tool.prepare(paths.p(_CARD), provider, key, NODE_NAME,
                           _TIMEZONE, "", "MAIN")
    except EOFError:
        raise StandinError(words.FAILED_SETUP_KEY) from None
    except setup_tool.SetupError as error:
        raise StandinError(str(error)) from None
    result = firststart.run_first_start()
    if result not in (firststart.ALREADY, words.WORKED):
        raise StandinError(result)
