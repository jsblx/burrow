"""Read and write etc/burrow/config.json.

ConfigError messages are plain words and never repeat the bad value.
"""
import json
import os
import re
import tempfile

from burrow import paths
from burrow.vpn import PROVIDERS

_PATH = "etc/burrow/config.json"


class ConfigError(Exception):
    """The settings are missing or wrong."""


def _is_text(value):
    return isinstance(value, str)


# field name -> (check, what a good value looks like)
_FIELDS = {
    "provider": (
        lambda v: _is_text(v) and v in PROVIDERS,
        "must be one of the supported choices",
    ),
    "node_name": (
        lambda v: _is_text(v) and re.fullmatch(r"[a-z0-9-]{1,30}", v) is not None,
        "must be 1 to 30 small letters (a-z), digits or hyphens",
    ),
    "timezone": (
        lambda v: _is_text(v) and v != "",
        "must be text and must not be empty",
    ),
    "checkin_url": (
        lambda v: _is_text(v) and (v == "" or v.startswith("https://")),
        "must be empty or start with https://",
    ),
    "owner_devices": (
        lambda v: isinstance(v, list) and all(_is_text(item) for item in v),
        "must be a list of text entries",
    ),
}


def _validated(cfg):
    """Return a copy of cfg with defaults filled in, or raise ConfigError."""
    if not isinstance(cfg, dict):
        raise ConfigError("The settings must be a set of named fields.")
    cfg = {"owner_devices": [], **cfg}
    for name, (is_good, rule) in _FIELDS.items():
        if name not in cfg:
            raise ConfigError(f"The setting '{name}' is missing.")
        if not is_good(cfg[name]):
            raise ConfigError(f"The setting '{name}' {rule}.")
    return cfg


def load():
    """Return the settings as a dict."""
    try:
        text = paths.p(_PATH).read_text(encoding="utf-8")
        data = json.loads(text)
    except FileNotFoundError:
        raise ConfigError("The settings file config.json is missing.") from None
    except OSError:
        raise ConfigError("The settings file config.json cannot be read.") from None
    except (ValueError, RecursionError):
        raise ConfigError("The settings file config.json is damaged.") from None
    return _validated(data)


def save(cfg):
    """Check cfg, then replace the settings file in one step."""
    cfg = _validated(cfg)
    target = paths.p(_PATH)
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(
        dir=target.parent, prefix=".config-", suffix=".tmp"
    )
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump(cfg, out, indent=2)
            out.write("\n")
            out.flush()
            os.fsync(out.fileno())
        os.replace(temp, target)
    except BaseException:
        os.unlink(temp)
        raise
