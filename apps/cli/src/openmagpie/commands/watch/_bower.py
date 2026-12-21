"""`magpie watch connect-bower`: send a watch's posts to OpenBower.

Saves a custom signal in Settings | OpenBower (`magpie openbower signal
list`) and adds a `bower` action sending to it, or points one of the
watch's (`--action`) at it: an existing signal, by its webhook URL
(`--webhook-url`, read from piped stdin or a hidden prompt), or a new one
created through the account's OpenBower connection (`--new`: `magpie
connection create --kind openbower --url <address>`), its name and columns
given in a file (`-f`; `--template` prints the starting one), edited in
$EDITOR on a terminal, or the server's starting ones (`_bower_columns.py`).
The webhook URL is never read from argv.
"""

from __future__ import annotations

import io
import os
import stat
import sys
from typing import NoReturn

import typer
import yaml
from pydantic import ValidationError

from openmagpie_schema.connections import ConnectionKind
from openmagpie_schema.watch import (
    BowerConnectExisting,
    BowerConnectInput,
    BowerConnectNew,
    BowerConnectResponse,
    BowerConnectStepNotSavedResponse,
)
from openmagpie_schema.watch_enums import DeliveryCadence, WatchActionKind

from ... import console
from ...context import app_ctx
from ...http import ApiError
from .._shared import (
    _abort_unexpected,
    _abort_union_validation_error,
    _emit_doc,
    _handle_api_errors,
    _open_editor_or_abort,
    _read_file_or_abort,
    _read_secret,
)
from .._shared.connections import create_command
from .._shared.errors import _is_coded_refusal
from ._actions import _print_action_detail
from ._apps import watch_app
from ._bower_columns import columns_seed, parse_columns
from ._bower_words import SAVED, print_columns, words_for

# The 409 a connect answers when the signal was saved but the action wasn't.
STEP_NOT_SAVED = BowerConnectStepNotSavedResponse.model_fields["error"].default
# How to connect OpenBower, as `magpie connection create` takes it.
_CONNECT_OPENBOWER = create_command(ConnectionKind.OPENBOWER)
# The flag before the key was saved once; kept hidden so it says what to do.
_API_URL_GONE = (
    f"--api-url is gone: save the OpenBower server and key once with `{_CONNECT_OPENBOWER}`, "
    "then create the signal with --new."
)


