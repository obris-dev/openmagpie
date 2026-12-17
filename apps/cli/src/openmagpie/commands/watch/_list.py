"""`magpie watch list`: the account's watches, newest first, or with a scope
flag only the ones using something: `--feed` (the watches that read a feed,
its own route) or `--webhook` (the watches with a step that sends to a saved
webhook, its own route). The scoped lists are the full set behind a refused
`feed delete` / `webhook delete`, which name only the first few."""

from __future__ import annotations

import typer

from ... import console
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


@watch_app.command("list")
@_handle_api_errors
def list_(
    feed: str | None = typer.Option(None, "--feed", help="Only the watches that read this feed (a feed id)."),
    webhook: str | None = typer.Option(
        None, "--webhook", help="Only the watches with a step that sends to this saved webhook (a webhook id)."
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
    the ones that read that feed; with `--webhook`, only the ones with a step
    that sends to that saved webhook.

    Cursor-paginated: on a terminal it prompt-pages (Fetch next page? [Y/n]);
    piped/`-o` it emits one page plus the next cursor for a scripted loop."""
    if feed is not None and webhook is not None:
        _abort("Give --feed or --webhook, not both.")
    for flag, given in (("--feed", feed), ("--webhook", webhook)):
        if given == "":
            # Empty (an unset shell variable, say), it would list every watch.
            _abort(f"{flag} needs an id: leave it out to list every watch.")
    if feed:
        empty = "No watches read this feed."
    elif webhook:
        empty = "No watches send to this webhook."
    else:
        empty = "No watches yet. Try `magpie watch template`."
    _emit_columns_paginated(
        fetch=lambda cursor, lim: _list_page(after=cursor, limit=lim, feed_id=feed, webhook_id=webhook),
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


def _list_page(*, after: str | None, limit: int | None, feed_id: str | None, webhook_id: str | None = None):
    """One page of `watch list`. A 404 on a scope flag is either a feed or
    webhook that doesn't exist (the server's own answer stands) or a server
    from before its watches could be listed: tell those apart by reading it."""
    api = app_ctx().api
    try:
        return api.watch.list(after=after, limit=limit, feed_id=feed_id, webhook_id=webhook_id)
    except ApiError as e:
        if e.status != 404 or not (feed_id or webhook_id):
            raise
        if feed_id:
            api.feed.get(feed_id)  # a missing feed raises its own 404 here
            flag, noun = "--feed", "a feed's"
        else:
            assert webhook_id is not None
            api.webhook.get(webhook_id)  # a missing webhook raises its own 404 here
            flag, noun = "--webhook", "a webhook's"
        console.error(f"This server can't list {noun} watches yet. Upgrade the server to use {flag}.")
        raise typer.Exit(code=1) from e
