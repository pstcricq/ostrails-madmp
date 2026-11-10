"""The charts of the stack on Kubernetes against compose.yaml, for its images
and the commands of its tasks, the objects deploy.sh applies last, the values
given to the deployment of the GitHub workflow, and the values render.sh
refuses."""

import re
import subprocess

import pytest
import yaml

from tests import ROOT

CHARTS = ROOT / "kubernetes" / "charts"
BASE = CHARTS / "base"
TEXT = "".join(path.read_text() for path in CHARTS.rglob("*.yaml"))
SERVICES = yaml.safe_load((ROOT / "compose.yaml").read_text())["services"]
SECRET = re.compile(r"_(USER|PASSWORD|SECRET|TOKEN|PRIVATE_KEY)$")


def read_by_charts():
    """The keys the charts read, as a hole of the template or from the
    ConfigMap and the Secret. The hosts of the ingresses are read from URLs."""
    read = set(re.findall(r"\$\{([A-Z][A-Z0-9_]*)\}", TEXT))
    read |= set(re.findall(r"^ +key: ([A-Z][A-Z0-9_]*)$", TEXT, re.MULTILINE))
    return {key for key in read if not re.fullmatch(r"INGRESS_[A-Z0-9]+_HOST", key)}


def test_no_secret_is_in_the_template():
    template = (CHARTS / "templates" / "kustomization.yaml").read_text()
    holes = re.findall(r"\$\{([A-Z][A-Z0-9_]*)\}", template)
    assert holes
    assert [hole for hole in holes if SECRET.search(hole)] == []


def test_the_images_are_those_of_compose():
    pods = {
        doc["metadata"]["name"]: doc["spec"]["template"]["spec"]
        for folder in ("base", "components")
        for path in (CHARTS / folder).rglob("*.yaml")
        for doc in yaml.safe_load_all(path.read_text())
        if doc["kind"] in ("Deployment", "Job")
    }
    images = {
        name: service["image"]
        for name, service in SERVICES.items()
        if not service["image"].startswith("${MADMP_IMAGE")
    }
    assert {name: pods[name]["containers"][0]["image"] for name in images} == images
    assert {
        container["image"]
        for pod in pods.values()
        for container in pod["containers"] + pod.get("initContainers", [])
    } == {*images.values(), "madmp:placeholder"}


@pytest.mark.parametrize(
    ("task", "chart"),
    [
        ("dmp-postgres-prepare", "dmp-api.yaml"),
        ("dsw-server-prepare", "dsw-server-prepare.yaml"),
    ],
)
def test_a_task_runs_the_commands_it_runs_under_compose(task, chart):
    container = (BASE / chart).read_text().split(f"- name: {task}\n")
    assert len(container) == 2
    assert f"- {SERVICES[task]['command'][-1]}\n" in container[1]


def test_dsw_is_prepared_then_opened():
    steps = {
        (doc["kind"], doc["metadata"]["name"]): doc["metadata"]["labels"]["deploy-step"]
        for path in CHARTS.rglob("*.yaml")
        for doc in yaml.safe_load_all(path.read_text())
        if "deploy-step" in doc.get("metadata", {}).get("labels", {})
    }
    assert steps == {
        ("Job", "dsw-server-prepare"): "prepare",
        ("Ingress", "dsw-server"): "open",
        ("Ingress", "dsw-client"): "open",
    }


def test_the_github_deployment_is_given_every_value_read():
    workflow = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())
    steps = workflow["jobs"]["k8s-deploy"]["steps"]
    given = next(step["env"] for step in steps if "env" in step)
    # MADMP_TAG is the commit's.
    example = (ROOT / ".env.example").read_text()
    read = set(re.findall(r"^([A-Z][A-Z0-9_]*)=$", example, re.MULTILINE))
    assert given == {
        "KUBECONFIG_FILE": "${{ secrets.KUBECONFIG }}",
        **{
            key: f"${{{{ {'secrets' if SECRET.search(key) else 'vars'}.{key} }}}}"
            for key in read - {"MADMP_TAG"}
        },
    }


# The values render.sh refuses

KEYS = re.findall(
    r"^([A-Z][A-Z0-9_]*)=$", (ROOT / ".env.example").read_text(), re.MULTILINE
)
VALUES = {
    **{key: f"value-of-{key.lower()}" for key in KEYS},
    "DMP_DB_HOST": "dmp-postgres",
    "DSW_DB_HOST": "dsw-postgres",
    "STACK_SERVERS": "dmp-database,dsw-database,storage",
}


def refused(values):
    """What render.sh refuses in the values, the missing tools left out."""
    rendered = subprocess.run(
        ["bash", str(ROOT / "kubernetes" / "scripts" / "render.sh")],
        capture_output=True,
        text=True,
        env={"PATH": "/usr/bin:/bin", **values},
        check=False,
    )
    lines = rendered.stderr.splitlines()
    return [line for line in lines if not line.endswith(" not found")]


def test_every_missing_value_is_named():
    missing = {"DMP_DB_NAME", "DSW_RSA_PRIVATE_KEY"}
    values = {key: value for key, value in VALUES.items() if key not in missing}
    assert refused({**values, "INGRESS_CLASS": ""}) == [
        f"error: {key} is not set" for key in KEYS if key in {*missing, "INGRESS_CLASS"}
    ]


@pytest.mark.parametrize(
    "values",
    [
        {},
        {"STACK_SERVERS": "dsw-database", "DMP_DB_HOST": "db.example.org"},
        {
            "STACK_SERVERS": "none",
            "DMP_DB_HOST": "db.example.org",
            "DSW_DB_HOST": "db.example.org",
        },
    ],
)
def test_the_servers_and_their_addresses_are_accepted(values):
    assert refused({**VALUES, **values}) == []


@pytest.mark.parametrize(
    "servers", ["storge", "storage,", "none,storage", "dmp-database, storage", "minio"]
)
def test_any_other_server_is_refused(servers):
    (line,) = refused({**VALUES, "STACK_SERVERS": servers})
    assert line.startswith(f"error: STACK_SERVERS is {servers}, not none or a list")


def test_the_addresses_that_contradict_the_servers_are_refused():
    values = {"STACK_SERVERS": "dmp-database", "DMP_DB_HOST": "db.example.org"}
    dmp, dsw = refused({**VALUES, **values})
    assert "DMP_DB_HOST is db.example.org, but dmp-database is in" in dmp
    assert "DSW_DB_HOST is dsw-postgres, but dsw-database is not in" in dsw
