"""The chart of the stack on Kubernetes against compose.yaml, for its images,
its servers and the commands of its tasks, the ingresses Helm opens last, the
values values.jq gives it and the GitHub workflow its deployment, and the
values its schema refuses."""

import json
import re

import jsonschema
import pytest
import yaml

from tests import ROOT

KUBERNETES = ROOT / "kubernetes"
CHART = KUBERNETES / "chart"
TEMPLATES = CHART / "templates"
TEXT = "\n---\n".join(path.read_text() for path in sorted(TEMPLATES.glob("*.yaml")))
SCHEMA = json.loads((CHART / "values.schema.json").read_text())
SERVICES = yaml.safe_load((ROOT / "compose.yaml").read_text())["services"]
SECRET = re.compile(r"_(USER|PASSWORD|SECRET|TOKEN|PRIVATE_KEY)$")
MADMP = "{{ .Values.MADMP_IMAGE }}:{{ .Values.MADMP_TAG }}"


def read_by_jq(group=None):
    """The variables values.jq reads, all of them or those of one group."""
    code = (KUBERNETES / "values.jq").read_text()
    code = re.sub(r"^#.*$", "", code, flags=re.MULTILINE)
    if group:
        code = re.search(rf"{group}: {{(.*?)}}", code, re.DOTALL)[1]
    return set(re.findall(r"\b[A-Z][A-Z0-9_]+\b", code)) - {"ENV"}


def read_by_chart():
    """The keys the chart reads, from the environment through values.jq."""
    return read_by_jq()


def pods():
    """The Deployments and the Jobs of the templates, by name: their text."""
    found = {}
    for doc in TEXT.split("\n---\n"):
        kind = re.search(r"^kind: (\w+)$", doc, re.MULTILINE)
        if kind and kind[1] in ("Deployment", "Job"):
            name = re.search(r"^metadata:\n  name: ([a-z-]+)", doc, re.MULTILINE)[1]
            found[name.removesuffix("-")] = doc
    return found


def test_only_the_secrets_go_to_the_secret():
    assert read_by_jq("secrets") == {key for key in read_by_jq() if SECRET.search(key)}


def test_the_pods_read_the_config_and_the_secrets_only():
    config = re.findall(r"configMapKeyRef:\n +name: madmp-config\n +key: (\w+)", TEXT)
    secrets = re.findall(r"secretKeyRef:\n +name: madmp-secrets\n +key: (\w+)", TEXT)
    assert set(config) <= read_by_jq("config")
    assert set(secrets) == read_by_jq("secrets")


def test_the_schema_requires_every_value_read():
    required = set(SCHEMA["required"]) - {"config", "secrets"}
    groups = SCHEMA["properties"]
    assert set(groups["config"]["required"]) == read_by_jq("config")
    assert set(groups["secrets"]["required"]) == read_by_jq("secrets")
    assert required == read_by_jq() - read_by_jq("config") - read_by_jq("secrets")


def test_the_images_are_those_of_compose():
    first = re.compile(
        r"\n      containers:\n        - name: \S+\n(?: +#.*\n)*          image: (\S+)\n"
    )
    images = {
        name: service["image"]
        for name, service in SERVICES.items()
        if not service["image"].startswith("${MADMP_IMAGE")
    }
    assert {name: first.search(pods()[name])[1] for name in images} == images
    assert set(re.findall(r"^ +image: (.+)$", TEXT, re.MULTILINE)) == {
        *images.values(),
        MADMP,
    }


def test_the_chart_runs_the_servers_that_are_profiles_of_compose():
    profiles = {p for service in SERVICES.values() for p in service.get("profiles", [])}
    assert set(re.findall(r'has "([a-z-]+)" \(splitList', TEXT)) == profiles


@pytest.mark.parametrize(
    ("task", "template"),
    [
        ("dmp-postgres-prepare", "dmp-api.yaml"),
        ("dsw-server-prepare", "dsw-server-prepare.yaml"),
    ],
)
def test_a_task_runs_the_commands_it_runs_under_compose(task, template):
    container = (TEMPLATES / template).read_text().split(f"- name: {task}\n")
    assert len(container) == 2
    assert f"- {SERVICES[task]['command'][-1]}\n" in container[1]


def test_dsw_is_prepared_then_opened():
    prepare = (TEMPLATES / "dsw-server-prepare.yaml").read_text()
    assert "helm.sh/hook: post-install,post-upgrade\n" in prepare
    opened = {
        doc.split("\n  name: ")[1].split("\n")[0]
        for doc in TEXT.split("\n---\n")
        if 'include "madmp.once-prepared"' in doc
    }
    assert opened == {"dsw-server", "dsw-client"}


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


# The values the schema refuses

KEYS = re.findall(
    r"^([A-Z][A-Z0-9_]*)=$", (ROOT / ".env.example").read_text(), re.MULTILINE
)
VALUES = {
    **{key: f"value-of-{key.lower()}" for key in KEYS},
    "DMP_DB_PORT": "5432",
    "DSW_DB_PORT": "5432",
    "DSW_CLIENT_URL": "https://dsw.example.org/wizard",
    "DSW_API_URL": "https://dsw.example.org/wizard-api",
    "S3_URL": "https://s3.example.org",
    "DMP_DB_HOST": "dmp-postgres",
    "DSW_DB_HOST": "dsw-postgres",
    "STACK_SERVERS": "dmp-database,dsw-database,storage",
}


def refused(values):
    """What the schema refuses in the values, given as values.jq gives them:
    an unset or empty one left out."""
    given = {key: value for key, value in values.items() if value}
    config, secrets = read_by_jq("config"), read_by_jq("secrets")
    chart = {key: given[key] for key in read_by_jq() - config - secrets if key in given}
    chart["config"] = {key: given[key] for key in config if key in given}
    chart["secrets"] = {key: given[key] for key in secrets if key in given}
    validator = jsonschema.Draft7Validator(SCHEMA)
    return sorted(error.message for error in validator.iter_errors(chart))


def test_every_missing_value_is_named():
    missing = {"DMP_DB_NAME", "DSW_RSA_PRIVATE_KEY"}
    values = {key: value for key, value in VALUES.items() if key not in missing}
    assert refused({**values, "INGRESS_CLASS": ""}) == sorted(
        f"'{key}' is a required property" for key in {*missing, "INGRESS_CLASS"}
    )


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
    (message,) = refused({**VALUES, "STACK_SERVERS": servers})
    assert message.startswith(f"'{servers}' does not match")


@pytest.mark.parametrize("key", ["DSW_CLIENT_URL", "DSW_API_URL", "S3_URL"])
def test_an_address_without_a_host_is_refused(key):
    (message,) = refused({**VALUES, key: "https:///wizard"})
    assert message.startswith("'https:///wizard' does not match")


def test_each_database_is_checked_against_the_servers():
    helpers = (TEMPLATES / "_helpers.tpl").read_text()
    pairs = re.findall(r'\(list "(\w+)" "([a-z-]+)" "([a-z-]+)"\)', helpers)
    assert pairs == [
        ("DMP_DB_HOST", "dmp-database", "dmp-postgres"),
        ("DSW_DB_HOST", "dsw-database", "dsw-postgres"),
    ]
    assert {SERVICES[service]["profiles"][0] for _, _, service in pairs} == {
        server for _, server, _ in pairs
    }
    assert '{{- include "madmp.check-servers" . }}' in TEXT
