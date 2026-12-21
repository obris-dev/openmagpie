"""A step's Send a test (`StepTestOperation`), 200 with what came back
whether it worked or not, throttled with Settings' test
(`WebhookTestOperation`), as each is a request out from the server:

- `POST /v1/watches/<id>/actions/test` (`StepTestView`): a delivery step,
  added or not, as its form would save it (`StepTestInput`: `kind`,
  `config`, and `id` for a saved one, whose masked secrets it keeps).
- Both refuse a step that sends nowhere alike (`step_not_testable`): which
  kinds send a test is the action registry's (`delivery_action_for`).
- `POST /v1/actions/<id>/test` (`ActionTestView`): a saved step as saved
  (`magpie watch action test`). A step that sends nowhere is refused
  (`step_not_testable`); one whose saved settings this server can't read,
  too (`step_settings_unreadable`)."""

from __future__ import annotations

from functools import cached_property

from pydantic import ValidationError as PydanticValidationError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from common.pydantic_errors import pydantic_errors_to_drf
from openmagpie_schema.watch import StepTestInput

from ..actions.registry import delivery_action_for
from ..api import ActionScopedAPIView, WatchNotFound, WatchScopedAPIView, step_not_testable, step_settings_unreadable
from ..models import Watch, WatchPath
from ..operations.send_test import TEST_THROTTLE_SCOPE
from ..operations.step_test import (
    NoSuchStepError,
    StepTestOperation,
    not_testable,
    step_test_config,
)
from ..policy import PolicyError, policy_error_body
from ..registry import load_config


class StepTestView(WatchScopedAPIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = TEST_THROTTLE_SCOPE

    def post(self, request, watch_id: str):
        try:
            body = StepTestInput.model_validate(request.data)
        except PydanticValidationError as exc:
            return Response(pydantic_errors_to_drf(exc), status=status.HTTP_400_BAD_REQUEST)
        action = delivery_action_for(body.kind)
        if action is None:
            return step_not_testable(not_testable(body.kind))
        try:
            checked = step_test_config(self.watch, body.kind, body.config, step_id=body.id or None)
        except NoSuchStepError as exc:
            return Response({"id": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        except PydanticValidationError as exc:
            return Response({"config": pydantic_errors_to_drf(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except PolicyError as exc:
            return Response(policy_error_body(exc), status=status.HTTP_400_BAD_REQUEST)
        result = StepTestOperation(self.watch, action, checked, action_id=body.id or None).run()
        return Response(result.model_dump(mode="json"))


class ActionTestView(ActionScopedAPIView):
    """`POST /v1/actions/<id>/test`: a saved step's Send a test, as saved."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = TEST_THROTTLE_SCOPE

    @cached_property
    def step_watch(self) -> Watch:
        """The watch the step is on, through its path; deleted since the step
        was read, the usual 404."""
        try:
            return self.watch_svc.get(self.watch_svc.watch_id_for_path(str(self.action.path_id)))
        except (WatchPath.DoesNotExist, Watch.DoesNotExist) as exc:
            raise WatchNotFound(str(self.action.path_id)) from exc

    def post(self, request, action_id: str):
        kind = str(self.action.kind)
        action = delivery_action_for(kind)
        if action is None:
            return step_not_testable(not_testable(kind))
        try:
            config = load_config(self.action)
        except PydanticValidationError:
            config = None
        # Read as the kind's own settings (as its run reads them), or not at all.
        if not isinstance(config, action.config_class):
            return step_settings_unreadable()
        result = StepTestOperation(self.step_watch, action, config, action_id=str(self.action.id)).run()
        return Response(result.model_dump(mode="json"))
