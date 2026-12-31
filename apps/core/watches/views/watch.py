"""HTTP entry points for /v1/watches.

`WatchListCreateView`: POST (create) + GET (list). `WatchDetailView`: GET /
PUT / PATCH / DELETE on `/v1/watches/<id>`. One step's routes (add, edit,
remove) are in `views/actions.py`; the read-only run views and the watch
summary are in `views/audit.py` and `views/summary.py`.
`WatchScopedAPIView` (in `api.py`) gives `self.watch`, a missing one a 404.
"""

from __future__ import annotations

import logging
from typing import Any

from pydantic import ValidationError as PydanticValidationError
from rest_framework import status
from rest_framework.response import Response

from accounts.api import AccountScopedAPIView
from common.api_params import NO_DRY_RUN, asks_for_dry_run, parse_after, parse_limit, wants_dry_run
from common.pydantic_errors import pydantic_errors_to_drf
from openmagpie_schema.watch import (
    WatchActionInput,
    WatchChangeInput,
    WatchMutationResponse,
    WatchView,
)
from telemetry import events as telemetry_events
from telemetry.constants import Surface

from ..api import (
    WatchScopedAPIView,
    WatchSvcMixin,
    chain_step_input_refused,
    refuse_kind_change,
    refuse_outdated_client,
)
from ..models import Watch
from ..operations.change import WatchAlreadyRunningError, WatchChangeOperation, WatchHasNoStepsError
from ..policy import PolicyError
from ..serializers.steps import preview_actions
from ..serializers.watch import (
    WatchCreateSerializer,
    validate_feed_ids,
    watch_change,
    watch_list_page,
    watch_mutation,
    watch_view,
)
from ..services import WatchService
from ..services.watches._actions import ConcurrentChainError
from ..services.watches._service import FeedsGoneError
from ..services.watches._step_input_checks import StepInputError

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
            try:
                actions = self.watch_svc.action_svc.preview_chain(None, actions)
            except StepInputError as exc:
                return chain_step_input_refused(exc)
            preview = self.watch_svc.build(name=d["name"], is_active=d["is_active"])
            body = watch_mutation(
                preview,
                feed_ids=d["feed_ids"],
                actions=[],
                feeds=self.watch_svc.feeds_with_source_counts(d["feed_ids"]),
                dry_run=True,
            ).model_dump(mode="json")
            # Preview the chain from the validated inputs (no rows persisted).
            body["actions"] = preview_actions(actions, account_id=request.account_id)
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
        except StepInputError as exc:
            return chain_step_input_refused(exc)
        except PolicyError as exc:
            return Response({"actions": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        except ConcurrentChainError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        # Anonymous telemetry (no-op only when opted out). Emitted from this API seam,
        # not the service, so the quickstart seed isn't counted (quickstart_completed
        # and install_completed cover the install). No enabled() pre-gate like feed_created: the props are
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
        after = parse_after(request)
        page = watch_list_page(
            self.watch_svc.list(after=after, limit=limit + 1),
            limit=limit,
            feed_ids_by_watch=self.watch_svc.feed_ids_by_watch,
        )
        return Response(page.model_dump(mode="json"))


class WatchDetailView(WatchScopedAPIView):
    """GET / PUT / PATCH / DELETE /v1/watches/<id>, account-scoped."""

    def _view_parts(self) -> dict[str, Any]:
        """What the detail view is built from: the watch's feed ids, chain and
        the feeds it reads."""
        feed_ids = self.watch_svc.feed_ids(self.watch)
        return {
            "feed_ids": feed_ids,
            "actions": self.watch_svc.initial_actions(self.watch),
            "feeds": self.watch_svc.feeds_with_source_counts(feed_ids),
        }

    def _view(self) -> WatchView:
        """The detail view of this watch: its chain and the feeds it reads."""
        return watch_view(self.watch, **self._view_parts())

    def get(self, request, watch_id: str):
        return Response(
            self._view().model_dump(mode="json"),
            status=status.HTTP_200_OK,
        )

    def put(self, request, watch_id: str):
        saved_actions = self.watch_svc.initial_actions(self.watch)
        if (refused := refuse_kind_change(saved_actions, request.data)) is not None:
            return refused
        if (refused := refuse_outdated_client(saved_actions, request.data)) is not None:
            return refused
        serializer = WatchCreateSerializer(data=request.data, context={"account_id": request.account_id})
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        actions = d["actions"]
        edit = {"name": d["name"], "is_active": d["is_active"], "feed_ids": d["feed_ids"], "actions": actions}
        try:
            if wants_dry_run(request):
                actions = self.watch_svc.action_svc.preview_chain(self.watch.initial_path_id, actions)
                body = watch_mutation(
                    self.watch,
                    feed_ids=d["feed_ids"],
                    actions=[],
                    feeds=self.watch_svc.feeds_with_source_counts(d["feed_ids"]),
                    dry_run=True,
                ).model_dump(mode="json")
                body["actions"] = preview_actions(actions, account_id=request.account_id)
                return Response(body, status=status.HTTP_200_OK)
            updated = self.watch_svc.update(self.watch, **edit)
            return Response(
                _saved(self.watch_svc, updated).model_dump(mode="json"),
                status=status.HTTP_200_OK,
            )
        except FeedsGoneError as exc:
            return Response({"feed_ids": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        except StepInputError as exc:
            return chain_step_input_refused(exc)
        except PolicyError as exc:
            return Response({"actions": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        except ConcurrentChainError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)

    def patch(self, request, watch_id: str):
        """Change any of the watch's on/off, name and feed set (the CLI's pause
        and start send `is_active`, a start `occurred_since` too), and with a start, its feeds' items from
        `occurred_since` ago (`WatchChangeOperation`). Distinct from PUT, which
        replaces the chain too. Returns `WatchChangeResponse` (the detail view
        and the queued backfill's id), NOT the *_mutation envelope POST/PUT use:
        there is no dry-run here, so one asked for is a 400 at `detail` rather
        than a real write. A start with earlier posts on a running watch is a
        409 at `detail`; on a watch with no steps a 400 at `detail`."""
        if asks_for_dry_run(request):
            return Response({"detail": NO_DRY_RUN}, status=status.HTTP_400_BAD_REQUEST)
        # The body's one definition is the shared contract (the CLI and the web
        # build theirs from it); feed ownership is checked against this account.
        try:
            asked = WatchChangeInput.model_validate(request.data)
        except PydanticValidationError as exc:
            return Response(pydantic_errors_to_drf(exc), status=status.HTTP_400_BAD_REQUEST)
        if asked.feed_ids is not None:
            validate_feed_ids(asked.feed_ids, account_id=request.account_id)
        try:
            result = WatchChangeOperation(self.watch, asked).run()
        except WatchAlreadyRunningError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        except WatchHasNoStepsError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except FeedsGoneError as exc:
            return Response({"feed_ids": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        backfill_id = None if result.backfill is None else str(result.backfill.id)
        answer = watch_change(self.watch, **self._view_parts(), backfill_id=backfill_id)
        return Response(answer.model_dump(mode="json"), status=status.HTTP_200_OK)

    def delete(self, request, watch_id: str):
        self.watch_svc.delete(self.watch)
        return Response(status=status.HTTP_204_NO_CONTENT)
