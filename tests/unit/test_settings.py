"""The settings, read from the environment: no default, an empty variable
unset, a value that does not hold named, every setting a key of
.env.example."""

import re

import pytest

from madmp.errors import SettingsError
from madmp.settings import Settings, missing, read, secret
from tests import ROOT

NAMES = [name.upper() for name in Settings.model_fields]

# The ends of the names of the secrets, as the deployment reads them.
SECRET = re.compile(r"_(USER|PASSWORD|SECRET|TOKEN|PRIVATE_KEY)$")


@pytest.fixture
def no_env(monkeypatch):
    """Every variable the settings read, unset."""
    for name in NAMES:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_no_setting_has_a_default(no_env):
    assert all(value is None for value in read().model_dump().values())


def test_an_empty_variable_is_unset(no_env):
    no_env.setenv("DMP_DB_HOST", "")
    assert missing(read(), ["DMP_DB_HOST"]) == ["DMP_DB_HOST"]


def test_the_values_are_read_with_their_type(no_env):
    no_env.setenv("DMP_DB_PORT", "5432")
    no_env.setenv("DMP_DB_PASSWORD", "pw")
    settings = read()
    assert settings.dmp_db_port == 5432
    assert secret(settings.dmp_db_password) == "pw"
    assert "pw" not in repr(settings)


def test_every_value_that_does_not_hold_is_named_at_once(no_env):
    no_env.setenv("DMP_DB_PORT", "x")
    with pytest.raises(SettingsError) as caught:
        read()
    assert caught.value.problems[0].startswith("DMP_DB_PORT is 'x':")


def test_missing_names_the_unset_ones_in_their_order(no_env):
    no_env.setenv("DMP_DB_NAME", "dmp")
    assert missing(read(), ["DMP_DB_HOST", "DMP_DB_NAME", "DMP_DB_USER"]) == [
        "DMP_DB_HOST",
        "DMP_DB_USER",
    ]


def test_every_setting_is_a_key_of_the_example():
    example = (ROOT / ".env.example").read_text()
    keys = set(re.findall(r"^([A-Z][A-Z0-9_]*)=", example, re.MULTILINE))
    assert set(NAMES) <= keys, set(NAMES) - keys


def test_the_secrets_are_the_settings_named_as_secrets():
    secrets = {
        name.upper()
        for name, field in Settings.model_fields.items()
        if "SecretStr" in str(field.annotation)
    }
    assert secrets == {name for name in NAMES if SECRET.search(name)}
