"""The ``madmp`` command, a group of commands per area. The exit code is 0
when every item passed, 1 otherwise, a variable whose value does not hold
among them.
"""

from __future__ import annotations

import argparse
import sys

from madmp.cli import api, assess, config, dsw, packages, store, validate
from madmp.errors import SettingsError

GROUPS = (config, validate, assess, packages, store, api, dsw)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="madmp",
        description="The settings, the maDMP definitions, the assessment of "
        "DMPs, the DS Wizard packages, the DMP database and its API, and a DS "
        "Wizard instance.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for group in GROUPS:
        group.add_commands(commands)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return args.run(args)
    except SettingsError as err:
        print(f"FAIL {err}", file=sys.stderr)
        return 1
