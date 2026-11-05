"""The madmp image built from this checkout: it migrates and syncs an empty
PostgreSQL, then serves the API. Every container shares the database
container's network namespace, where the database is 127.0.0.1.
"""

import json
import re

import pytest
from testcontainers.community.postgres import PostgresContainer
from testcontainers.core.container import DockerContainer
from testcontainers.core.image import DockerImage
from testcontainers.core.wait_strategies import ExecWaitStrategy

from madmp.definitions import KINDS, files
from tests import ROOT
from tests.integration.conftest import PASSWORD, need_docker, postgres

TAG = "madmp:test"

HEALTH = (
    "import urllib.request; "
    "print(urllib.request.urlopen('http://127.0.0.1:8081/health').read().decode())"
)

# The database, as a container next to it reads it.
DATABASE = {
    "DMP_DB_HOST": "127.0.0.1",
    "DMP_DB_PORT": "5432",
    "DMP_DB_NAME": "postgres",
    "DMP_DB_USER": "postgres",
    "DMP_DB_PASSWORD": PASSWORD,
}


def _on(db: PostgresContainer, image: str) -> DockerContainer:
    """A container of ``image`` next to the database ``db``."""
    network = f"container:{db.get_wrapped_container().id}"
    return (
        DockerContainer(image).with_kwargs(network_mode=network).with_envs(**DATABASE)
    )


def _run(container: DockerContainer) -> tuple[int, str, str]:
    """Run ``container`` to its end, then remove it: its exit code, its
    standard output and its standard error."""
    with container:
        code = container.get_wrapped_container().wait()["StatusCode"]
        out, err = container.get_logs()
    return code, out.decode(), err.decode()


@pytest.fixture(scope="module")
def image():
    """The image built from this checkout, for this machine's platform, kept
    after the tests with its layers."""
    need_docker("the madmp image")
    with DockerImage(path=ROOT, tag=TAG, clean_up=False) as built:
        yield str(built)


@pytest.fixture(scope="module")
def db():
    """A postgres container of its own, its database empty."""
    with postgres() as container:
        yield container


@pytest.fixture(scope="module")
def prepared(image, db):
    """``madmp store migrate`` then ``madmp store sync``, run in the image."""
    return {
        step: _run(_on(db, image).with_command(["madmp", "store", step]))
        for step in ("migrate", "sync")
    }


def test_the_image_carries_its_licence_and_notice(image):
    command = ["cat", "/app/LICENSE", "/app/NOTICE"]
    code, out, err = _run(DockerContainer(image).with_command(command))
    assert code == 0, err
    assert "Apache License" in out
    assert "dsw-deployment-example" in out


def test_the_image_migrates_an_empty_database(prepared):
    code, out, err = prepared["migrate"]
    assert code == 0, err
    assert "001_init.sql" in out


def test_the_image_syncs_every_definition_of_the_checkout(prepared):
    code, out, err = prepared["sync"]
    assert code == 0, err
    added = re.search(r"(\d+) definitions? added", out)
    expected = sum(len(files(kind)) for kind in KINDS)
    assert added and int(added[1]) == expected, out


def test_the_image_serves_the_api_with_its_own_command(image, db, prepared):
    """Ready once /health answers from inside the API's container, within a
    minute; its logs are shown when it does not."""
    api = (
        _on(db, image)
        .with_envs(
            DMP_API_TEMPLATE_TOKEN="t", DMP_API_READ_TOKEN="r", DMP_API_WRITE_TOKEN="w"
        )
        .waiting_for(
            ExecWaitStrategy(["python", "-c", HEALTH]).with_startup_timeout(60)
        )
    )
    with api:
        answer = api.exec(["python", "-c", HEALTH])
    assert answer.exit_code == 0, answer.output
    assert json.loads(answer.output) == {"status": "ok"}
