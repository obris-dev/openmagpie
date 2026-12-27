"""`manage.py emit_install_completed`: fire the install funnel's completion event.

Run by a self-hosted install (`magpie-admin install`) once it's running;
telemetry is opt-out, so it sends on the default and no-ops only if the operator
turned it off (capture() gates on mode). One-shot: emit + flush, because the
process exits immediately and the SDK batches captures on a background thread
that would otherwise be torn down first.
"""

from typing import Any

from django.core.management.base import BaseCommand

from ... import client, events
from ...constants import Surface


class Command(BaseCommand):
    help = "Emit the install_completed telemetry event (no-op only when opted out)."

    def handle(self, *args: Any, **options: Any) -> None:
        events.install_completed(surface=Surface.SYSTEM.value)
        client.flush()
