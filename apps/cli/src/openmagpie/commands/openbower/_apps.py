"""The typer apps for `magpie openbower`: the group, and its `signal`
sub-app. Split out so the verb modules register onto them without
importing each other."""

from __future__ import annotations

from importlib import resources

import typer

# The commented starter `signal template` prints and `signal create` opens.
SIGNAL_TEMPLATE_YAML = (
    resources.files("openmagpie").joinpath("openbower_signal_template.yaml").read_text(encoding="utf-8")
)

openbower_app = typer.Typer(no_args_is_help=True)
signal_app = typer.Typer(no_args_is_help=True)
openbower_app.add_typer(
    signal_app,
    name="signal",
    help="Saved signals: an OpenBower signal made here or imported by its webhook URL, its columns from OpenBower.",
)
