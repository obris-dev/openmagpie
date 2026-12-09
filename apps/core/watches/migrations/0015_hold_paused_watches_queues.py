"""Hold the queue of every watch that's already paused.

From now on pausing a watch moves its queued runs (pending, and a failure
still retrying) to `paused`, which the drain and the digest flush skip. A
watch paused before this has its queued runs still `pending`, so they would
keep running; this holds them now, as a pause would have. Resuming the watch
releases them.

Non-atomic, one watch at a time: each UPDATE commits on its own, and no lock
is held across the scan.
"""

from django.db import migrations
from django.db.models import Q

# A run waiting to be claimed, or a failure the drain would retry (no
# completed_at: it hasn't used up its attempts). Values inline: a migration
# doesn't import app code that may change after it.
_HELD = Q(state="pending") | Q(state="failed", completed_at__isnull=True)


def hold_paused_watches_queues(apps, schema_editor) -> None:
    watch_model = apps.get_model("watches", "Watch")
    run_model = apps.get_model("watches", "WatchActionRun")
    for account_id, watch_id in watch_model.objects.filter(is_active=False).values_list("account_id", "id").iterator():
        run_model.objects.filter(account_id=account_id, watch_id=watch_id).filter(_HELD).update(state="paused")


class Migration(migrations.Migration):
    atomic = False

    dependencies = [
        ("watches", "0014_backfill_entry_keys"),
    ]

    operations = [
        # Back the other way it holds nothing: a resume releases the runs.
        migrations.RunPython(hold_paused_watches_queues, migrations.RunPython.noop, atomic=False),
    ]