@watch_app.command("connect-bower")
@_handle_api_errors
def connect_bower(
    watch_id: str = typer.Argument(..., help="Watch id (from `magpie watch list`)."),
    webhook_url: bool = typer.Option(
        False, "--webhook-url", help="Connect an existing signal by its webhook URL, piped or typed when asked."
    ),
    new: bool = typer.Option(False, "--new", help="Create a new signal through the account's OpenBower connection."),
    api_url: str = typer.Option("", "--api-url", hidden=True),
    name: str = typer.Option(
        "", "--name", help="What to call the signal here (and a new one in OpenBower). If not given, the watch's name."
    ),
    label: str = typer.Option("", "--label", hidden=True),
    fields: str = typer.Option(
        "", "--fields", help="Post fields to send, comma-separated, in that order (e.g. title,url)."
    ),
    digest: int | None = typer.Option(
        None,
        "--digest",
        min=1,
        help="Send posts in batches every this many seconds. Omit to send each as it matches (with --action, to keep its own).",
    ),
    rank: int | None = typer.Option(
        None, "--rank", "-r", min=0, help="Where the action goes in the chain (0-based). If not given, it goes last."
    ),
    file: str | None = typer.Option(
        None,
        "--file",
        "-f",
        help="A new signal's name and columns, YAML/JSON ('-' for stdin). If not given, they open in $EDITOR on a terminal.",
    ),
    template: bool = typer.Option(
        False, "--template", help="Print a new signal's starting file (what $EDITOR opens) for -f, then stop."
    ),
    output: str | None = typer.Option(None, "--output", "-o", help="With --template, write the file there."),
    action: str = typer.Option(
        "", "--action", "-a", help="An OpenBower action of the watch to send to the signal, instead of adding one."
    ),
    dry_run: bool = typer.Option(False, "--dry-run", "-n", help="Show what it would connect, then stop."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt. Required for piped input."),
) -> None:
    """Send a watch's posts to an OpenBower signal, as rows.

    With --webhook-url, connects an existing signal: its columns are matched
    to the post fields by name. With --new, creates a signal through the
    account's OpenBower connection (`magpie connection create`): on a
    terminal its name and columns open in $EDITOR, starting with every output
    of the actions before it, then the post's title and url (rename, remove,
    add; -f gives them as a file; with no terminal it takes them as they
    start; --template prints that file to edit and give with -f). --fields
    sends only the post fields it names, in that order; --dry-run lists the
    columns it would make. Either way the signal
    is saved (`magpie openbower signal list`, named --name) and the watch
    gets a `bower` action sending to it, or --action's action is pointed at it."""
    if api_url:
        # The address given, so the hint runs as typed.
        console.error(_API_URL_GONE.replace("<address>", api_url))
        raise typer.Exit(code=1)
    if webhook_url == new:
        raise typer.BadParameter(
            "give --webhook-url to connect an existing signal, or --new to create one "
            f"(with the OpenBower connection: `{_CONNECT_OPENBOWER}`)",
            param_hint="--webhook-url / --new",
        )
    if action and rank is not None:
        raise typer.BadParameter(
            "--action sends an existing action to the signal; leave out --rank", param_hint="--rank"
        )
    if (file is not None or template) and (webhook_url or fields):
        flag = "-f" if file is not None else "--template"
        raise typer.BadParameter(
            f"{flag} is a new signal's name and columns; leave out --webhook-url and --fields", param_hint=flag
        )
    if template and file is not None:
        raise typer.BadParameter("--template prints a file to give with -f; leave out -f", param_hint="--template")
    if output is not None and not template:
        raise typer.BadParameter("-o writes the --template file; give --template too", param_hint="-o")
    if new and file is None and not fields and not template and _stdin_is_piped():
        raise typer.BadParameter(
            "stdin is piped: give the columns with -f -, or run with < /dev/null to take the starting ones",
            param_hint="-f",
        )
    if not yes and not dry_run and not template and not sys.stdin.isatty():
        # Only --webhook-url reads anything (the URL), so only it has a prompt to offer.
        prompt = ", or run without the pipe to paste the URL at a hidden prompt" if webhook_url else ""
        console.error(
            f"Input is piped, so there is no prompt to confirm. Check it with --dry-run, then re-run with --yes{prompt}."
        )
        raise typer.Exit(code=1)
    # When it sends, only when asked: a new action sends each post as it comes,
    # and --action's keeps its own.
    timing = {"delivery": DeliveryCadence.DIGEST, "digest_interval_seconds": digest} if digest is not None else {}
    given_name = (name or label).strip()  # --label, its older flag
    # Only what was given, so the server keeps (or defaults) the rest.
    common: dict[str, object] = {
        **({"fields": _field_names(fields)} if fields else {}),
        **timing,
        **({"rank": rank} if rank is not None else {}),
        **({"name": given_name} if given_name else {}),
        **({"step_id": action} if action else {}),
    }
    try:
        if webhook_url:
            body: BowerConnectInput = BowerConnectExisting.model_validate(
                {"webhook_url": _read_webhook_url(), **common}
            )
        else:
            body = BowerConnectNew.model_validate({"new_signal": True, **common})
            if template:
                _emit_doc(_seed(watch_id, body, action), format="yaml", output=output)
                return
            if file is not None:
                given: str | None = sys.stdin.read() if file == "-" else _read_file_or_abort(file)
            elif not fields and sys.stdin.isatty():
                # The server's starting columns, to edit before anything is made.
                given = _open_editor_or_abort(_seed(watch_id, body, action))
            else:
                given = None
            if given is not None:
                edited = parse_columns(given)
                file_name = (edited.name or "").strip()
                if file is not None and file_name and given_name and file_name != given_name:
                    raise typer.BadParameter(
                        "name the signal in the file or with --name, not both", param_hint="--name"
                    )
                columns = [column.model_dump(mode="json") for column in edited.columns]
                body = BowerConnectNew.model_validate(
                    {"new_signal": True, **common, **({"name": file_name} if file_name else {}), "columns": columns}
                )
    except ValidationError as exc:
        _abort_union_validation_error(exc, header="Connect error:")
    api = app_ctx().api.watch
    preview = _dry_run(watch_id, body)
    _refuse_an_older_server(preview)
    words = words_for(body, preview)
    print_columns(words.preview.format(name=preview.signal_name, id=preview.signal_id), preview, body)
    if not body.name and words is not SAVED:
        _say_if_numbered(watch_id, preview.signal_name)
    if dry_run:
        console.warn("Dry run only. Nothing was changed.")
        return
    if not yes:
        if not typer.confirm(words.question):
            console.warn("Aborted.")
            raise typer.Exit(code=1)
    try:
        connected = api.connect_bower(watch_id, body)
    except ApiError as e:
        if e.status == 409 and _is_coded_refusal(e.body) and e.body["error"] == STEP_NOT_SAVED:
            _say_step_not_saved(BowerConnectStepNotSavedResponse.model_validate(e.body), watch_id, body)
        raise
    if connected.dry_run or connected.action is None or connected.signal_id is None:
        raise _abort_unexpected("the connect did not report the action it saved", connected.external_id, noun="signal")
    console.success(words.done.format(name=connected.signal_name, id=connected.signal_id))
    verb = "Sent action" if action else "Added action"
    _print_action_detail(connected.action, title=f"{verb} {connected.action.id} to it:")


def _dry_run(watch_id: str, body: BowerConnectInput) -> BowerConnectResponse:
    """The connect's dry run, refused if the server says it made anything."""
    preview = app_ctx().api.watch.connect_bower(watch_id, body, dry_run=True)
    if not preview.dry_run or (isinstance(body, BowerConnectNew) and preview.external_id):
        raise _abort_unexpected(
            "asked for a dry run but the server reported a created signal", preview.external_id, noun="signal"
        )
    return preview


def _say_if_numbered(watch_id: str, label: str) -> None:
    """Named after the watch, but another signal has that name: say so, so
    the number isn't a surprise."""
    watch_name = app_ctx().api.watch.get(watch_id).name
    if label != watch_name:
        console.warn(f"Another signal is named {watch_name}, so this one is {label}. --name gives it another.")


def _stdin_is_piped() -> bool:
    """Whether stdin is a pipe or a file (data given), not a terminal or nothing."""
    try:
        mode = os.fstat(sys.stdin.fileno()).st_mode
    except (OSError, ValueError, TypeError, AttributeError, io.UnsupportedOperation):
        return False
    return stat.S_ISFIFO(mode) or stat.S_ISREG(mode)


def _refuse_an_older_server(preview: BowerConnectResponse) -> None:
    """Stop at the dry run, before anything is made, when the server is
    older than this CLI: this one's dry run says what fills each column
    (`source`, on at least one), an older one's never does. Going on, an
    older server would make or connect the signal and add an action, then
    answer in a shape this CLI can't read, so a re-run would make another.
    It's told to upgrade, never worked around."""
    if preview.columns and all(column.source is None for column in preview.columns):
        console.error(
            "The OpenMagpie server is older than this CLI. "
            "Update the server, or use the CLI version that matches it. Nothing was changed."
        )
        raise typer.Exit(code=1)


def _say_step_not_saved(refusal: BowerConnectStepNotSavedResponse, watch_id: str, body: BowerConnectInput) -> NoReturn:
    """The signal is saved but the action isn't: the server's words, then the
    action that sends to it, ready to add where it was asked to go (or to set
    on --action's), so a retry never makes a second signal. Exits 1."""
    console.error(refusal.detail)
    sends: dict[str, object] = {
        "signal_id": refusal.signal_id,
        "columns": refusal.model_dump(mode="json")["column_map"],
    }
    # When it sends, as asked (--digest); an action without one sends each post as it comes.
    sends |= body.model_dump(mode="json", include={"delivery", "digest_interval_seconds"}, exclude_unset=True)
    if body.step_id:
        # An action sends to its own URL or to a saved signal, never both: `url: null` clears its own.
        console.hint(f"Run `magpie watch action edit {body.step_id}` and set these:")
        console.log(yaml.safe_dump({"url": None, **sends}, sort_keys=False, allow_unicode=True))
    else:
        place = f" --rank {body.rank}" if body.rank is not None else ""
        console.hint(
            f"Save this as step.yaml and run `magpie watch action add --watch {watch_id}{place} -f step.yaml`:"
        )
        config = {"kind": WatchActionKind.BOWER.value, "config": sends}
        console.log(yaml.safe_dump(config, sort_keys=False, allow_unicode=True))
    raise typer.Exit(code=1)


def _seed(watch_id: str, body: BowerConnectNew, action: str) -> str:
    """The editor's file: the server's starting columns (a dry run's) and the
    other fields the action could send (its own, or a new one's at its rank:
    the post's, and the outputs of the actions above it)."""
    api = app_ctx().api.watch
    starting = _dry_run(watch_id, body)
    if action:
        return columns_seed(starting, api.get_action_inputs(action), more=f"magpie watch action fields {action}")
    kind = WatchActionKind.BOWER.value
    fields = api.get_watch_inputs(watch_id, kind, rank=body.rank)
    place = f" --rank {body.rank}" if body.rank is not None else ""
    return columns_seed(starting, fields, more=f"magpie watch action fields --watch {watch_id} --kind {kind}{place}")


def _field_names(fields: str) -> list[str]:
    """`title, url` -> ["title", "url"]; blanks between commas dropped."""
    return [name.strip() for name in fields.split(",") if name.strip()]


def _read_webhook_url() -> str:
    """The signal's webhook URL, never from argv (its token is the
    credential): the first line of piped stdin, else a hidden prompt."""
    url = _read_secret("Webhook URL")
    if not url:
        console.error("No webhook URL. Pipe it on stdin or run interactively.")
        raise typer.Exit(code=1)
    return url
