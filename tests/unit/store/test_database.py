"""Where the DMP database is, named by the environment."""

import pytest

from madmp.errors import SettingsError, StoreError
from madmp.store import Database

DATABASE_ENVIRONMENT = {
    "DMP_DB_HOST": "postgres",
    "DMP_DB_PORT": "5432",
    "DMP_DB_NAME": "dmp",
    "DMP_DB_USER": "dmp_app",
    "DMP_DB_PASSWORD": "secret",
}


def test_the_database_is_named_by_the_environment(monkeypatch):
    for name, value in DATABASE_ENVIRONMENT.items():
        monkeypatch.setenv(name, value)
    assert Database.from_environment() == Database(
        "postgres", 5432, "dmp", "dmp_app", "secret"
    )


def test_the_port_is_a_number(monkeypatch):
    for name, value in DATABASE_ENVIRONMENT.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("DMP_DB_PORT", "x")
    with pytest.raises(SettingsError, match="DMP_DB_PORT is 'x'"):
        Database.from_environment()


def test_every_unset_variable_is_named_at_once(monkeypatch):
    """Empty counts as unset."""
    for name in DATABASE_ENVIRONMENT:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DMP_DB_NAME", "")
    with pytest.raises(StoreError) as caught:
        Database.from_environment()
    assert str(caught.value) == (
        "not set: DMP_DB_HOST, DMP_DB_PORT, DMP_DB_NAME, DMP_DB_USER, DMP_DB_PASSWORD"
    )


def test_the_password_stays_out_of_repr():
    assert "secret" not in repr(Database("postgres", 5432, "dmp", "dmp_app", "secret"))
