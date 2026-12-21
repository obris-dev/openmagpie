"""Watch-scope DRF mixins.

Mirrors `feeds.api`. For endpoints under `/v1/watches/<watch_id>/...`
ids land on the request (`request.account_id` from the parent mixin,
`request.watch_id` / `request.action_id` from the URL); the resolved
services + rows are cached_properties on the view so they're loaded once
per request, lazily.
"""

from __future__ import annotations

from collections.abc import Iterator
from functools import cached_property
from typing import Any

from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.response import Response

from accounts.api import AccountScopedAPIView, AccountScopedRequest
from openmagpie_schema.watch import StepInUseResponse, StepInUseStep, StepOutOfOrderResponse

from .models import Watch, WatchAction
from .policy import kind_change_refusal, outdated_client_refusal
from .registry import get_config_class, known_kinds
from .services import (
    WatchActionBackfillService,
    WatchActionDeliveryService,
    WatchActionRunService,
    WatchActionService,
    WatchService,
)
from .services.step_inputs import StepInputsService
from .services.watches._step_input_checks import StepInputError, StepInUseError, StepOrderError, step_label


class WatchScopedRequest(AccountScopedRequest):
    """Typing view of the request once `watch_id` is stashed by
    `WatchScopedAPIView.initial()`."""

    watch_id: str


class ActionScopedRequest(AccountScopedRequest):
    """Typing view once `action_id` is stashed by
    `ActionScopedAPIView.initial()`. Account-scoped, no watch in the URL:
    the action ULID is the leaf id (globally unique), so the action is
    addressed directly rather than nested under its watch."""

    action_id: str


class WatchNotFound(APIException):
    """404 for a watch absent from the caller's account. Same body whether
    it never existed or belongs to another account ; not distinguishing IS
    the account-scoping guarantee."""

    status_code = status.HTTP_404_NOT_FOUND
    default_code = "not_found"

    def __init__(self, watch_id: str) -> None:
        super().__init__(
            detail={"error": "not_found", "detail": f"no watch {watch_id}"},
            code=self.default_code,
        )


class WatchActionNotFound(APIException):
    """404 for an action absent from the (account, watch) it's scoped to."""

    status_code = status.HTTP_404_NOT_FOUND
    default_code = "not_found"

    def __init__(self, action_id: str) -> None:
        super().__init__(
            detail={"error": "not_found", "detail": f"no action {action_id}"},
            code=self.default_code,
        )


class WatchActionDeliveryNotFound(APIException):
    """404 for a delivery absent from the caller's account."""

    status_code = status.HTTP_404_NOT_FOUND
    default_code = "not_found"

    def __init__(self, delivery_id: str) -> None:
        super().__init__(
            detail={"error": "not_found", "detail": f"no delivery {delivery_id}"},
            code=self.default_code,
        )


class WatchActionRunNotFound(APIException):
    """404 for a run (activity entry) absent from the caller's account."""

    status_code = status.HTTP_404_NOT_FOUND
    default_code = "not_found"

    def __init__(self, run_id: str) -> None:
        super().__init__(
            detail={"error": "not_found", "detail": f"no activity {run_id}"},
            code=self.default_code,
        )


class WatchActionBackfillNotFound(APIException):
    """404 for a backfill job absent from the caller's account."""

    status_code = status.HTTP_404_NOT_FOUND
    default_code = "not_found"

    def __init__(self, backfill_id: str) -> None:
        super().__init__(
            detail={"error": "not_found", "detail": f"no backfill {backfill_id}"},
            code=self.default_code,
        )


class WatchSvcMixin:
    """Per-request `watch_svc` cached_property ; usable on any view that
    knows the account but doesn't have a watch-id in its URL."""

    request: AccountScopedRequest

    @cached_property
    def watch_svc(self) -> WatchService:
        return WatchService(account_id=self.request.account_id)

    @cached_property
    def action_svc(self) -> WatchActionService:
        return WatchActionService(account_id=self.request.account_id)

    @cached_property
    def run_svc(self) -> WatchActionRunService:
        return WatchActionRunService(account_id=self.request.account_id)

    @cached_property
    def delivery_svc(self) -> WatchActionDeliveryService:
        return WatchActionDeliveryService(account_id=self.request.account_id)

    @cached_property
    def backfill_svc(self) -> WatchActionBackfillService:
        return WatchActionBackfillService(account_id=self.request.account_id)

    @cached_property
    def step_inputs_svc(self) -> StepInputsService:
        return StepInputsService(account_id=self.request.account_id)


