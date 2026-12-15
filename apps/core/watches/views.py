"""HTTP entry points for /v1/watches.

`WatchListCreateView`: POST (create) + GET (list). `WatchDetailView`: GET /
PUT / PATCH / DELETE on `/v1/watches/<id>`. One step's routes (add, edit,
remove) are in `views_actions.py`; the read-only run views and the watch
summary are in `views_audit.py` and `views_summary.py`.
`WatchScopedAPIView` (in `api.py`) gives `self.watch`, a missing one a 404.
"""

from __future__ import annotations

import logging

from pydantic import ValidationError as PydanticValidationError
from rest_framework import status
from rest_framework.response import Response

from accounts.api import AccountScopedAPIView
from common.api_params import parse_limit, wants_dry_run
from common.pydantic_errors import pydantic_errors_to_drf
from openmagpie_schema.watch import (
    WatchActionInput,
    WatchChangeInput,
    WatchMutationResponse,
    WatchView,
)
from telemetry import events as telemetry_events
from telemetry.constants import Surface

from .api import (
    WatchScopedAPIView,
    WatchSvcMixin,
    refuse_kind_change,
)
from .models import Watch
from .policy import PolicyError
from .registry import known_kinds
from .serializers import (
    WatchCreateSerializer,
    validate_feed_ids,
    watch_action_input_wire,
    watch_list_page,
    watch_mutation,
    watch_view,
)
from .services import WatchService
from .services.delivery_values import StepValueError
from .services.watches._actions import ConcurrentChainError
from .services.watches._service import FeedsGoneError

logger = logging.getLogger("watches")


def _saved(watch_svc: WatchService, watch: Watch) -> WatchMutationResponse:
    """A created or edited watch as its answer carries it: the chain as saved
    and the feeds it reads (the same detail as the read view)."""
    feed_ids = watch_svc.feed_ids(watch)
    return watch_mutation(
        watch,
        feed_ids=feed_ids,
        actions=watch_svc.initial_actions(watch),
        feeds=watch_svc.feeds_with_source_counts(feed_ids),
        dry_run=False,
    )


