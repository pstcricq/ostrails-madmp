"""The .env.example of docker: every variable compose.yaml and the commands
read, and nothing else. Every key is empty and has its examples above it, one
for every case or one for each. The S3_URL of this machine is one address,
from the browser and from the containers."""

import re
from urllib.parse import urlsplit

import pytest
import yaml

from madmp.settings import Settings
from tests import ROOT
from tests.unit.test_compose import read_by_compose

TEXT = (ROOT / ".env.example").read_text()
KEYS = dict(re.findall(r"^([A-Z][A-Z0-9_]*)=(.*)$", TEXT, re.MULTILINE))
EXAMPLE = re.compile(
    r"^#   (?P<key>[A-Z][A-Z0-9_]*) +(?P<value>\S.*?)(?: +\((?P<cases>[^)]+)\))?$",
    re.MULTILINE,
)


def test_the_example_holds_every_key_read_and_nothing_else():
    settings = {name.upper() for name in Settings.model_fields}
    assert set(KEYS) == read_by_compose() | settings


def test_no_key_is_there_twice():
    assert len(re.findall(r"^[A-Z][A-Z0-9_]*=", TEXT, re.MULTILINE)) == len(KEYS)


def test_every_key_is_empty():
    assert {key for key, value in KEYS.items() if value} == set()


def test_every_example_is_one_of_a_key():
    assert {found["key"] for found in EXAMPLE.finditer(TEXT)} == set(KEYS)


@pytest.mark.parametrize("key", sorted(KEYS))
def test_the_examples_of_a_key_are_above_it_and_cover_every_case(key):
    found = [example for example in EXAMPLE.finditer(TEXT) if example["key"] == key]
    start = TEXT.rindex("# --- ", 0, TEXT.index(f"\n{key}="))
    end = TEXT.index(f"\n{key}=")
    assert all(start < example.start() < end for example in found)
    if len(found) == 1:
        assert found[0]["cases"] is None
    else:
        cases = [case for example in found for case in example["cases"].split(", ")]
        assert sorted(cases) == ["docker", "server"]


def s3_url(case):
    """The example of S3_URL for a case, split."""
    found = [e for e in EXAMPLE.finditer(TEXT) if e["key"] == "S3_URL"]
    return urlsplit(next(e["value"] for e in found if e["cases"] == case))


def test_under_docker_s3_url_is_minio_for_the_browser_and_the_containers():
    url = s3_url("docker")
    services = yaml.safe_load((ROOT / "compose.yaml").read_text())["services"]
    minio = services["dsw-minio"]
    assert url.hostname.endswith(".localhost")
    assert minio["ports"] == [f"127.0.0.1:{url.port}:{url.port}"]
    assert minio["networks"]["default"]["aliases"] == [url.hostname]
