"""The settings of madmp, read from the environment. None has a default: an
unset or empty variable is None, and the code that needs it names every one it
lacks.
"""

from __future__ import annotations

from collections.abc import Iterable

from pydantic import SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from madmp.errors import SettingsError


class Settings(BaseSettings):
    """One field per environment variable, named after it in lower case. The
    accounts, the passwords and the tokens are ``SecretStr``, kept out of
    ``repr`` and of ``madmp config show``."""

    model_config = SettingsConfigDict(
        extra="ignore",
        # An empty variable is unset.
        env_ignore_empty=True,
    )

    # The DMP database: its server, its database and the account that owns it.
    dmp_db_host: str | None = None
    dmp_db_port: int | None = None
    dmp_db_name: str | None = None
    dmp_db_user: SecretStr | None = None
    dmp_db_password: SecretStr | None = None

    # The tokens of the DMP API: DMP_API_TEMPLATE_TOKEN writes a template DMP,
    # DMP_API_READ_TOKEN reads, DMP_API_WRITE_TOKEN writes the production DMPs
    # and reads.
    dmp_api_template_token: SecretStr | None = None
    dmp_api_read_token: SecretStr | None = None
    dmp_api_write_token: SecretStr | None = None

    # The DSW API and the administrator madmp logs in as.
    dsw_api_url: str | None = None
    dsw_admin_user: SecretStr | None = None
    dsw_admin_password: SecretStr | None = None


def read() -> Settings:
    """The settings, or one error naming every variable whose value does not
    hold, a DMP_DB_PORT that is not a number."""
    try:
        return Settings()
    except ValidationError as err:
        raise SettingsError(
            [
                f"{str(e['loc'][0]).upper()} is {e['input']!r}: {e['msg'].lower()}"
                for e in err.errors()
            ]
        ) from err


def missing(settings: Settings, names: Iterable[str]) -> list[str]:
    """The variables among ``names`` that are unset, in their order."""
    return [name for name in names if getattr(settings, name.lower()) is None]


def secret(value: SecretStr | None) -> str:
    """The value of a secret ``missing`` found set."""
    assert value is not None
    return value.get_secret_value()
