"""The typer app for the `connection` command group. Split out so the verb
modules register onto it without importing each other."""

from __future__ import annotations

import typer

connection_app = typer.Typer(no_args_is_help=True)
