"""A step's Send a test (`StepTestOperation`), 200 with what came back
whether it worked or not, throttled with Settings' test
(`WebhookTestOperation`), as each is a request out from the server:

- `POST /v1/watches/<id>/actions/test` (`StepTestView`): a delivery step,
  added or not, as its form would save it (`StepTestInput`: `kind`,
  `config`, and `id` for a saved one, whose masked secrets it keeps).
- `POST /v1/actions/<id>/test` (`ActionTestView`): a saved step as saved
  (`magpie watch action test`). A step that sends nowhere is refused
  (`step_not_testable`); one whose saved settings this server can't read,
  under `config`."""

from __future__ import annotations

from functools import cached_property

from pydantic import ValidationError as PydanticValidationError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from common.pydantic_errors import pydantic_errors_to_drf
from openmagpie_schema.watch import StepTestInput
from openmagpie_schema.watch_actions import DeliveryConfigBase

from .. import run_messages
from ..api import ActionScopedAPIView, WatchScopedAPIView, step_not_testable
from ..models import Watch
from ..operations.step_test import NoSuchStepError, StepTestOperation, is_testable, step_test_config
from ..policy import PolicyError, policy_error_body
from ..registry import load_config

# Every test shares one rate: each is a request out from the server.
_TEST_THROTTLE_SCOPE = "webhook_test"


class StepTestView(WatchScopedAPIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = _TEST_THROTTLE_SCOPE

    def post(self, request, watch_id: str):
        try:
            body = StepTestInput.model_validate(request.data)
        except PydanticValidationError as exc:
            return Response(pydantic_errors_to_drf(exc), status=status.HTTP_400_BAD_REQUEST)
        try:
            checked = step_test_config(self.watch, body.kind.value, body.config, step_id=body.id or None)
        except NoSuchStepError as exc:
            return Response({"id": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        except PydanticValidationError as exc:
            return Response({"config": pydantic_errors_to_drf(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except PolicyError as exc:
            return Response(policy_error_body(exc), status=status.HTTP_400_BAD_REQUEST)
        result = StepTestOperation(self.watch, body.kind.value, checked, action_id=body.id or None).run()
        return Response(result.model_dump(mode="json"))


class ActionTestView(ActionScopedAPIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = _TEST_THROTTLE_SCOPE

    @cached_property
    def step_watch(self) -> Watch:
        """The watch the step is on, through its path."""
        return self.watch_svc.get(self.watch_svc.watch_id_for_path(str(self.action.path_id)))

    def post(self, request, action_id: str):
        kind = str(self.action.kind)
        if not is_testable(kind):
            return step_not_testable(
                f"A {kind} step doesn't send anywhere; only webhook and OpenBower steps send a test."
            )
        try:
            config = load_config(self.action)
        except PydanticValidationError:
            return Response({"config": [run_messages.CONFIG_INVALID]}, status=status.HTTP_400_BAD_REQUEST)
        assert isinstance(config, DeliveryConfigBase)  # a delivery kind's config
        result = StepTestOperation(self.step_watch, kind, config, action_id=str(self.action.id)).run()
        return Response(result.model_dump(mode="json"))
