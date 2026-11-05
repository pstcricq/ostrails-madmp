"""A PostgreSQL for the tests of this directory: a container of the image of
dmp-postgres in compose.yaml, started by testcontainers once per session on a
free port of the docker daemon of DOCKER_HOST, and removed at the end; without
docker the tests are skipped, under CI they fail. ``conn`` and ``database``
give each test an empty database, migrated and synced.
"""

import os
import shutil
from collections.abc import Generator

import psycopg
import pytest
import yaml
from psycopg.conninfo import conninfo_to_dict
from testcontainers.community.postgres import PostgresContainer

from madmp.store import Database, migrate, sync
from tests import ROOT

SERVICES = yaml.safe_load((ROOT / "compose.yaml").read_text())["services"]
IMAGE = SERVICES["dmp-postgres"]["image"]
PASSWORD = "test"


def need_docker(what: str) -> None:
    """Skip the test when docker is missing, or fail it under CI."""
    if shutil.which("docker") is None:
        if os.environ.get("CI"):
            pytest.fail(f"no docker under CI for {what}")
        pytest.skip(f"no docker for {what}")


def postgres() -> PostgresContainer:
    """A postgres container of IMAGE, its database ``postgres`` owned by the
    account ``postgres``: ready once entered, removed on exit."""
    return PostgresContainer(
        IMAGE, username="postgres", password=PASSWORD, dbname="postgres", driver=None
    )


@pytest.fixture(scope="session")
def server() -> Generator[str, None, None]:
    """A libpq connection string to a server the tests own."""
    need_docker("a PostgreSQL")
    with postgres() as container:
        yield (
            f"host={container.get_container_host_ip()} "
            f"port={container.get_exposed_port(5432)} "
            f"dbname=postgres user=postgres password={PASSWORD}"
        )


@pytest.fixture()
def conn(server):
    """A connection to an empty, migrated database, holding the definitions of
    the repository."""
    with psycopg.connect(server, autocommit=True) as conn:
        conn.execute("DROP SCHEMA public CASCADE")
        conn.execute("CREATE SCHEMA public")
        migrate(conn)
        sync(conn)
        yield conn


@pytest.fixture()
def database(server, conn):
    """The same database, as ``madmp store`` is given it."""
    parts = conninfo_to_dict(server)
    return Database(
        host=parts["host"],
        port=int(parts["port"]),
        name=parts["dbname"],
        user=parts["user"],
        password=parts["password"],
    )
