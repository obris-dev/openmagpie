"""Connect a watch to OpenBower (`BowerConnectService`): the watch's side of
`POST /v1/watches/<id>/connect-bower`. Imported from here."""

from ._errors import ActionNotAdded, BowerConnectError, CreatedNotAdded, NoItemFields
from ._service import BowerConnection, BowerConnectService, BowerPlan

__all__ = [
    "ActionNotAdded",
    "BowerConnectError",
    "BowerConnectService",
    "BowerConnection",
    "BowerPlan",
    "CreatedNotAdded",
    "NoItemFields",
]
