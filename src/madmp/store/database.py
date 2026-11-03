"""Where the DMP database is, and how to open a connection to it."""

from __future__ import annotations

from dataclasses import dataclass, field

import psycopg

from madmp import settings
from madmp.errors import StoreError

# Seconds a connection attempt waits for the server before giving up.
CONNECT_TIMEOUT = 10

# The variables that name the database, in the order Database takes them.
ENVIRONMENT = (
    "DMP_DB_HOST",
    "DMP_DB_PORT",
    "DMP_DB_NAME",
    "DMP_DB_USER",
    "DMP_DB_PASSWORD",
)


@dataclass(frozen=True)
class Database:
    """The server, the database and the account the DMPs are written with.

    ``password`` is kept out of ``repr``.
    """

    host: str
    port: int
    name: str
    user: str
    password: str = field(repr=False)

    def connect(self) -> psycopg.Connection:
        """A new connection. The caller closes it, ``with`` does."""
        return psycopg.connect(
            host=self.host,
            port=self.port,
            dbname=self.name,
            user=self.user,
            password=self.password,
            connect_timeout=CONNECT_TIMEOUT,
        )

    @classmethod
    def from_environment(cls) -> Database:
        """The database the variables name, or one error naming every one of
        them that is unset.

        Missing and empty are the same failure.
        """
        values = settings.read()
        missing = settings.missing(values, ENVIRONMENT)
        if missing:
            raise StoreError(f"not set: {', '.join(missing)}")
        return cls(
            values.dmp_db_host,
            values.dmp_db_port,
            values.dmp_db_name,
            settings.secret(values.dmp_db_user),
            settings.secret(values.dmp_db_password),
        )
