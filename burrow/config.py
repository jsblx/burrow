"""Read and write etc/burrow/config.json.

ConfigError messages come from burrow.words and never repeat the bad value.
"""
import json
import os
import re
import tempfile

from burrow import paths, words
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
        words.RULE_CHOICE,
    ),
    "node_name": (
        lambda v: _is_text(v) and re.fullmatch(r"[a-z0-9-]{1,30}", v) is not None,
        words.RULE_NODE_NAME,
    ),
    "timezone": (
        lambda v: _is_text(v) and v != "",
        words.RULE_TEXT,
    ),
    "checkin_url": (
        lambda v: _is_text(v) and (v == "" or v.startswith("https://")),
        words.RULE_URL,
    ),
    "owner_devices": (
        lambda v: isinstance(v, list) and all(_is_text(item) for item in v),
        words.RULE_TEXT_LIST,
    ),
}


def _validated(cfg):
    """Return a copy of cfg with defaults filled in, or raise ConfigError."""
    if not isinstance(cfg, dict):
        raise ConfigError(words.FAILED_SETTINGS_FIELDS)
    cfg = {"owner_devices": [], **cfg}
    for name, (is_good, rule) in _FIELDS.items():
        if name not in cfg:
            raise ConfigError(words.failed_setting_missing(name))
        if not is_good(cfg[name]):
            raise ConfigError(words.failed_setting_wrong(name, rule))
    return cfg


def load():
    """Return the settings as a dict."""
    try:
        text = paths.p(_PATH).read_text(encoding="utf-8")
        data = json.loads(text)
    except FileNotFoundError:
        raise ConfigError(words.FAILED_SETTINGS_MISSING) from None
    except OSError:
        raise ConfigError(words.FAILED_SETTINGS_UNREADABLE) from None
    except (ValueError, RecursionError):
        raise ConfigError(words.FAILED_SETTINGS_DAMAGED) from None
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
