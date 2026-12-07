"""HTTP entry point for /v1/source-kinds.

`SourceKindListView` lists every source kind this server can poll and whether
it's ready, so the app can say "needs setup" before anyone adds a source of a
kind whose token or sign-in cookies are missing (a feed write refuses it with
the same message, `feeds.policy.enforce_connector_settings`).

Auth-gated but not account-scoped: which connectors are installed and set up
is a property of the server, not a tenant. Only what's missing is named, never
a value.
"""

from __future__ import annotations

from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from openmagpie_schema.source_kinds import SourceKindListResponse, SourceKindStatus

from . import registry
from .required_settings import setup_problem


class SourceKindListView(APIView):
    """GET /v1/source-kinds: each registered kind, ready or what it needs."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        items = []
        for kind in registry.kinds():
            problem = setup_problem(kind, registry.get(kind))
            items.append(SourceKindStatus(kind=kind, ready=problem is None, setup=problem or ""))
        return Response(SourceKindListResponse(items=items).model_dump(mode="json"))
