"""The typer app for the `connection` command group. Split out so the verb
modules register onto it without importing each other."""

from __future__ import annotations

import typer

connection_app = typer.Typer(no_args_is_help=True)
# Verbs only one kind has live under that kind's name, so the shared verbs
# (create, list, edit, check, delete) stay ones every kind answers.
slack_app = typer.Typer(no_args_is_help=True)
connection_app.add_typer(slack_app, name="slack", help="Slack-specific commands.")