class WatchScopedAPIView(WatchSvcMixin, AccountScopedAPIView):
    """APIView for endpoints scoped to one watch within the caller's
    account. After `initial()`: `request.account_id` + `request.watch_id`.
    `self.watch` is the resolved row (raises WatchNotFound on first
    access if absent), cached so repeated access is one DB hit."""

    request: WatchScopedRequest

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        request.watch_id = kwargs["watch_id"]

    @cached_property
    def watch(self) -> Watch:
        try:
            return self.watch_svc.get(self.request.watch_id)
        except Watch.DoesNotExist as exc:
            raise WatchNotFound(self.request.watch_id) from exc


class ActionScopedAPIView(WatchSvcMixin, AccountScopedAPIView):
    """APIView for endpoints addressing one action by its globally-unique id:
    `/v1/actions/<action_id>[/...]`. The action ULID is the leaf, so no watch
    id in the route ; account scoping is the isolation guarantee (the action
    belongs to a path -> watch in the caller's account, and `action_svc.get`
    is account-bounded — another account's id 404s identically to a missing
    one). `self.action` is the resolved row, cached for one DB hit."""

    request: ActionScopedRequest

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        request.action_id = kwargs["action_id"]

    @cached_property
    def action(self) -> WatchAction:
        try:
            return self.action_svc.get(self.request.action_id)
        except WatchAction.DoesNotExist as exc:
            raise WatchActionNotFound(self.request.action_id) from exc


CHAIN_FULL = "chain_full"
STEP_NOT_TESTABLE = "step_not_testable"
STEP_SETTINGS_UNREADABLE = "step_settings_unreadable"


def chain_full(detail: str) -> Response:
    """The refusal of a step added to a full chain: 400 `chain_full`, so a
    client can tell it from a refused setting without reading the words."""
    return Response({"error": CHAIN_FULL, "detail": detail}, status=status.HTTP_400_BAD_REQUEST)


def step_out_of_order(exc: StepOrderError) -> Response:
    """The refusal of a move that would put a step above a step whose values
    it takes, or below one that takes its values: 400
    `StepOutOfOrderResponse`, naming the steps in the way (a move's body has
    no setting to put it under)."""
    steps = [StepInUseStep(id=str(step.id), rank=index, kind=step.kind) for index, step in exc.steps]
    refusal = StepOutOfOrderResponse(detail=str(exc), steps=steps)
    return Response(refusal.model_dump(mode="json"), status=status.HTTP_400_BAD_REQUEST)


def step_not_testable(detail: str) -> Response:
    """The refusal of a test from a step that doesn't send anywhere (a
    filter, an extract, a log): 400 `step_not_testable`."""
    return Response({"error": STEP_NOT_TESTABLE, "detail": detail}, status=status.HTTP_400_BAD_REQUEST)


# What a test from a saved step whose settings don't read is told.
_UNREADABLE_FOR_A_TEST = (
    "This step's saved settings don't pass this server's checks, so it can't send a test. Save the step again."
)


def step_settings_unreadable(detail: str = _UNREADABLE_FOR_A_TEST) -> Response:
    """The refusal of a saved step whose settings this server can't read
    (a test from it, or pointing it at a signal): 400
    `step_settings_unreadable`, saying what to do."""
    return Response({"error": STEP_SETTINGS_UNREADABLE, "detail": detail}, status=status.HTTP_400_BAD_REQUEST)


def kind_immutable(detail: str) -> Response:
    """The refusal of an edit that changes an action's kind: 409
    `kind_immutable`, the shape a feed's kind change gets."""
    return Response({"error": "kind_immutable", "detail": detail}, status=status.HTTP_409_CONFLICT)


