"""One step's routes: `WatchActionsView`, the chain-level
`/v1/watches/<id>/actions` (list + add at a rank), and `ActionDetailView`
(read / edit / remove) at `/v1/actions/<action_id>`, addressed by the step's
own id, `ActionMoveView` (`/v1/actions/<action_id>/move`, to another place in
its chain), and what a step's input map can name: `ActionInputsView` at
`/v1/actions/<action_id>/fields` for a saved step, `WatchInputsView` at
`/v1/watches/<id>/fields?kind=` for one not added yet. Split from `views/watch.py` (the watch's own routes) to keep each under the
length cap."""

from __future__ import annotations

from pydantic import ValidationError as PydanticValidationError
from rest_framework import status
from rest_framework.response import Response

from common.api_params import parse_rank, wants_dry_run
from common.pydantic_errors import pydantic_errors_to_drf
from openmagpie_schema.watch import StepMoveInput, build_watch_action_input

from ..api import (
    ActionScopedAPIView,
    WatchActionNotFound,
    WatchScopedAPIView,
    chain_full,
    kind_immutable,
    refuse_dropped_setting,
    step_in_use,
    step_input_refused,
    step_out_of_order,
)
from ..models import WatchAction
from ..policy import PolicyError, kind_change_refusal, policy_error_body
from ..registry import known_kinds, parse_config
from ..serializers.steps import resource_names_of, watch_action_mutation, watch_action_wire
from ..services.watches._actions import ChainFullError, ConcurrentChainError
from ..services.watches._chain_errors import MoveRankError, StepMovedError
from ..services.watches._step_input_checks import StepInputError, StepInUseError, StepOrderError


