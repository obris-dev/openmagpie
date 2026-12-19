"""OpenBower's DRF pieces: what a refusal from talking to OpenBower answers,
for any view whose request calls it (`signal_refused`: the bower connect's
`{"detail"}`; `signal_refused_by_field`: a saved signal's form, the message
under its field), as `integrations.api.connection_needed` is for a
connection that can't be used; and, for `/v1/openbower/signals/<id>`, the
404 and the view base (as `webhooks/api.py`)."""

from __future__ import annotations

from functools import cached_property

from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.response import Response

from accounts.api import AccountScopedAPIView, AccountScopedRequest
from common.fields import is_valid_ulid
from openmagpie_schema.openbower import OPENBOWER_SIGNAL_FIELD_WORDS

from ..models import OpenBowerSignal
from .exceptions import SignalAnsweredOddly, SignalError, SignalUnreachable
from .services.signals import OpenBowerSignalService

# OpenBower's fault, not the request's: it did not answer, or answered oddly.
_OPENBOWERS_FAULT = (SignalUnreachable, SignalAnsweredOddly)


def _status_of(exc: SignalError) -> int:
    return status.HTTP_502_BAD_GATEWAY if isinstance(exc, _OPENBOWERS_FAULT) else status.HTTP_400_BAD_REQUEST


def signal_refused(exc: SignalError) -> Response:
    """`{"detail": ...}`: a 502 when OpenBower is at fault, else a 400 (the
    request's to fix). Said away from any box, a refusal about a setting is
    led by its words ("Webhook URL: ...")."""
    words = OPENBOWER_SIGNAL_FIELD_WORDS.get(exc.field) if exc.field else None
    return Response({"detail": f"{words}: {exc}" if words else str(exc)}, status=_status_of(exc))


def signal_refused_by_field(exc: SignalError) -> Response:
    """As `signal_refused`, but a 400 about a setting goes under it
    (`{"webhook_url": [...]}`), as every form's refusal does."""
    code = _status_of(exc)
    if code == status.HTTP_400_BAD_REQUEST and exc.field:
        return Response({exc.field: [str(exc)]}, status=code)
    return Response({"detail": str(exc)}, status=code)


class SignalNotFound(APIException):
    """404 for a saved signal absent from the caller's account: the same
    body whether it never existed or belongs to another account."""

    status_code = status.HTTP_404_NOT_FOUND
    default_code = "not_found"

    def __init__(self, signal_id: str) -> None:
        super().__init__(detail={"error": "not_found", "detail": f"no signal {signal_id}"}, code=self.default_code)


class SignalSvcMixin:
    """Per-request `signal_svc`, for any view that knows the account."""

    request: AccountScopedRequest

    @cached_property
    def signal_svc(self) -> OpenBowerSignalService:
        return OpenBowerSignalService(account_id=self.request.account_id)

    def signal_or_404(self, signal_id: str) -> OpenBowerSignal:
        """The account's saved signal `signal_id`; a 404 when it isn't one (an
        id that isn't a ULID never reaches the query)."""
        if not is_valid_ulid(signal_id):
            raise SignalNotFound(signal_id)
        try:
            return self.signal_svc.get(signal_id)
        except OpenBowerSignal.DoesNotExist:
            raise SignalNotFound(signal_id) from None


class SignalScopedAPIView(SignalSvcMixin, AccountScopedAPIView):
    """An endpoint about one saved signal: `self.signal` is the row, a 404
    when it isn't the account's."""

    @cached_property
    def signal(self) -> OpenBowerSignal:
        return self.signal_or_404(str(self.kwargs["signal_id"]))
