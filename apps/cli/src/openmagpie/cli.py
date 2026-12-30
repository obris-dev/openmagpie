"""Root Typer app + subcommand registration."""

from __future__ import annotations

import typer

# `activity export` lives in its own module (its size would push activity.py over
# the file-length cap) but registers onto activity.py's `activity_app` via an
# @activity_app.command decorator; importing it here runs that decorator. The only
# command split this way, hence the side-effect import (F401).
from .commands import activity_export as _activity_export  # noqa: F401
from .commands.activity import activity_app
from .commands.auth import auth_app
from .commands.backfill import backfill_app
from .commands.connection import connection_app
from .commands.delivery import delivery_app
from .commands.feed import feed_app
from .commands.llm import llm_app
from .commands.openbower import openbower_app
from .commands.telemetry import telemetry_app
from .commands.upgrade import upgrade
from .commands.version import version
from .commands.watch import watch_app
from .commands.webhook import webhook_app
from .context import AppContext, bind_app_ctx, unbind_app_ctx
from .update_check import maybe_nudge

app = typer.Typer(
    name="magpie",
    help="The magpie CLI. Talk to an OpenMagpie server.",
    no_args_is_help=True,
)


@app.callback()
def main(
    ctx: typer.Context,
    server: str | None = typer.Option(
        None,
        "--server",
        "-s",
        help="OpenMagpie server URL override for this invocation.",
    ),
) -> None:
    """Build the shared AppContext (config + resource API) and bind it
    into the ContextVar so every subcommand can pull it via `app_ctx()`.
    """
    obj = AppContext(server_url=server)
    token = bind_app_ctx(obj)
    ctx.call_on_close(obj.close)
    ctx.call_on_close(lambda: unbind_app_ctx(token))
    # After the command's own output: the ambient once-a-day "newer magpie available"
    # nudge (stderr, TTY-only, opt-out via MAGPIE_NO_UPDATE_CHECK). No-ops when the
    # cached check is fresh, so it adds no per-command network cost.
    ctx.call_on_close(lambda: maybe_nudge(ctx.invoked_subcommand))


app.add_typer(auth_app, name="auth", help="Sign in / out and inspect identity.")
app.add_typer(
    feed_app,
    name="feed",
    help="Curate + read feeds (the source set watches subscribe to).",
)
app.add_typer(
    watch_app,
    name="watch",
    help="Build + manage watches (a feed subscription + action chain).",
)
app.add_typer(
    webhook_app,
    name="webhook",
    help="Saved webhooks: set up once, named, and tested.",
)
app.add_typer(
    connection_app,
    name="connection",
    help="Connections: the services the server works with for you (OpenBower, LLMs, Slack), each secret saved once.",
)
app.add_typer(
    llm_app,
    name="llm",
    help="LLMs: the models a semantic filter or Extract step can run on (the connections are `magpie connection`).",
)
app.add_typer(
    openbower_app,
    name="openbower",
    help="OpenBower: its saved signals (the connection itself is `magpie connection`).",
)
app.add_typer(
    activity_app,
    name="activity",
    help="Audit an action's runs: summary / list / one in full / export.",
)
app.add_typer(
    delivery_app,
    name="delivery",
    help="Audit an action's outbound webhook calls.",
)
app.add_typer(
    backfill_app,
    name="backfill",
    help="Re-run an action over the previous step's passes: submit / status / list.",
)
app.add_typer(
    telemetry_app,
    name="telemetry",
    help="Read or set this instance's anonymous-telemetry mode.",
)
# Bare top-level verbs (not noun groups).
app.command(name="version", help="Show the CLI + connected-server versions.")(version)
app.command(name="upgrade", help="Update the magpie CLI to the latest release.")(upgrade)
