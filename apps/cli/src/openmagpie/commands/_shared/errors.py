"""Transport / server error rendering at the command boundary."""

from __future__ import annotations

import functools
from collections.abc import Callable
from typing import Any, NoReturn, Protocol

import httpx
import typer
from pydantic import ValidationError

from openmagpie_schema.errors import clean_union_errors

from ... import console
from ...http import ApiError, AuthError
from .connections import connection_fix

CONTRACT_MISMATCH_MESSAGE = (
    "The server's response didn't match what this CLI expects, so the server and CLI "
    "are on incompatible versions. Update magpie (or point at a matching server)."
)


def _abort(message: str) -> NoReturn:
    """Say what's wrong and exit(1): a command's own refusal, before or
    instead of any request."""
    console.error(message)
    raise typer.Exit(code=1)


def _abort_contract_mismatch() -> NoReturn:
    """Print the contract-mismatch message and exit(1). One place for the
    auth identity-parse sites (status / login / device flow) that each catch a
    ValidationError from a response the CLI can't parse against its schema."""
    console.error(CONTRACT_MISMATCH_MESSAGE)
    raise typer.Exit(code=1) from None


def _union_error_lines(exc: ValidationError) -> list[tuple[str, str]]:
    """The cleaned (path, message) lines of a union ValidationError.

    Routes through `clean_union_errors` (the shared server + CLI filter): drops the
    extensible kind-union's discriminator + built-in-kind noise and strips the
    `tagged-union[...]` / plugin-member loc segments, so each path reads as the
    operator's own field (`semantic_filter.config.instructions`, `sources.0.spec.rss.url`)
    rather than union machinery. Kind-agnostic (handles the built-in AND plugin branches).
    Pydantic's "Value error, " prefix is dropped there too.
    Pure, so it's unit-testable; `_abort_union_validation_error` prints these."""
    lines: list[tuple[str, str]] = []
    for err in clean_union_errors(exc.errors()):
        path = ".".join(str(p) for p in err["loc"]) or "_"
        lines.append((path, err["msg"]))
    return lines


def _abort_union_validation_error(exc: ValidationError, *, header: str) -> NoReturn:
    """Print `header` then the cleaned per-field lines of `exc`, and exit(1). The ONE
    CLI rendering for an extensible-union validation failure, shared by every authoring
    surface that validates one: the watch action-input union + config envelope, and the
    feed source-spec set. (Kept here beside `_print_api_error`, its server-side twin.)"""
    console.error(header)
    for path, msg in _union_error_lines(exc):
        console.error(f"  {path}: {msg}")
    raise typer.Exit(code=1) from None


class _Command[**P, T](Protocol):
    """A command wrapped by `_handle_api_errors`: called as the command was,
    and its undecorated body still at `__wrapped__` (what the tests call)."""

    __wrapped__: Callable[P, T]

    def __call__(self, *args: P.args, **kwargs: P.kwargs) -> T: ...


def _handle_api_errors[**P, T](fn: Callable[P, T]) -> _Command[P, T]:
    """Translate the transport failure modes into one clean CLI exit, at
    the command boundary. Command bodies just call `ac.api.*` directly -
    no thunks. `typer.Exit` (confirm-aborts, the persistence sanity
    guards) is NOT caught, so it propagates normally. `ApiError` goes
    through `_print_api_error` so 400 field errors and structured
    4xx/5xx details both read legibly."""

    @functools.wraps(fn)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
        try:
            return fn(*args, **kwargs)
        except AuthError:
            console.error("Not authenticated. Run `magpie auth login` first.")
            raise typer.Exit(code=1) from None
        except ApiError as e:
            _print_api_error(e)
            raise typer.Exit(code=1) from None
        except ValidationError:
            # A transport-OK response the CLI can't parse against its own schema:
            # the server + CLI are on incompatible contract versions.
            _abort_contract_mismatch()
        except httpx.HTTPError:
            console.error(_unreachable_message())
            raise typer.Exit(code=1) from None

    return wrapper


