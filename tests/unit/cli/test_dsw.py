"""madmp dsw admin, publish and submission: the lines they print and their exit
code, when a value is missing, when a step succeeds and when it fails."""

import pytest

from madmp.cli import dsw, main
from madmp.definitions import PROJECTS, files
from madmp.errors import DswError, PublishError

VALUES = {
    "DSW_API_URL": "http://dsw/wizard-api",
    "DSW_ADMIN_USER": "madmp-admin@example.com",
    "DSW_ADMIN_PASSWORD": "s3cret",
    "DMP_API_TEMPLATE_TOKEN": "t-secret",
}
GLIDER = str(files(PROJECTS)[0])
REFUSED = DswError(500, "POST /somewhere: refused")


@pytest.fixture(autouse=True)
def instance(monkeypatch):
    """The values of an instance, which accepts the login."""
    for name, value in VALUES.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(dsw.client, "login", lambda instance: "a client")


def answers(*results):
    """A step that gives each result in turn, an error raised."""
    left = list(results)

    def step(*args):
        result = left.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    return step


# A value missing


@pytest.mark.parametrize("command", ["admin", "publish"])
def test_every_value_it_lacks_is_named(monkeypatch, capsys, command):
    for name in ("DSW_API_URL", "DSW_ADMIN_USER", "DSW_ADMIN_PASSWORD"):
        monkeypatch.delenv(name)
    assert main(["dsw", command]) == 1
    err = capsys.readouterr().err
    assert err.startswith("FAIL 3 publish problem(s):")
    assert "DSW_ADMIN_PASSWORD is not set" in err


def test_submission_names_the_token_it_lacks(monkeypatch, capsys):
    monkeypatch.delenv("DMP_API_TEMPLATE_TOKEN")
    assert main(["dsw", "submission"]) == 1
    err = capsys.readouterr().err
    assert err.startswith("FAIL 1 publish problem(s):")
    assert "DMP_API_TEMPLATE_TOKEN is not set" in err


# The login


@pytest.mark.parametrize("command", ["publish", "submission"])
def test_a_refused_login_fails(monkeypatch, capsys, command):
    monkeypatch.setattr(dsw.client, "login", answers(DswError(400, "POST /tokens")))
    assert main(["dsw", command]) == 1
    printed = capsys.readouterr()
    assert printed.out == ""
    assert printed.err.startswith("FAIL ") and "POST /tokens" in printed.err


# admin


def test_admin_says_what_it_took(monkeypatch, capsys):
    monkeypatch.setattr(dsw.admin, "admin", answers(["Created.", "Deleted."]))
    assert main(["dsw", "admin"]) == 0
    assert capsys.readouterr().out == "ok   Created.\nok   Deleted.\n"


@pytest.mark.parametrize("error", [REFUSED, PublishError(["No administrator."])])
def test_admin_fails_with_its_error(monkeypatch, capsys, error):
    monkeypatch.setattr(dsw.admin, "admin", answers(error))
    assert main(["dsw", "admin"]) == 1
    printed = capsys.readouterr()
    assert (printed.out, printed.err) == ("", f"FAIL {error}\n")


# publish


def test_publish_says_what_it_did_for_each_version(monkeypatch, capsys):
    paths = files(PROJECTS)
    step = answers(*[["KM published.", "Template published."] for _ in paths])
    monkeypatch.setattr(dsw.publish, "publish_packages", step)
    assert main(["dsw", "publish"]) == 0
    out = capsys.readouterr().out
    assert out.count(" : KM published.\n") == len(paths)
    assert out.count(" : Template published.\n") == len(paths)
    assert out.startswith("ok   ")
    assert out.splitlines()[-1].endswith(" published.")


@pytest.mark.parametrize(
    "error, shown",
    [
        (REFUSED, "POST /somewhere: refused"),
        (PublishError(["The KM has another content."]), "- The KM has another content"),
    ],
)
def test_a_version_that_fails_leaves_the_next_ones_published(
    monkeypatch, capsys, error, shown
):
    step = answers(error, ["KM published."])
    monkeypatch.setattr(dsw.publish, "publish_packages", step)
    assert main(["dsw", "publish", GLIDER, GLIDER]) == 1
    printed = capsys.readouterr()
    assert printed.out.count("KM published.") == 1
    assert "FAIL definitions/projects/glider/1.0.0.yaml" in printed.err
    assert shown in printed.err
    assert "packages: 1 of 2 project versions not published." in printed.err


def test_a_project_that_does_not_load_is_not_published(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(dsw.publish, "publish_packages", answers())
    (tmp_path / "broken").mkdir()
    (tmp_path / "broken" / "1.0.0.yaml").write_text("id: broken\n")
    assert main(["dsw", "publish", str(tmp_path / "broken")]) == 1
    err = capsys.readouterr().err
    assert "SKIP" in err and "broken/1.0.0.yaml" in err
    assert "packages: 1 of 1 project version not published." in err


def test_publish_without_any_version_fails(tmp_path, capsys):
    (tmp_path / "empty").mkdir()
    assert main(["dsw", "publish", str(tmp_path / "empty")]) == 1
    assert "packages: no project version found" in capsys.readouterr().err


# submission


def test_submission_says_what_it_took(monkeypatch, capsys):
    monkeypatch.setattr(dsw.submission, "submission", answers("Service unchanged."))
    assert main(["dsw", "submission"]) == 0
    assert capsys.readouterr().out == "ok   Service unchanged.\n"


def test_submission_fails_with_its_error(monkeypatch, capsys):
    monkeypatch.setattr(dsw.submission, "submission", answers(REFUSED))
    assert main(["dsw", "submission"]) == 1
    printed = capsys.readouterr()
    assert (printed.out, printed.err) == ("", f"FAIL {REFUSED}\n")