class WatchListCreateView(WatchSvcMixin, AccountScopedAPIView):
    """POST /v1/watches (create), GET /v1/watches (list)."""

    def post(self, request):
        serializer = WatchCreateSerializer(data=request.data, context={"account_id": request.account_id})
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        actions: list[WatchActionInput] = d["actions"]

        if wants_dry_run(request):
            preview = self.watch_svc.build(name=d["name"], is_active=d["is_active"])
            body = watch_mutation(
                preview,
                feed_ids=d["feed_ids"],
                actions=[],
                feeds=self.watch_svc.feeds_with_source_counts(d["feed_ids"]),
                dry_run=True,
            ).model_dump(mode="json")
            # Preview the chain from the validated inputs (no rows persisted).
            known = known_kinds()  # read once for the whole chain
            body["actions"] = [
                watch_action_input_wire(a, rank, known=known).model_dump(mode="json") for rank, a in enumerate(actions)
            ]
            body.pop("id", None)
            return Response(body, status=status.HTTP_200_OK)

        try:
            watch = self.watch_svc.create(
                user_id=str(request.user.id),
                name=d["name"],
                is_active=d["is_active"],
                feed_ids=d["feed_ids"],
                actions=actions,
            )
        except FeedsGoneError as exc:
            return Response({"feed_ids": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        except StepValueError as exc:
            # Under the step and the value's own key, as a step's config errors are.
            body = {"actions": {str(exc.index): {"config": {exc.path: [str(exc)]}}}}
            return Response(body, status=status.HTTP_400_BAD_REQUEST)
        except PolicyError as exc:
            return Response({"actions": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        except ConcurrentChainError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        # Anonymous telemetry (no-op only when opted out). Emitted from this API seam,
        # not the service, so the quickstart seed isn't counted (quickstart_completed
        # covers the install). No enabled() pre-gate like feed_created: the props are
        # already in memory (no query to skip) and capture() self-gates. Guarded so a
        # hiccup never fails the create.
        with telemetry_events.guard():
            telemetry_events.watch_created(
                action_kinds=[a.kind for a in actions],
                feed_count=len(d["feed_ids"]),
                surface=getattr(request, "surface", Surface.API.value),
            )
        return Response(
            _saved(self.watch_svc, watch).model_dump(mode="json"),
            status=status.HTTP_201_CREATED,
        )

    def get(self, request):
        limit = parse_limit(request)
        after = request.query_params.get("after") or None
        page = watch_list_page(
            self.watch_svc.list(after=after, limit=limit + 1),
            limit=limit,
            feed_ids_by_watch=self.watch_svc.feed_ids_by_watch,
        )
        return Response(page.model_dump(mode="json"))


class WatchDetailView(WatchScopedAPIView):
    """GET / PUT / PATCH / DELETE /v1/watches/<id>, account-scoped."""

    def _view(self) -> WatchView:
        """The detail view of this watch: its chain and the feeds it reads."""
        feed_ids = self.watch_svc.feed_ids(self.watch)
        return watch_view(
            self.watch,
            feed_ids=feed_ids,
            actions=self.watch_svc.initial_actions(self.watch),
            feeds=self.watch_svc.feeds_with_source_counts(feed_ids),
        )

    def get(self, request, watch_id: str):
        return Response(
            self._view().model_dump(mode="json"),
            status=status.HTTP_200_OK,
        )

    def put(self, request, watch_id: str):
        if (refused := refuse_kind_change(self.watch_svc.initial_actions(self.watch), request.data)) is not None:
            return refused
        serializer = WatchCreateSerializer(data=request.data, context={"account_id": request.account_id})
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        edit = {"name": d["name"], "is_active": d["is_active"], "feed_ids": d["feed_ids"], "actions": d["actions"]}
        try:
            if wants_dry_run(request):
                body = watch_mutation(
                    self.watch,
                    feed_ids=d["feed_ids"],
                    actions=[],
                    feeds=self.watch_svc.feeds_with_source_counts(d["feed_ids"]),
                    dry_run=True,
                ).model_dump(mode="json")
                known = known_kinds()  # read once for the whole chain
                body["actions"] = [
                    watch_action_input_wire(a, rank, known=known).model_dump(mode="json")
                    for rank, a in enumerate(d["actions"])
                ]
                return Response(body, status=status.HTTP_200_OK)
            updated = self.watch_svc.update(self.watch, **edit)
            return Response(
                _saved(self.watch_svc, updated).model_dump(mode="json"),
                status=status.HTTP_200_OK,
            )
        except FeedsGoneError as exc:
            return Response({"feed_ids": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        except StepValueError as exc:
            # Under the step and the value's own key, as a step's config errors are.
            body = {"actions": {str(exc.index): {"config": {exc.path: [str(exc)]}}}}
            return Response(body, status=status.HTTP_400_BAD_REQUEST)
        except PolicyError as exc:
            return Response({"actions": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        except ConcurrentChainError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)

    def patch(self, request, watch_id: str):
        """Change any of the watch's on/off, name and feed set (the CLI's pause /
        resume sends `is_active` alone). Distinct from PUT, which replaces the
        chain too. Returns the detail view (watch_view), NOT the *_mutation
        envelope POST/PUT use: there is no dry-run here."""
        # The body's one definition is the shared contract (the CLI and the web
        # build theirs from it); feed ownership is checked against this account.
        try:
            asked = WatchChangeInput.model_validate(request.data)
        except PydanticValidationError as exc:
            return Response(pydantic_errors_to_drf(exc), status=status.HTTP_400_BAD_REQUEST)
        if asked.feed_ids is not None:
            validate_feed_ids(asked.feed_ids, account_id=request.account_id)
        try:
            self.watch_svc.patch(self.watch, is_active=asked.is_active, name=asked.name, feed_ids=asked.feed_ids)
        except FeedsGoneError as exc:
            return Response({"feed_ids": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        return Response(self._view().model_dump(mode="json"), status=status.HTTP_200_OK)

    def delete(self, request, watch_id: str):
        self.watch_svc.delete(self.watch)
        return Response(status=status.HTTP_204_NO_CONTENT)
