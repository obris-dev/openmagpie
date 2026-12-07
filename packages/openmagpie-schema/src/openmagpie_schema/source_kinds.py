"""Source kind API wire shapes.

Shared, zero-Django source of truth for `/v1/source-kinds`: each kind of
source this server can poll, and whether it's ready to use. A kind that needs
setup (a missing token, no sign-in cookies) says what's missing and how to set
it, so a client can say so before anyone adds a source of that kind.
"""

from pydantic import BaseModel


class SourceKindStatus(BaseModel):
    """One source kind's readiness. `setup` is empty when `ready`; otherwise
    it names what's missing and how to load it."""

    kind: str
    ready: bool
    setup: str = ""


class SourceKindListResponse(BaseModel):
    items: list[SourceKindStatus]
