"""What the vault holds for a saved signal, written once for the service,
its step-facing reads and tests: the owner kind it records, and the value,
a JSON object of the signal's secret fields (the webhook URL alone today)."""

from __future__ import annotations

import json

from vault.owners import SecretOwnerKind

# What holds a saved signal's secret, as the vault records it.
SECRET_OWNER_KIND = SecretOwnerKind.OPENBOWER_SIGNAL
# The value's key for the webhook URL.
URL_KEY = "webhook_url"


def signal_secret(url: str) -> str:
    """What the vault holds for a saved signal: its webhook URL, as JSON.
    Tests that seal one by hand use this, so the shape is written once."""
    return json.dumps({URL_KEY: url})