def _validate_kind(kind: object) -> Response | None:
    """400 Response if `kind` (the action's top-level discriminator on the
    sub-router request) isn't a known action kind ; None if it's valid.
    The chain-write serializer does the equivalent check per action."""
    kinds = known_kinds()
    if kind not in kinds:
        return Response(
            {"kind": [f"unknown action kind {kind!r}; known: {sorted(kinds)}"]},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return None


class WatchActionsView(WatchScopedAPIView):
    """Action chain sub-router on `/v1/watches/<id>/actions`.

    GET  list the watch's initial-path actions (the chain), rank order
    POST add one action (body = {config, rank?}); appends when rank omitted
    """

    def get(self, request, watch_id: str):
        known = known_kinds()  # read once for the whole chain
        chain = self.watch_svc.initial_actions(self.watch)
        names = resource_names_of(chain)
        return Response(
            {
                "items": [
                    w.model_dump(mode="json")
                    for a in chain
                    if (w := watch_action_wire(a, known=known, names=names)) is not None
                ]
            },
            status=status.HTTP_200_OK,
        )

    def post(self, request, watch_id: str):
        body = request.data
        if not isinstance(body, dict):
            return Response(
                {"detail": "request body must be a JSON object with a `config`"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        config = body.get("config")
        if not isinstance(config, dict):
            return Response(
                {"config": ["this field is required and must be an object"]}, status=status.HTTP_400_BAD_REQUEST
            )
        rank = body.get("rank")
        if rank is not None and not isinstance(rank, int):
            return Response({"rank": ["must be an integer or omitted"]}, status=status.HTTP_400_BAD_REQUEST)
        kind_err = _validate_kind(body.get("kind"))
        if kind_err is not None:
            return kind_err
        # A committed watch always has an initial path (set at create), so
        # this is the chain's path id directly ; no lazy-create.
        dry_run = wants_dry_run(request)
        try:
            # Surface clean per-kind config errors (e.g. `config.instructions`) via the
            # registry BEFORE build_watch_action_input, whose extensible-union validation
            # would otherwise leak `tagged-union[...]` prefixes and a plugin-branch error
            # into the 400 body. Same shape validation, so if this passes the build below
            # can't fail on config; policy/merge stay the service's job (clean errors too).
            parse_config(str(body["kind"]), config)
            action = build_watch_action_input(kind=str(body["kind"]), config=config)
            created = self.action_svc.add(
                path_id=self.watch.initial_path_id,
                action=action,
                rank=rank,
                dry_run=dry_run,
            )
        except PydanticValidationError as exc:
            return Response({"config": pydantic_errors_to_drf(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except ChainFullError as exc:
            return chain_full(str(exc))
        except StepInputError as exc:
            return step_input_refused(exc)
        except PolicyError as exc:
            return Response(policy_error_body(exc), status=status.HTTP_400_BAD_REQUEST)
        except ConcurrentChainError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        code = status.HTTP_200_OK if dry_run else status.HTTP_201_CREATED
        return Response(watch_action_mutation(created, dry_run=dry_run).model_dump(mode="json"), status=code)


class ActionDetailView(ActionScopedAPIView):
    """Per-action ops on `/v1/actions/<action_id>`, addressed by the action's
    own (globally unique) id — account-scoped, the watch/chain derived from
    the action rather than passed in the URL.

    GET    read this action's definition (kind + redacted config + summary)
    PUT    replace this action's config in place (same rank)
    DELETE remove the action and close the rank gap
    """

    def get(self, request, action_id: str):
        # `self.action` is the account-scoped row (404 via WatchActionNotFound).
        # Review path for `magpie watch action get`: the definition only, not
        # its runs/deliveries (those are the audit routes that hang off it).
        # A persisted action CAN carry an unrenderable kind (a removed kind / manual
        # corruption), the case watch_view's list guard skips. 404 like the sibling
        # run-detail view (WatchActionRunNotFound) rather than 500 on the None.
        wire = watch_action_wire(self.action)
        if wire is None:
            raise WatchActionNotFound(action_id)
        return Response(wire.model_dump(mode="json"))

    def put(self, request, action_id: str):
        body = request.data
        if not isinstance(body, dict):
            return Response(
                {"detail": "request body must be a JSON object with a `config`"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        config = body.get("config")
        if not isinstance(config, dict):
            return Response(
                {"config": ["this field is required and must be an object"]}, status=status.HTTP_400_BAD_REQUEST
            )
        kind_err = _validate_kind(body.get("kind"))
        if kind_err is not None:
            return kind_err
        if (refusal := kind_change_refusal(str(self.action.id), str(self.action.kind), body["kind"])) is not None:
            return kind_immutable(refusal)
        if (refused := refuse_dropped_setting("This step", self.action, config)) is not None:
            return refused
        dry_run = wants_dry_run(request)
        try:
            # See WatchActionsView.post: parse first for clean per-kind config errors, so
            # build_watch_action_input's union machinery can't leak into the 400 body.
            # Shape-only (accepts a masked secret); set_config's merge_config restores it.
            parse_config(str(body["kind"]), config)
            spec = build_watch_action_input(kind=str(body["kind"]), config=config)
            updated = self.action_svc.set_config(self.action, spec=spec, dry_run=dry_run)
        except PydanticValidationError as exc:
            return Response({"config": pydantic_errors_to_drf(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except StepInputError as exc:
            return step_input_refused(exc)
        except PolicyError as exc:
            return Response(policy_error_body(exc), status=status.HTTP_400_BAD_REQUEST)
        except ConcurrentChainError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return Response(
            watch_action_mutation(updated, dry_run=dry_run).model_dump(mode="json"), status=status.HTTP_200_OK
        )

    def delete(self, request, action_id: str):
        try:
            self.action_svc.remove(self.action)
        except StepInUseError as exc:
            return step_in_use(exc)
        except ConcurrentChainError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ActionMoveView(ActionScopedAPIView):
    """`POST /v1/actions/<id>/move` (`StepMoveInput`): the step to another
    place in its chain, `?dry_run=true` checking it without saving. Answers
    the step at its new rank (`WatchActionMutationResponse`)."""

    def post(self, request, action_id: str):
        # A step whose kind this server doesn't know can't be shown, so it isn't
        # moved either: 404, as reading it is (`ActionDetailView.get`).
        if watch_action_wire(self.action) is None:
            raise WatchActionNotFound(action_id)
        try:
            body = StepMoveInput.model_validate(request.data)
        except PydanticValidationError as exc:
            return Response(pydantic_errors_to_drf(exc), status=status.HTTP_400_BAD_REQUEST)
        dry_run = wants_dry_run(request)
        try:
            moved = self.action_svc.move(self.action, rank=body.rank, from_rank=body.from_rank, dry_run=dry_run)
        except MoveRankError as exc:
            return Response({"rank": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        except StepOrderError as exc:
            return step_out_of_order(exc)
        except (ConcurrentChainError, StepMovedError) as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        except WatchAction.DoesNotExist as exc:  # removed between its read and the lock
            raise WatchActionNotFound(action_id) from exc
        return Response(watch_action_mutation(moved, dry_run=dry_run).model_dump(mode="json"))


class ActionInputsView(ActionScopedAPIView):
    """`GET /v1/actions/<id>/fields` (and its older `/inputs`): what the step's input map can name, the
    item's fields and the outputs of the steps above it (`StepInputsService.options`)."""

    def get(self, request, action_id: str):
        options = self.step_inputs_svc.options(self.action)
        return Response(options.model_dump(mode="json"))


class WatchInputsView(WatchScopedAPIView):
    """`GET /v1/watches/<id>/fields?kind=<kind>[&rank=<n>]`: what a step of
    `kind` added to the watch could take, before it exists (a form adding one
    lists its choices from here), the item's fields and the outputs of the
    steps above where it goes in (`rank`; left out, last)
    (`StepInputsService.options_for`). 400 for a kind missing or not known,
    or a rank that isn't a whole number from 0."""

    def get(self, request, watch_id: str):
        kind = request.query_params.get("kind")
        if (refused := _validate_kind(kind)) is not None:
            return refused
        options = self.step_inputs_svc.options_for(self.watch, str(kind), rank=parse_rank(request))
        return Response(options.model_dump(mode="json"))
