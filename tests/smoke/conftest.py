"""A running stack on this machine, checked from outside: its DS Wizard, from
the values of the stack, and its DMP API, at DMP_API. The tests stop at once
when an address is not this machine's, or when the stack does not answer."""

import os
import secrets
from urllib.parse import urlsplit

import httpx2
import pytest

from madmp.dsw.client import Instance, from_environment, login
from madmp.errors import DswError, PublishError

DMP_API = os.environ.get("DMP_API", "")


@pytest.fixture(scope="session", autouse=True)
def instance() -> Instance:
    """DS Wizard and its administrator, once the stack answers."""
    try:
        instance = from_environment()
    except PublishError as err:
        pytest.exit(str(err), returncode=1)
    for url in (instance.api_url, DMP_API):
        if urlsplit(url).hostname not in ("localhost", "127.0.0.1"):
            pytest.exit(f"{url!r} is not on this machine.", returncode=1)
    for url in (instance.api_url, f"{DMP_API}/dmp-api/openapi.json"):
        try:
            httpx2.get(url, timeout=10).raise_for_status()
        except httpx2.HTTPError as err:
            pytest.exit(f"The stack does not answer at {url}: {err}", returncode=1)
    return instance


@pytest.fixture
def researcher(instance: Instance):
    """A client logged in as a new researcher, deleted at the end."""
    admin = login(instance)
    email = f"researcher-{secrets.token_hex(4)}@example.org"
    password = secrets.token_urlsafe(24)
    user = admin.post(
        "/users",
        {
            "firstName": "Smoke",
            "lastName": "Test",
            "email": email,
            "password": password,
            "role": "researcher",
        },
    )
    try:
        yield login(Instance(instance.api_url, email, password))
    finally:
        admin.delete(f"/users/{user['uuid']}")


def refused(instance: Instance, email: str, password: str) -> bool:
    """Whether DS Wizard refuses this login."""
    try:
        login(Instance(instance.api_url, email, password))
    except DswError as err:
        return err.status == 400
    return False
