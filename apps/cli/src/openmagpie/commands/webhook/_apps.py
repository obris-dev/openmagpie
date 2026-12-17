"""The typer app + template for the `webhook` command group. Split out so
the verb modules register onto it without importing each other."""

from __future__ import annotations

from importlib import resources

import typer

webhook_app = typer.Typer(no_args_is_help=True)

WEBHOOK_TEMPLATE_YAML = resources.files("openmagpie").joinpath("webhook_template.yaml").read_text(encoding="utf-8")
