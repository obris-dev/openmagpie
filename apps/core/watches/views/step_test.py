"""`POST /v1/watches/<id>/actions/test`: send a test from a webhook step,
added or not (`StepTestOperation`). The body is the step as its form would save it
(`StepTestInput`: `kind`, `config`, and `id` for a saved one, whose masked
secrets it keeps). 200 with what came back, whether it worked or not; throttled with
Settings' test (`WebhookTestOperation`), as each is a request out from the server."""

from __future__ import annotations

from pydantic import ValidationError as PydanticValidationError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from common.pydantic_errors import pydantic_errors_to_drf
from openmagpie_schema.watch import StepTestInput

from ..api import WatchScopedAPIView
from ..operations.step_test import StepTestOperation
from ..policy import PolicyError, policy_error_body
from ..services.watches._step_targets import NoSuchWebhookStepError


class StepTestView(WatchScopedAPIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "webhook_test"

    def post(self, request, watch_id: str):
        try:
            body = StepTestInput.model_validate(request.data)
        except PydanticValidationError as exc:
            return Response(pydantic_errors_to_drf(exc), status=status.HTTP_400_BAD_REQUEST)
        try:
            checked = self.action_svc.test_config(self.watch.initial_path_id, body.config, step_id=body.id or None)
        except NoSuchWebhookStepError as exc:
            return Response({"id": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        except PydanticValidationError as exc:
            return Response({"config": pydantic_errors_to_drf(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except PolicyError as exc:
            return Response(policy_error_body(exc), status=status.HTTP_400_BAD_REQUEST)
        result = StepTestOperation(self.watch, checked, action_id=body.id or None).run()
        return Response(result.model_dump(mode="json"))
