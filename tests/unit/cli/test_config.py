"""madmp config show: every setting, the secrets masked."""

from madmp.cli import main
from madmp.settings import Settings

NAMES = [name.upper() for name in Settings.model_fields]


def test_show_prints_every_setting_the_secrets_masked(monkeypatch, capsys):
    for name in NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DMP_DB_HOST", "dmp-postgres")
    monkeypatch.setenv("DMP_DB_PASSWORD", "s3cret")
    assert main(["config", "show"]) == 0
    out = capsys.readouterr().out
    assert [line.split()[0] for line in out.splitlines()] == NAMES
    assert "dmp-postgres" in out and "s3cret" not in out
    assert any(line.split() == ["DMP_DB_PASSWORD", "set"] for line in out.splitlines())
    assert any(
        line.split() == ["DMP_DB_NAME", "not", "set"] for line in out.splitlines()
    )


def test_a_value_that_does_not_hold_fails_every_command(monkeypatch, capsys):
    monkeypatch.setenv("DMP_DB_PORT", "x")
    assert main(["config", "show"]) == 1
    assert "FAIL 1 setting problem(s):" in capsys.readouterr().err
