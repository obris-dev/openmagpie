"""Index the queued runs by watch, so the drain can find work watch by watch.

The drain starts from active watches: each one's oldest due run is one probe
into this index, and a batch of watches' due runs is a short range each. A
paused watch is never probed, so its queued runs cost the drain nothing,
however many pile up. Partial (pending, or a failure still due a retry, not
yet finished), so it holds only the queue, not the runs table's history.

Built CONCURRENTLY so an upgrade doesn't lock the runs table (one of the
busiest) while it builds; that needs a non-atomic migration. A concurrent
build that fails partway leaves an INVALID index and this migration
unrecorded, so a re-run would fail with "already exists": dropping any
leftover first makes a re-run just work.
"""

from django.contrib.postgres.operations import AddIndexConcurrently
from django.db import migrations, models


class Migration(migrations.Migration):
    atomic = False

    dependencies = [
        ("watches", "0014_backfill_entry_keys"),
    ]

    operations = [
        migrations.RunSQL(
            sql="DROP INDEX CONCURRENTLY IF EXISTS watchrun_watch_due_idx;",
            reverse_sql=migrations.RunSQL.noop,
        ),
        AddIndexConcurrently(
            model_name="watchactionrun",
            index=models.Index(
                condition=models.Q(("completed_at__isnull", True), ("state__in", ["pending", "failed"])),
                fields=["account_id", "watch_id", "scheduled_at"],
                name="watchrun_watch_due_idx",
            ),
        ),
    ]
