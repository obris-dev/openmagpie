"""HTTP client with auto token-refresh.

Pure transport. Callers pass full path strings (typically from the
`routes` module). The client adds the server base URL, the Bearer
header, and handles the refresh-near-expiry dance.

Refresh failures bubble up as `AuthError`; commands decide whether to
ask the user to re-run `magpie auth login`.
"""

from __future__ import annotations

import os
import time
from typing import Any

import httpx

from openmagpie_schema.telemetry import SURFACE_HEADER, Surface

from .. import routes
from ..config import Config, UserInfo, load, save
from ..constants import AUTHORIZATION_HEADER, BEARER_SCHEME, TOKEN_ENV_VAR
from .errors import ApiError, AuthError, _handle, _safe_json
from .identity import _VERIFY_TLS, _user_agent, client_info

__all__ = [
    "REFRESH_LEEWAY_SECONDS",
    "REFRESH_RACE_SETTLE_SECONDS",
    "_VERIFY_TLS",
    "ApiError",
    "AuthError",
    "MagpieClient",
    "client_info",
]

REFRESH_LEEWAY_SECONDS = 5 * 60
# How long a refresh that lost a rotation race (409: another magpie process is
# rotating the same token) waits for the winner to save its pair before
# reading it back.
REFRESH_RACE_SETTLE_SECONDS = 0.5

_READ_TIMEOUT_S = 30.0
_CONNECT_TIMEOUT_S = 5.0


