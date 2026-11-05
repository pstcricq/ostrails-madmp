"""The stack under docker compose: every variable it reads is required, every
task is waited for, and dsw-server-prepare runs the commands of make dsw-sync
inside the stack."""

import re
from urllib.parse import urlsplit

import yaml

from tests import ROOT

COMPOSE = (ROOT / "compose.yaml").read_text()
# Comments name ${NAME:?} and $$ reaches the containers as $: neither is a
# variable of compose.
CODE = re.sub(r"^ *#.*$", "", COMPOSE, flags=re.MULTILINE).replace("$$", "")
SERVICES = yaml.safe_load(COMPOSE)["services"]
REQUIRED = re.compile(r"\$\{([A-Z][A-Z0-9_]*):\?\}")


def read_by_compose():
    """The variables compose.yaml reads."""
    return set(REQUIRED.findall(CODE))


def test_every_variable_is_required():
    assert "$" not in REQUIRED.sub("", CODE)


def test_every_task_is_waited_for():
    """`up --wait` knows how a task ended only when a service waits for it."""
    tasks = {name for name, service in SERVICES.items() if "restart" not in service}
    waited = {
        name
        for service in SERVICES.values()
        for name, wait in service.get("depends_on", {}).items()
        if wait["condition"] == "service_completed_successfully"
    }
    assert tasks == waited


def test_dsw_server_prepare_runs_the_commands_of_make_dsw_sync():
    makefile = (ROOT / "Makefile").read_text()
    targets = re.search(r"^dsw-sync: (.+?) ##", makefile, re.MULTILINE)[1].split()
    commands = [f"madmp dsw {target.removeprefix('dsw-')}" for target in targets]
    assert SERVICES["dsw-server-prepare"]["command"] == ["-c", " && ".join(commands)]


def test_dsw_server_prepare_reaches_the_api_of_the_stack_once_it_is_up():
    prepare = SERVICES["dsw-server-prepare"]
    url = urlsplit(prepare["environment"]["DSW_API_URL"])
    assert SERVICES[url.hostname]["ports"] == [f"127.0.0.1:{url.port}:{url.port}"]
    assert prepare["depends_on"] == {
        name: {"condition": "service_healthy"} for name in (url.hostname, "dmp-api")
    }
