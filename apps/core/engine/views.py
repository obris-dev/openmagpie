"""HTTP entry points for /v1/engines.

`EngineListView` reports the account's LLM connections' reachability as
last checked, so a client can pre-flight the LLM before creating a filter
step, and list the models a step can pick from, without waiting on any LLM.
The one call out: a default never checked, with no check running, is checked
once on its first read (`EngineListOperation.run`), unthrottled, since it's
once per connection; every later read is from what's kept.
Account-scoped: the connections are the account's own. Never returns secrets
(an address isn't one).
"""

from __future__ import annotations

from rest_framework.response import Response

from accounts.api import AccountScopedAPIView

from .operations.engine_list import EngineListOperation


class EngineListView(AccountScopedAPIView):
    """GET /v1/engines: each of the account's LLM connections, the default
    (the one a step runs on) first, with its reachability and models as
    last checked (`checked_at`; a check running now is `checking`); none
    when it has none. It calls no LLM but once for a default never checked
    (`EngineListOperation.run`), and always returns 200."""

    def get(self, request):
        return Response(EngineListOperation(account_id=request.account_id).run().model_dump(mode="json"))
