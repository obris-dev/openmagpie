"""`magpie watch list`: the account's watches, newest first, or with a scope
flag only the ones using something: `--feed` (the watches that read a feed),
`--webhook` / `--signal` (the watches with a step that sends to a saved
webhook / OpenBower signal), `--connection` (a step that uses a connection:
an LLM it runs on, a Slack workspace it posts through), each its own route.
The scoped lists are the full set behind a refused `feed delete` / `webhook
delete` / `openbower signal delete` / `connection delete`, which name only
the first few."""

from __future__ import annotations

from collections.abc import Callable
from typing import NamedTuple

import typer

from ... import console
from ...api import Api
from ...api.watch import WatchListResponse
from ...context import app_ctx
from ...http import ApiError
from .._shared import (
    _abort,
    _columns_option,
    _emit_columns_paginated,
    _handle_api_errors,
    _jsonl_rows_option,
    _list_output_option,
    _print_columns_option,
    _transpose_option,
)
from ._apps import watch_app
from ._render import _WATCH_COLUMNS


class _Scope(NamedTuple):
    """One scope flag: what's said when it lists nothing, whose watches an
    older server can't list ("a feed's"), how a page of them is read (its own
    route), and how the thing it names is read (a missing one is that read's
    own 404; None where the route's own 404 stands, a scope every server
    with the flag can list)."""

    flag: str
    empty: str
    whose: str
    page: Callable[[Api, str, str | None, int | None], WatchListResponse]
    read: Callable[[Api, str], object] | None


_FEED = _Scope(
    "--feed",
    "No watches read this feed.",
    "a feed's",
    lambda api, id_, after, limit: api.watch.list(after=after, limit=limit, feed_id=id_),
    lambda api, id_: api.feed.get(id_),
)
_WEBHOOK = _Scope(
    "--webhook",
    "No watches send to this webhook.",
    "a webhook's",
    lambda api, id_, after, limit: api.watch.list(after=after, limit=limit, webhook_id=id_),
    lambda api, id_: api.webhook.get(id_),
)
_SIGNAL = _Scope(
    "--signal",
    "No watches send to this signal.",
    "a signal's",
    lambda api, id_, after, limit: api.watch.list(after=after, limit=limit, signal_id=id_),
    lambda api, id_: api.openbower_signal.get(id_),
)
_CONNECTION = _Scope(
    "--connection",
    "No watches have a step that uses this connection.",
    "a connection's",
    lambda api, id_, after, limit: api.watch.list(after=after, limit=limit, connection_id=id_),
    None,
)


@watch_app.command("list")
@_handle_api_errors
def list_(
    feed: str | None = typer.Option(None, "--feed", help="Only the watches that read this feed (a feed id)."),
    webhook: str | None = typer.Option(
        None, "--webhook", help="Only the watches with a step that sends to this saved webhook (a webhook id)."
    ),
    signal: str | None = typer.Option(
        None, "--signal", help="Only the watches with a step that sends to this saved OpenBower signal (a signal id)."
    ),
    connection: str | None = typer.Option(
        None,
        "--connection",
        help="Only the watches with a step that uses this connection: an LLM it runs on, or a Slack workspace "
        "it posts through (a connection id; the default LLM's includes the steps that name none).",
    ),
    after: str | None = typer.Option(None, "--after", help="Cursor (watch id) to page after."),
    limit: int | None = typer.Option(None, "--limit", "-l", help="Rows per page."),
    columns: str | None = _columns_option(),
    transpose: bool = _transpose_option("watch"),
    print_columns: bool = _print_columns_option("watch"),
    jsonl: bool = _jsonl_rows_option("watch"),
    output: str | None = _list_output_option(paginated=True),
) -> None:
    """List watches in the caller's account, newest first; with `--feed`, only
    the ones that read that feed; with `--webhook` / `--signal`, only the ones
    with a step that sends to that saved webhook / OpenBower signal; with
    `--connection`, only the ones with a step that uses that connection (runs
    on that LLM, posts through that Slack workspace).

    Cursor-paginated: on a terminal it prompt-pages (Fetch next page? [Y/n]);
    piped/`-o` it emits one page plus the next cursor for a scripted loop."""
    scopes = ((_FEED, feed), (_WEBHOOK, webhook), (_SIGNAL, signal), (_CONNECTION, connection))
    given = [(scope, id_) for scope, id_ in scopes if id_ is not None]
    if len(given) > 1:
        _abort("Give only one of --feed, --webhook, --signal or --connection.")
    scoped = given[0] if given else None
    if scoped and scoped[1] == "":
        # Empty (an unset shell variable, say), it would list every watch.
        _abort(f"{scoped[0].flag} needs an id: leave it out to list every watch.")
    empty = scoped[0].empty if scoped else "No watches yet. Try `magpie watch template`."
    _emit_columns_paginated(
        fetch=lambda cursor, lim: _list_page(after=cursor, limit=lim, scoped=scoped),
        after=after,
        limit=limit,
        record_of=lambda w, _: w.model_dump(mode="json"),
        default_columns=_WATCH_COLUMNS,
        columns=columns,
        transpose=transpose,
        print_columns=print_columns,
        jsonl=jsonl,
        output=output,
        empty_msg=empty,
    )


def _list_page(*, after: str | None, limit: int | None, scoped: tuple[_Scope, str] | None = None) -> WatchListResponse:
    """One page of `watch list`, every watch or the `scoped` ones. A 404 on a
    scope is either a feed, webhook, signal or connection that doesn't exist (the
    server's own answer stands) or a server from before its watches could be
    listed: tell those apart by reading it."""
    api = app_ctx().api
    if scoped is None:
        return api.watch.list(after=after, limit=limit)
    scope, id_ = scoped
    try:
        return scope.page(api, id_, after, limit)
    except ApiError as e:
        if e.status != 404 or scope.read is None:
            raise
        scope.read(api, id_)  # a missing one raises its own 404 here
        console.error(f"This server can't list {scope.whose} watches yet. Upgrade the server to use {scope.flag}.")
        raise typer.Exit(code=1) from e
