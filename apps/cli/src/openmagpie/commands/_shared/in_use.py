"""A delete refused because watches still use what it deletes (a feed they
read, 409 `feed_in_use`; a saved webhook or signal their steps send to,
`webhook_in_use` / `openbower_signal_in_use`; a connection their steps run
on or post through, `llm_connection_in_use` / `slack_connection_in_use`):
the server's words name the
newest few watches; the CLI points at the command that lists them all."""

from __future__ import annotations

from collections.abc import Collection, Iterator
from contextlib import contextmanager

import typer

from ... import console
from ...http import ApiError
from .errors import _is_coded_refusal


@contextmanager
def _refused_while_in_use(*, list_command: str, codes: Collection[str]) -> Iterator[None]:
    """Around a delete: a refusal coded any of `codes` prints the server's
    words and `list_command` (the watches using it), then exits 1; any other
    error goes on to the command's error handling."""
    coded = frozenset(codes)
    if not coded:
        raise ValueError("_refused_while_in_use needs the refusal's codes")
    try:
        yield
    except ApiError as e:
        if e.status != 409 or not _is_coded_refusal(e.body) or e.body["error"] not in coded:
            raise
        console.error(e.body["detail"])
        console.hint(f"List them: {list_command}")
        raise typer.Exit(code=1) from e