def _unreachable_message() -> str:
    """One clean 'can't reach the server' line, naming where the CLI points so
    a wrong URL is obvious. Shared by this command-boundary handler and the
    login flow."""
    server = _server_url()
    where = f" at {server}" if server else ""
    return f"Couldn't reach the OpenMagpie server{where}. Check the server is running and the URL is correct."


def _is_missing_endpoint(e: ApiError) -> bool:
    """Whether a request failed for want of its route: every 404 the API
    sends is JSON, so a page instead means a server older than the command
    (or not this API)."""
    return e.status == 404 and not isinstance(e.body, dict)


def _missing_endpoint_message() -> str:
    """A 404 page rather than the API's JSON: the route isn't on this server."""
    server = _server_url()
    where = f" at {server}" if server else ""
    return (
        f"The OpenMagpie server{where} doesn't have this command yet (HTTP 404). "
        "Update the server, or check the URL is correct."
    )


def _server_url() -> str | None:
    """The CLI's effective server URL, or None if no app context is bound."""
    from ...context import app_ctx

    try:
        return app_ctx().config.server_url
    except RuntimeError:
        return None


def _print_api_error(e: ApiError) -> None:
    """Pretty-print a server-side error.

    On 400 the body is the serializer's flat `{path: [messages]}` shape, or a
    coded refusal (`{"error","detail"}`, printed as its detail alone)
    (`{"data": {"streams[0].spec.kind": ["..."]}}`); walk it and print
    one line per leaf. Non-400 (404/409/5xx) carry a structured
    `{"error","detail"}`; surface the `detail`/`error` string only -
    never the whole body, which can carry tokens on other endpoints.
    """
    if e.status == 400 and _is_coded_refusal(e.body):
        # A refusal with its own code (`client_outdated`, `chain_full`): the
        # detail is the message, not a field that failed.
        console.error(f"Refused: {e.body['detail']}")
        return
    if e.status == 400 and isinstance(e.body, dict):
        console.error("Validation error:")
        for line in _flatten_errors(e.body):
            console.error(f"  {line}")
        return
    if e.status == 409 and (fix := connection_fix(e.body)):
        # Refused for want of a connection: the server says what's wrong, the
        # CLI the command that fixes it.
        console.error(e.body["detail"])
        console.hint(fix)
        return
    if _is_missing_endpoint(e):
        console.error(_missing_endpoint_message())
        return
    detail = ""
    if isinstance(e.body, dict):
        for key in ("detail", "error"):
            val = e.body.get(key)
            if isinstance(val, str) and val:
                detail = f" {val}"
                break
    console.error(f"Server returned an error (HTTP {e.status}).{detail}")


def _is_coded_refusal(body: Any) -> bool:
    """Whether a body is the `{"error": <code>, "detail": <message>}`
    envelope rather than a serializer's per-field errors."""
    return isinstance(body, dict) and isinstance(body.get("error"), str) and isinstance(body.get("detail"), str)


def _flatten_errors(body: Any, prefix: str = "") -> list[str]:
    """DFS over the error dict; yield `path: message` strings.

    The value at each leaf is typically a list of strings, but the
    server also emits a top-level "detail" key for non-field errors, so
    handle scalars too.
    """
    out: list[str] = []
    if isinstance(body, dict):
        for key, val in body.items():
            child_prefix = f"{prefix}.{key}" if prefix else key
            out.extend(_flatten_errors(val, child_prefix))
    elif isinstance(body, list):
        for i, item in enumerate(body):
            if isinstance(item, (dict, list)):
                out.extend(_flatten_errors(item, f"{prefix}[{i}]"))
            else:
                out.append(f"{prefix or '_'}: {item}")
    else:
        out.append(f"{prefix or '_'}: {body}")
    return out