CLIENT_OUTDATED = "client_outdated"


def client_outdated(detail: str) -> Response:
    """The refusal of a save that leaves out a step's saved input map or
    auth (`outdated_client_refusal`): 400 `client_outdated`, so it's refused
    rather than dropped."""
    return Response({"error": CLIENT_OUTDATED, "detail": detail}, status=status.HTTP_400_BAD_REQUEST)


def _submitted_saved(actions: list[WatchAction], body: object) -> Iterator[tuple[int, dict[str, Any], WatchAction]]:
    """Each action a watch edit sends with the id of a saved one: its place in
    the edit, the entry and the saved row. Entries too malformed to pair are
    left to the serializer."""
    raw: Any = body
    submitted: Any = raw.get("actions") if isinstance(raw, dict) else None
    if not isinstance(submitted, list):
        return
    saved = {str(action.id): action for action in actions}
    for index, raw_entry in enumerate(submitted):
        if not isinstance(raw_entry, dict):
            continue
        entry: dict[str, Any] = {str(key): value for key, value in raw_entry.items()}
        if (action := saved.get(str(entry.get("id") or "").strip())) is not None:
            yield index, entry, action


def refuse_dropped_setting(label: str, action: WatchAction, sent: dict[str, Any]) -> Response | None:
    """A save of saved step `action` (named `label`) as `sent`, refused with a
    400 `client_outdated` when it leaves out a setting the step has saved
    that an older client can't see (`outdated_client_refusal`)."""
    kind = str(action.kind)
    config_cls = get_config_class(kind) if kind in known_kinds() else None
    refusal = outdated_client_refusal(label, config_cls, action.config or {}, sent)
    return client_outdated(refusal) if refusal is not None else None


def refuse_outdated_client(actions: list[WatchAction], body: object) -> Response | None:
    """A watch edit's `actions` checked against the chain's saved ones before
    anything is validated or written: an existing step sent without a saved
    setting an older client can't see (`refuse_dropped_setting`)."""
    for index, entry, action in _submitted_saved(actions, body):
        config = entry.get("config")
        if isinstance(config, dict) and (
            refused := refuse_dropped_setting(step_label(index, str(action.kind)), action, config)
        ):
            return refused
    return None


def step_input_refused(exc: StepInputError) -> Response:
    """One step's save refused for an input no step gives: 400 under the
    input's own key (`config.fields.company`), where its config errors go."""
    return Response({"config": exc.errors()}, status=status.HTTP_400_BAD_REQUEST)


def chain_step_input_refused(exc: StepInputError) -> Response:
    """A whole-watch save refused for one step's input: 400 under the step's
    place in `actions` and the input's key (`actions.2.config.fields.company`)."""
    return Response({"actions": {str(exc.index): {"config": exc.errors()}}}, status=status.HTTP_400_BAD_REQUEST)


def step_in_use(exc: StepInUseError) -> Response:
    """The refusal of removing a step others take outputs from: 409
    `step_in_use`, naming them, so a client can tell it from the retryable 409
    of a concurrent chain change (the shape a feed in use gets)."""
    steps = [StepInUseStep(id=str(step.id), rank=index, kind=step.kind) for index, step in exc.takers]
    refusal = StepInUseResponse(detail=str(exc), steps=steps)
    return Response(refusal.model_dump(mode="json"), status=status.HTTP_409_CONFLICT)


def refuse_kind_change(actions: list[WatchAction], body: object) -> Response | None:
    """A watch edit's `actions` checked against the chain's current ones,
    before anything is validated or written (so a refused edit saves nothing,
    and its dry run refuses too): an action sent with an existing id must keep
    its kind. Entries too malformed to compare are left to the serializer."""
    for _, entry, action in _submitted_saved(actions, body):
        if not isinstance(entry.get("kind"), str):
            continue
        refusal = kind_change_refusal(str(action.id), str(action.kind), entry["kind"])
        if refusal is not None:
            return kind_immutable(refusal)
    return None
