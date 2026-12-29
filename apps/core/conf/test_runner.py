"""Test runner that guarantees the suite never emits real telemetry.

Telemetry is opt-OUT, so a throwaway test DB's singleton is `current()`-created in
UNSET mode with a freshly minted instance_id and *emits*. Many tests (feeds /
watches / engine) create feeds / watches / matches that fire telemetry events and
do NOT mock the PostHog client, and the baked-in POSTHOG_API_KEY default means the
key is present in every environment. Without this guard, `manage.py test` (locally
and in CI) would ship anonymous events (with a new per-run instance_id) to the
shared production PostHog project.

Stubbing `posthog.Posthog` for the whole run means `get_client()` builds a harmless
mock instead of a real SDK client, so `capture()` reaches a no-op rather than the
network. Telemetry's own tests still `mock.patch` `get_client` / `posthog.Posthog`
locally to assert emit behavior; those local patches stack over this baseline.

It also clears the server's LLM settings (`ENGINE_*`), so no test's first
account is handed them as a connection (`LLMConnectionSeedOperation`) because the box
running the suite set them: a test that wants the hand-off sets them itself. It
empties LLM_LOCALHOST_ALIAS too (local.py defaults it), so an address on localhost
is called as typed however the suite is run: a test of the alias sets it.

And it takes every account to have an LLM connection when a filter or extract
step is saved (`ConnectionReads.has_llm`), as the steps most tests save
aren't about the LLM; a test of the refusal checks for real (`llm_checked`).
"""

import os
from unittest import mock

from django.test import override_settings
from django.test.runner import DiscoverRunner

# The real `has_llm`, kept while the run assumes one (`llm_checked`).
_real_has_llm = None


def llm_checked() -> mock._patch:
    """Within it, a step save checks the account really has an LLM connection."""
    from integrations.services._connection._reads import ConnectionReads

    return mock.patch.object(ConnectionReads, "has_llm", _real_has_llm or ConnectionReads.has_llm)


class NoTelemetryTestRunner(DiscoverRunner):
    def run_tests(self, *args, **kwargs):
        global _real_has_llm
        from integrations.services._connection._reads import ConnectionReads

        _real_has_llm = ConnectionReads.__dict__["has_llm"]
        # Neutralize all THREE ambient emit gates for the whole suite so (a) no real
        # client is ever built and (b) a dev/CI box that sets any of them doesn't flip
        # emission-asserting tests to "no" and fail spuriously:
        #   - posthog.Posthog stubbed -> get_client() returns a harmless mock,
        #   - DO_NOT_TRACK cleared (capture()/enabled() read the env var),
        #   - POSTHOG_API_KEY forced non-empty (frozen at settings import, so it needs
        #     override_settings, not an env patch).
        # Tests that need a gate ON (e.g. test_do_not_track_suppresses) set it locally,
        # stacking over this baseline.
        with (
            mock.patch("posthog.Posthog"),
            mock.patch.dict(os.environ, {"DO_NOT_TRACK": ""}),
            override_settings(POSTHOG_API_KEY="phc_test"),
            override_settings(ENGINE_BASE_URL="", ENGINE_API_KEY="", ENGINE_MODEL="", ENGINE_REASONING_EFFORT=""),
            override_settings(LLM_LOCALHOST_ALIAS=""),
            mock.patch.object(ConnectionReads, "has_llm", lambda _self: True),
        ):
            return super().run_tests(*args, **kwargs)
