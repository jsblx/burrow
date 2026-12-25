import json

import pytest

from burrow import config

GOOD = {
    "provider": "fake",
    "node_name": "home-1",
    "timezone": "Europe/Helsinki",
    "checkin_url": "https://example.invalid/ping",
    "owner_devices": ["phone", "laptop"],
}


@pytest.fixture(autouse=True)
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("BURROW_ROOT", str(tmp_path))
    return tmp_path


def settings_file(root):
    return root / "etc" / "burrow" / "config.json"


def write(root, text):
    path = settings_file(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_round_trip(root):
    config.save(GOOD)
    assert config.load() == GOOD
    assert list(settings_file(root).parent.iterdir()) == [settings_file(root)]


@pytest.mark.parametrize("field, value", [
    ("provider", "fake"),
    ("provider", "tailscale"),
    ("provider", "nordvpn"),
    ("node_name", "a"),
    ("node_name", "a" * 30),
    ("checkin_url", ""),
    ("owner_devices", []),
])
def test_allowed_values(field, value):
    config.save({**GOOD, field: value})
    assert config.load()[field] == value


def test_owner_devices_defaults_to_empty(root):
    data = {k: v for k, v in GOOD.items() if k != "owner_devices"}
    write(root, json.dumps(data))
    assert config.load()["owner_devices"] == []
    config.load()["owner_devices"].append("x")
    assert config.load()["owner_devices"] == []


BAD = [
    ("provider", "other"),
    ("provider", ""),
    ("provider", ["fake"]),
    ("node_name", ""),
    ("node_name", "a" * 31),
    ("node_name", "Home"),
    ("node_name", "home_1"),
    ("node_name", "home 1"),
    ("node_name", "home\n"),
    ("node_name", "h\u00f6me"),
    ("node_name", 5),
    ("timezone", ""),
    ("timezone", None),
    ("checkin_url", "http://example.invalid"),
    ("checkin_url", "example.invalid"),
    ("checkin_url", None),
    ("owner_devices", "phone"),
    ("owner_devices", ["phone", 2]),
    ("owner_devices", None),
]


@pytest.mark.parametrize("field, value", BAD)
def test_load_rejects_bad_field(root, field, value):
    write(root, json.dumps({**GOOD, field: value}))
    with pytest.raises(config.ConfigError, match=f"'{field}'"):
        config.load()


@pytest.mark.parametrize("field, value", BAD)
def test_save_rejects_bad_field_and_keeps_old_file(root, field, value):
    config.save(GOOD)
    with pytest.raises(config.ConfigError, match=f"'{field}'"):
        config.save({**GOOD, field: value})
    assert config.load() == GOOD


@pytest.mark.parametrize(
    "field", ["provider", "node_name", "timezone", "checkin_url"]
)
def test_missing_field(root, field):
    write(root, json.dumps({k: v for k, v in GOOD.items() if k != field}))
    with pytest.raises(config.ConfigError, match=f"'{field}' is missing"):
        config.load()


def test_missing_file():
    with pytest.raises(config.ConfigError, match="is missing"):
        config.load()


def test_unreadable_file(root):
    settings_file(root).mkdir(parents=True)
    with pytest.raises(config.ConfigError, match="cannot be read"):
        config.load()


@pytest.mark.parametrize("content", [b"", b"{not json", b"\xff\xfe\x00"])
def test_damaged_file(root, content):
    write(root, "")
    settings_file(root).write_bytes(content)
    with pytest.raises(config.ConfigError, match="damaged"):
        config.load()


def test_not_an_object(root):
    write(root, "[]")
    with pytest.raises(config.ConfigError, match="named fields"):
        config.load()


@pytest.mark.parametrize("had_file", [True, False])
def test_no_partial_file_when_serialisation_fails(root, had_file):
    if had_file:
        config.save(GOOD)
        before = settings_file(root).read_bytes()
    # The extra entry passes the field checks and fails while being written.
    with pytest.raises(TypeError):
        config.save({**GOOD, "node_name": "new-name", "extra": object()})
    folder = settings_file(root).parent
    if had_file:
        assert settings_file(root).read_bytes() == before
        assert list(folder.iterdir()) == [settings_file(root)]
    else:
        assert list(folder.iterdir()) == []
