"""Why a bower connect did not complete on the watch's side. What OpenBower
refused comes from the integration (`integrations.openbower.exceptions`
`SignalError`s), and a connection that can't be used is
`integrations.services.ConnectionNeeded`; the HTTP status and body each
answers with are the view's (`watches/views/bower.py`)."""

from __future__ import annotations


class BowerConnectError(Exception):
    """A connect that did not complete. The message is operator-facing and
    never carries the key or a webhook URL; the status each kind answers is
    the view's (`watches/views/bower.py` `_STATUS`, a 400 when unlisted)."""


class NoItemFields(BowerConnectError):
    pass


class ActionNotAdded(BowerConnectError):
    """The signal exists in OpenBower but the action could not be added."""


class CreatedNotAdded(BowerConnectError):
    """The signal was created in OpenBower, but its answer couldn't be used
    (OpenBower's fault), so the action wasn't added."""
