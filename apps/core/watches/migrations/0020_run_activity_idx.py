"""Index the runs for Activity across an account's watches.

`watchrun_acct_state_kind_idx`: one (state, kind) slice of the account's
finished runs, newest first, so each Activity list reads a slice per (state,
kind) and stops at the page; `watch_id` trails for `?watch=`. Partial on
finished runs, so the queue's claims and retries never write to it.
`watchrun_acct_queue_idx`: the account's queue (unfinished runs only),
newest first by id, for the waiting list.

Built CONCURRENTLY so an upgrade doesn't lock the runs table (one of the
busiest) while they build; that needs a non-atomic migration. A concurrent
build that fails partway leaves an INVALID index and this migration
unrecorded, so a re-run would fail with "already exists": dropping any
leftover first makes a re-run just work.
"""

from django.contrib.postgres.operations import AddIndexConcurrently
from django.db import migrations, models


class Migration(migrations.Migration):
    atomic = False

    dependencies = [
        ("watches", "0019_step_resource_labels"),
    ]

    operations = [
        migrations.RunSQL(
            sql="DROP INDEX CONCURRENTLY IF EXISTS watchrun_acct_state_kind_idx;",
            reverse_sql=migrations.RunSQL.noop,
        ),
        AddIndexConcurrently(
            model_name="watchactionrun",
            index=models.Index(
                condition=models.Q(("completed_at__isnull", False)),
                fields=["account_id", "state", "kind", "-completed_at", "-id", "watch_id"],
                name="watchrun_acct_state_kind_idx",
            ),
        ),
        migrations.RunSQL(
            sql="DROP INDEX CONCURRENTLY IF EXISTS watchrun_acct_queue_idx;",
            reverse_sql=migrations.RunSQL.noop,
        ),
        AddIndexConcurrently(
            model_name="watchactionrun",
            index=models.Index(
                condition=models.Q(("completed_at__isnull", True)),
                fields=["account_id", "-id", "watch_id"],
                name="watchrun_acct_queue_idx",
            ),
        ),
    ]
