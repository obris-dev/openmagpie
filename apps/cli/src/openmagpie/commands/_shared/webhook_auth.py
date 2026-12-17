"""A webhook's auth set as one setting from the command line, shared by
`magpie watch action auth` (a step's own target) and `magpie webhook auth`
(a saved webhook): the kinds as typed, which option each takes, and the auth
built and put into a target's dict. No I/O here: each command reads the
secret (hidden, never from argv) and says what changed in its own words."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from openmagpie_schema.watch_actions import ApiKeyAuth, BasicAuth, BearerAuth
from openmagpie_schema.watch_enums import WebhookAuthKind


class AuthChoice(StrEnum):
    """The kinds as typed on the command line, and `none` to clear it."""

    BEARER = "bearer"
    BASIC = "basic"
    API_KEY = "api-key"
    NONE = "none"


_AuthModel = type[BearerAuth | BasicAuth | ApiKeyAuth]

# Each kind as the config names it, and its model (which checks it, names
# the field holding its secret and the header it's sent as).
AUTH_KINDS: dict[AuthChoice, tuple[WebhookAuthKind, _AuthModel]] = {
    AuthChoice.BEARER: (WebhookAuthKind.BEARER, BearerAuth),
    AuthChoice.BASIC: (WebhookAuthKind.BASIC, BasicAuth),
    AuthChoice.API_KEY: (WebhookAuthKind.API_KEY, ApiKeyAuth),
}

AUTH_HELP = "bearer, basic, api-key (`api_key` in a config file), or none to clear it."
USERNAME_HELP = "basic: the username."
HEADER_HELP = "api-key: the header it's sent in, e.g. X-API-Key."


def auth_option_problem(kind: AuthChoice, *, username: str | None, header: str | None) -> str | None:
    """What's wrong with the options given for `kind`, or None: `--username`
    goes with basic and only basic, `--header` with api-key and only it."""
    for needs, option, value in ((AuthChoice.BASIC, "--username", username), (AuthChoice.API_KEY, "--header", header)):
        if kind is needs and value is None:
            return f"{needs.value} needs {option}."
        if kind is not needs and value is not None:
            return f"{option} is only for {needs.value}."
    return None


def apply_auth(
    target: dict[str, Any], kind: AuthChoice, *, secret: str, username: str | None, header: str | None
) -> list[str]:
    """Set `target`'s `auth` to `kind` (`none` clears it), the auth checked by
    its model first (raises `pydantic.ValidationError`). A header in
    `headers` that the auth now sends (by the schema's rule, in any case) is
    removed, as the server refuses both; returns the removed names."""
    if kind is AuthChoice.NONE:
        target["auth"] = None
        return []
    auth_kind, model = AUTH_KINDS[kind]
    plain = {name: value for name, value in (("username", username), ("header", header)) if value is not None}
    auth = model.model_validate({"kind": auth_kind, model.SECRET_FIELD: secret, **plain})
    sends = auth.header_name().lower()
    headers = target.get("headers") or {}
    removed = [name for name in headers if name.strip().lower() == sends]
    target["headers"] = {name: value for name, value in headers.items() if name not in removed}
    target["auth"] = auth.model_dump(mode="json")
    return removed


def secret_name(kind: AuthChoice) -> str:
    """The name of `kind`'s secret (token, password, key)."""
    return AUTH_KINDS[kind][1].SECRET_FIELD
