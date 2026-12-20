"""`/v1/webhooks`: an account's saved webhooks (list, create, read, edit,
delete) and a test send. A body is checked as the shared models say
(`WebhookInput`, `WebhookTestInput`); a refusal names its field."""

from __future__ import annotations

from pydantic import ValidationError as PydanticValidationError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from accounts.api import AccountScopedAPIView
from common.api_params import parse_after, parse_limit, wants_dry_run
from common.pydantic_errors import pydantic_errors_to_drf
from openmagpie_schema.watch_actions import ActionResource
from openmagpie_schema.watch_enums import ActionResourceKind
from openmagpie_schema.webhooks import (
    WebhookInput,
    WebhookInUseResponse,
    WebhookListResponse,
    WebhookTestInput,
)
from watches.operations.resource_steps import (
    MAX_WATCHES_PAGE,
    NAMED_WATCHES,
    ResourceDeleteOperation,
    ResourceInUseError,
    ResourceUsedBy,
)
from watches.operations.send_test import TEST_THROTTLE_SCOPE
from watches.operations.webhook_test import WebhookTestOperation

from .api import WebhookNotFound, WebhookScopedAPIView, WebhookSvcMixin
from .serializers import webhook_mutation, webhook_wire
from .services import WebhookChanged, WebhookGone, WebhookRefused


def _refused(exc: WebhookRefused) -> Response:
    return Response({exc.field: [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)


def _invalid(exc: PydanticValidationError) -> Response:
    return Response(pydantic_errors_to_drf(exc), status=status.HTTP_400_BAD_REQUEST)


class WebhookListCreateView(WebhookSvcMixin, AccountScopedAPIView):
    """GET /v1/webhooks (list, newest first), POST /v1/webhooks (create)."""

    def get(self, request):
        limit = parse_limit(request)
        after = parse_after(request)
        # One row past the page proves there is a next one.
        rows = self.webhook_svc.list(after=after, limit=limit + 1)
        page = rows[:limit]
        next_cursor = str(page[-1].id) if len(rows) > limit and page else None
        body = WebhookListResponse(items=[webhook_wire(row) for row in page], next_cursor=next_cursor)
        return Response(body.model_dump(mode="json"))

    def post(self, request):
        try:
            data = WebhookInput.model_validate(request.data)
        except PydanticValidationError as exc:
            return _invalid(exc)
        dry_run = wants_dry_run(request)
        try:
            if dry_run:
                webhook = self.webhook_svc.build(user_id=str(request.user.id), data=data)
            else:
                webhook = self.webhook_svc.create(user_id=str(request.user.id), data=data)
        except WebhookRefused as exc:
            return _refused(exc)
        body = webhook_mutation(webhook, dry_run=dry_run).model_dump(mode="json")
        return Response(body, status=status.HTTP_200_OK if dry_run else status.HTTP_201_CREATED)


class WebhookDetailView(WebhookScopedAPIView):
    """GET / PUT / DELETE /v1/webhooks/<id>; a delete is refused (409) while
    steps send to it."""

    def get(self, request, webhook_id: str):
        return Response(webhook_wire(self.webhook).model_dump(mode="json"))

    def put(self, request, webhook_id: str):
        try:
            data = WebhookInput.model_validate(request.data)
        except PydanticValidationError as exc:
            return _invalid(exc)
        dry_run = wants_dry_run(request)
        try:
            webhook = self.webhook_svc.update(self.webhook, data, dry_run=dry_run)
        except WebhookGone:
            raise WebhookNotFound(webhook_id) from None
        except WebhookChanged as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        except WebhookRefused as exc:
            return _refused(exc)
        except PydanticValidationError as exc:
            return _invalid(exc)
        return Response(webhook_mutation(webhook, dry_run=dry_run).model_dump(mode="json"))

    def delete(self, request, webhook_id: str):
        try:
            ResourceDeleteOperation(request.account_id, _webhook_resource(self.webhook.id)).run()
        except ResourceInUseError as exc:
            refusal = WebhookInUseResponse(detail=str(exc), **exc.used.model_dump())
            return Response(refusal.model_dump(mode="json"), status=status.HTTP_409_CONFLICT)
        return Response(status=status.HTTP_204_NO_CONTENT)


class WebhookUsedByView(WebhookScopedAPIView):
    """GET /v1/webhooks/<id>/used-by: the watches with a step that sends to
    it, newest first, each with how many of its steps do, a page at a time
    (`?after=<next_cursor>`, `?limit=`, at most `MAX_WATCHES_PAGE`): the Edit
    drawer's Used by and the in-use delete."""

    def get(self, request, webhook_id: str):
        limit = parse_limit(request, default=NAMED_WATCHES, maximum=MAX_WATCHES_PAGE)
        used = ResourceUsedBy(request.account_id, _webhook_resource(self.webhook.id)).page(
            limit, after=parse_after(request)
        )
        return Response(used.model_dump(mode="json"))


class WebhookTestView(WebhookSvcMixin, AccountScopedAPIView):
    """POST /v1/webhooks/test: send a sample to a target. With `webhook_id`,
    a secret sent back masked is that saved webhook's (an edit drawer testing
    before it saves). 200 with what came back, whether it worked or not.
    Throttled per user with every other test (`TEST_THROTTLE_SCOPE`): each is
    a request out from the server."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = TEST_THROTTLE_SCOPE

    def post(self, request):
        try:
            data = WebhookTestInput.model_validate(request.data)
        except PydanticValidationError as exc:
            return _invalid(exc)
        prior = self.webhook_svc.target_of(self.webhook_or_404(data.webhook_id)) if data.webhook_id else None
        try:
            target = self.webhook_svc.resolve_target(data, prior)
        except WebhookRefused as exc:
            return _refused(exc)
        except PydanticValidationError as exc:
            return _invalid(exc)
        return Response(WebhookTestOperation(target).run().model_dump(mode="json"))


class WebhookWatchesView(WebhookScopedAPIView):
    """GET /v1/webhooks/<id>/watches: the watches with a step that sends to
    it, newest first, a page at a time (`?after=<next_cursor>`, `?limit=`);
    the same `WatchListResponse` the watch list answers (as a feed's
    watches), for `magpie watch list --webhook`. Used by reads the same
    watches with their step counts (`/used-by`)."""

    def get(self, request, webhook_id: str):
        after = parse_after(request)
        page = ResourceUsedBy(request.account_id, _webhook_resource(self.webhook.id)).watches(
            after=after, limit=parse_limit(request)
        )
        return Response(page.model_dump(mode="json"))


def _webhook_resource(webhook_id: object) -> ActionResource:
    """The saved webhook as a step points at it, for what uses it."""
    return ActionResource(ActionResourceKind.WEBHOOK, str(webhook_id))
