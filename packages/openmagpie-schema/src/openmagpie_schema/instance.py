"""Instance facts a client branches on, and the `/v1/instance` wire shape.

The server owns these (its settings decide them); clients read them at runtime
from the public `/v1/instance` endpoint instead of carrying their own copy, so a
web build never disagrees with the server it talks to.
"""

from enum import StrEnum

from pydantic import BaseModel


class DeploymentMode(StrEnum):
    """Who runs this instance, which decides what the web app offers.

    - SELF_HOSTED: the default. Someone runs Magpie for themselves (quick
      install, Docker Compose, their own server); the full work UI is on.
    - HOSTED: the openmagpie.ai deployment. People collect with their own
      accounts on their own machines, so the web app points them to the
      self-host install instead of offering the work UI.
    """

    SELF_HOSTED = "self_hosted"
    HOSTED = "hosted"

    @property
    def is_hosted(self) -> bool:
        return self is DeploymentMode.HOSTED


class InstanceInfo(BaseModel):
    """`GET /v1/instance`: public facts about this server, no sign-in needed.

    `signup_open`: whether a new account can be made here now (a server that
    takes only its first account closes once it has one). `first_account`:
    this server has no account yet, so whoever signs up first owns it; the
    web app sends a signed-out visitor to sign-up. Both default to an older
    server's behavior (sign-up open, accounts present)."""

    deployment: DeploymentMode
    signup_open: bool = True
    first_account: bool = False
