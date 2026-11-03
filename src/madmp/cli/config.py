"""The ``madmp config`` commands: ``show``."""

from __future__ import annotations

import argparse

from pydantic import SecretStr

from madmp.settings import Settings, read


def _shown(value: object) -> str:
    """A value as ``config show`` prints it; a secret only says whether it is
    set."""
    if value is None:
        return "not set"
    return "set" if isinstance(value, SecretStr) else str(value)


def lines(settings: Settings) -> list[str]:
    """One line per setting: its variable, then its value."""
    names = [name.upper() for name in type(settings).model_fields]
    width = max(len(name) for name in names)
    return [
        f"{name:<{width}}  {_shown(getattr(settings, name.lower()))}" for name in names
    ]


def _show(args: argparse.Namespace) -> int:
    """Print the settings madmp reads, the secrets masked."""
    for line in lines(read()):
        print(line)
    return 0


def add_commands(commands: argparse._SubParsersAction) -> None:
    """Add ``madmp config`` to the madmp command."""
    config = commands.add_parser("config", help="the settings madmp reads")
    config_commands = config.add_subparsers(dest="config_command", required=True)
    show = config_commands.add_parser(
        "show", help="print the settings, the secrets masked"
    )
    show.set_defaults(run=_show)
