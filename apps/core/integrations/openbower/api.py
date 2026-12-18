"""OpenBower's DRF pieces: what a refusal from talking to OpenBower answers
(`signal_refused`), for any view whose request calls it (the bower connect;
saved signals next), as `integrations.api.connection_needed` is for a
connection that can't be used."""

from __future__ import annotations

from rest_framework import status
from rest_framework.response import Response

from .exceptions import SignalAnsweredOddly, SignalError, SignalUnreachable

# OpenBower's fault, not the request's: it did not answer, or answered oddly.
_OPENBOWERS_FAULT = (SignalUnreachable, SignalAnsweredOddly)


def signal_refused(exc: SignalError) -> Response:
    """`{"detail": ...}`: a 502 when OpenBower is at fault, else a 400 (the
    request's to fix)."""
    code = status.HTTP_502_BAD_GATEWAY if isinstance(exc, _OPENBOWERS_FAULT) else status.HTTP_400_BAD_REQUEST
    return Response({"detail": str(exc)}, status=code)
