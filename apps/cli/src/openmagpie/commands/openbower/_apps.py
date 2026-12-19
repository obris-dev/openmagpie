"""The typer apps for `magpie openbower`: the group, and its `signal`
sub-app. Split out so the verb modules register onto them without
importing each other."""

from __future__ import annotations

import typer

openbower_app = typer.Typer(no_args_is_help=True)
signal_app = typer.Typer(no_args_is_help=True)
openbower_app.add_typer(
    signal_app,
    name="signal",
    help="Saved signals: an OpenBower signal by its webhook URL, named once, its columns read from OpenBower.",
)