class MagpieClient:
    def __init__(self, config: Config) -> None:
        self.config = config
        self._client = httpx.Client(
            base_url=config.server_url,
            # Connecting gets its own, shorter limit: a host that silently drops
            # packets is tried once per resolved address, each with the full
            # connect timeout, so a flat 30s became 2 minutes against a 4-address
            # host. Reads keep 30s for slow responses (exports, big pages).
            timeout=httpx.Timeout(_READ_TIMEOUT_S, connect=_CONNECT_TIMEOUT_S),
            # X-Magpie-Surface tags server-side telemetry with the client surface
            # (the server allowlists it; see telemetry.middleware.SurfaceMiddleware).
            headers={"User-Agent": _user_agent(), SURFACE_HEADER: Surface.CLI.value},
            verify=_VERIFY_TLS,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> MagpieClient:
        return self

    def __exit__(self, *exc_info: Any) -> None:
        self.close()

    def _ambient_token(self) -> str | None:
        """A `MAGPIE_TOKEN` from the environment, or None.

        Ambient credential: read per request, takes precedence over the
        stored login, never persisted. The standard "token in an
        environment" pattern, so a box can `export MAGPIE_TOKEN=...` and
        skip `auth login` entirely.

        Whatever value it holds is sent as-is and NEVER refreshed, so it
        should be a long-lived PAT (`mgp_...`). A short-lived session
        access token would work here only until it expires, then 401 with
        no recovery (unlike a login-stored session token, which rotates).
        """
        return os.environ.get(TOKEN_ENV_VAR) or None

    def _bearer_token(self) -> str | None:
        return self._ambient_token() or self.config.access_token

    def _auth_headers(self) -> dict[str, str]:
        token = self._bearer_token()
        if token:
            return {AUTHORIZATION_HEADER: f"{BEARER_SCHEME} {token}"}
        return {}

    def _ensure_fresh_token(self) -> None:
        # An ambient MAGPIE_TOKEN is used as-is, never rotated (it isn't
        # ours to refresh, and refreshing would touch the stored login we
        # are deliberately overriding).
        if self._ambient_token():
            return
        if not self.config.refresh_token:
            return
        if not self.config.access_token_expired(leeway_seconds=REFRESH_LEEWAY_SECONDS):
            return
        self._refresh()

    def _adopt_stored_login(self) -> bool:
        """Take the stored login if another magpie process rotated it since
        this one loaded the config. True when it did.

        Every process loads the config once, but they share one login on disk.
        Refreshing with a token another process already rotated would present
        a rotated-away token, which the server treats as a stolen copy: it
        signs out the whole login, every process included."""
        stored = load()
        if stored.server_url != self.config.server_url or not stored.refresh_token:
            return False
        if stored.refresh_token == self.config.refresh_token:
            return False
        self.config.access_token = stored.access_token
        self.config.refresh_token = stored.refresh_token
        self.config.token_expires_at = stored.token_expires_at
        self.config.user = stored.user
        return True

    def _adopted_a_fresh_login(self) -> bool:
        return self._adopt_stored_login() and not self.config.access_token_expired(
            leeway_seconds=REFRESH_LEEWAY_SECONDS
        )

    def _post_refresh(self) -> httpx.Response:
        assert self.config.refresh_token
        return self._client.post(
            routes.auth.tokens.refresh,
            json={"refresh_token": self.config.refresh_token},
        )

    def _refresh(self) -> None:
        """Internal: rotate tokens via /v1/auth/tokens/refresh. Lives here
        (not in api/auth.py) because it's transport-level. Public-API
        refreshes go through `api.auth` for consistency.

        Another process may share this login, so the stored one is checked
        first and whenever the server's answer suggests a race.

        Failure modes:
          - Transport error (httpx raises): propagates as-is. Credentials
            are NOT cleared, the network might be back next call.
          - 409: another process is rotating this same token. Wait for it
            to save, use its pair, else refresh once more from the store.
          - 401: the token is dead. Clear local creds + save before raising
            AuthError so the next command sees "not authenticated" instead
            of looping, unless another process has stored a newer login.
          - Any other non-2xx: surfaced, credentials kept.
        """
        if self._adopted_a_fresh_login():
            return
        resp = self._post_refresh()
        if resp.status_code == 409:
            time.sleep(REFRESH_RACE_SETTLE_SECONDS)
            if self._adopted_a_fresh_login():
                return
            resp = self._post_refresh()
        if resp.status_code == 401:
            # Only wipe the login this process presented: if another process
            # stored a different one meanwhile, it isn't ours to clear.
            if self._adopt_stored_login():
                return
            self.config.clear_credentials()
            save(self.config)
            raise AuthError(resp.status_code, _safe_json(resp))
        if resp.status_code != 200:
            # 4xx (other than 401/409), 5xx, or unfollowed 3xx: none of
            # these mean "your token is bad." Surface the failure but
            # leave local creds intact so the next attempt can succeed.
            raise ApiError(resp.status_code, _safe_json(resp))
        body = resp.json()
        user = UserInfo.model_validate(body["user"]) if body.get("user") else None
        self.config.apply_credentials(
            access_token=body["access_token"],
            refresh_token=body["refresh_token"],
            expires_in=int(body["expires_in"]),
            user=user,
        )
        save(self.config)

    def _build_headers(self, extra: dict[str, str] | None) -> dict[str, str]:
        h = self._auth_headers()
        if extra:
            h.update(extra)
        return h

    def get(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        with_auth: bool = True,
        headers: dict[str, str] | None = None,
    ) -> Any:
        if not with_auth:
            # Skip the stored bearer entirely. Used by the device-flow poll,
            # which is a (re-)login operation authenticated by X-Device-Secret,
            # not the bearer: attaching a stale/revoked credential here would
            # get the poll itself rejected with 401 before the device secret
            # is ever checked.
            merged = dict(headers) if headers else {}
            resp = self._client.get(path, headers=merged, params=params)
            return _handle(resp)
        return self._authed_request("GET", path, params=params, headers=headers)

    def post(
        self,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        with_auth: bool = True,
        headers: dict[str, str] | None = None,
    ) -> Any:
        body = json_body or {}
        if not with_auth:
            # No token to refresh = no retry. Used by /tokens/refresh
            # itself (would loop) and pre-login endpoints.
            merged = dict(headers) if headers else {}
            resp = self._client.post(path, headers=merged, json=body, params=params)
            return _handle(resp)
        return self._authed_request("POST", path, json_body=body, params=params, headers=headers)

    def put(
        self,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Any:
        return self._authed_request("PUT", path, json_body=json_body or {}, params=params, headers=headers)

    def patch(
        self,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Any:
        return self._authed_request("PATCH", path, json_body=json_body or {}, params=params, headers=headers)

    def delete(
        self,
        path: str,
        *,
        headers: dict[str, str] | None = None,
    ) -> Any:
        return self._authed_request("DELETE", path, headers=headers)

    def _authed_request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Any:
        """Authenticated request with one-shot refresh-on-401 retry.

        Two refresh triggers:
          - `_ensure_fresh_token` covers expected expiries (local clock).
          - The 401 branch catches server-side early revocation (admin
            force-logout, revoke-from-another-device, key rotation)
            while our clock still thinks the token is fresh.

        Single retry only. The absence of a third `issue()` is the
        guard: if the replayed request also returns 401, `_handle`
        raises AuthError for the command layer to surface.
        """

        def issue() -> httpx.Response:
            return self._client.request(
                method,
                path,
                headers=self._build_headers(headers),
                params=params,
                json=json_body,
            )

        self._ensure_fresh_token()
        resp = issue()
        # Don't refresh on behalf of an ambient MAGPIE_TOKEN: it has no
        # refresh token and we'd be rotating the stored login we're
        # overriding. A 401 on an ambient token just surfaces as AuthError.
        if resp.status_code == 401 and not self._ambient_token() and self.config.refresh_token:
            self._refresh()
            resp = issue()
        return _handle(resp)
