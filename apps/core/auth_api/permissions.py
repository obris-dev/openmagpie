"""Gates on how this instance is deployed."""

from django.conf import settings
from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.permissions import BasePermission

from .constants import AuthErrorCode, error_body

# Where a hosted deployment points people instead.
SELF_HOST_GUIDE_URL = "https://github.com/obris-dev/openmagpie"


class HostedDeploymentRefused(APIException):
    status_code = status.HTTP_403_FORBIDDEN

    def __init__(self) -> None:
        super().__init__(
            error_body(
                AuthErrorCode.HOSTED_DEPLOYMENT,
                f"This deployment doesn't host accounts. Run OpenMagpie yourself: {SELF_HOST_GUIDE_URL}",
            )
        )


class AccountsOffered(BasePermission):
    """Refuses every way to obtain or extend a session on a hosted deployment
    (signup, login, the CLI handshake, both refresh endpoints, minting a CLI
    token): people run Magpie themselves, so there are no hosted accounts to
    create, sign in to, or keep alive. Raises rather than returning False: DRF
    answers a False on an unauthenticated request with 401 NotAuthenticated,
    not 403, so a refusal of the whole deployment must raise its own 403."""

    def has_permission(self, request, view) -> bool:
        if settings.OPENMAGPIE_DEPLOYMENT.is_hosted:
            raise HostedDeploymentRefused()
        return True
