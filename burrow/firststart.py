"""First start: join with the key from the card, then remove the key.

Safe to run at every power-on. The key is only ever passed to join().
"""
import json
import os

from burrow import config, paths, vpn, words

ALREADY = "already"

_SETUP = "boot/firmware/burrow-setup.json"  # written by burrow.setup_tool
_MARKER = "var/lib/burrow/first-start.done"  # read by burrow.health
_SETTINGS = ("provider", "node_name", "timezone", "checkin_url")


class _SetupFileError(Exception):
    """The setup file gives no key to join with."""


def run_first_start():
    """Return ALREADY, words.WORKED, or a whole failure message.

    After a failure there is no marker, so the next run tries again.
    """
    marker = paths.p(_MARKER)
    if marker.exists():
        return ALREADY
    try:
        # Made first, so a disk that cannot be written is found before the
        # key is used up.
        marker.parent.mkdir(parents=True, exist_ok=True)
        _join().set_exit(True)
        _erase_setup()
        _write_marker(marker)
    except (_SetupFileError, config.ConfigError, vpn.VpnError) as error:
        # All carry a whole sentence from words.
        return str(error)
    except OSError:
        return words.FAILED_SETUP_SAVE
    return words.WORKED


def _join():
    """Join and return the provider."""
    try:
        setup = _read_setup()
    except _SetupFileError:
        # The power may have gone after the key was removed and before the
        # marker was written. Then the node is joined and only has to finish.
        provider = _joined_provider()
        if provider is None:
            raise
        return provider
    # Only the named fields are saved, so the key cannot come along.
    config.save({name: setup[name] for name in _SETTINGS if name in setup})
    provider = vpn.get(setup["provider"])
    provider.join(setup["key"])
    return provider


def _joined_provider():
    try:
        provider = vpn.get(config.load()["provider"])
        return provider if provider.status().joined else None
    except (config.ConfigError, vpn.VpnError):
        return None


def _read_setup():
    try:
        setup = json.loads(paths.p(_SETUP).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise _SetupFileError(words.FAILED_SETUP_FILE_MISSING) from None
    except (OSError, ValueError, RecursionError):
        raise _SetupFileError(words.FAILED_SETUP_FILE_DAMAGED) from None
    if not isinstance(setup, dict):
        raise _SetupFileError(words.FAILED_SETUP_FILE_DAMAGED)
    if not setup.get("key"):
        raise _SetupFileError(words.FAILED_SETUP_KEY)
    return setup


def _erase_setup():
    """Overwrite the setup file without the key, then delete it."""
    target = paths.p(_SETUP)
    try:
        # Opened in place: a replacement file would leave the key on the card.
        with open(target, "r+b") as out:
            size = len(out.read())
            try:
                settings = _read_setup()
                del settings["key"]
            except _SetupFileError:
                settings = {}
            out.seek(0)
            # Padded, so that nothing of the old text is left behind the new.
            out.write(json.dumps(settings).encode("ascii").ljust(size))
            out.flush()
            os.fsync(out.fileno())
    except FileNotFoundError:
        return
    target.unlink()


def _write_marker(marker):
    try:
        with open(marker, "w", encoding="utf-8") as out:
            out.write("done\n")
            out.flush()
            os.fsync(out.fileno())
    except BaseException:
        # Even an empty marker would count as done.
        marker.unlink(missing_ok=True)
        raise
