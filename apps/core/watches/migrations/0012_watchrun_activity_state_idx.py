"""Extend the activity index with `state`: (account_id, action_id,
completed_at) becomes (account_id, action_id, completed_at, state).

A watch's summary groups each step's runs by state, finished in a range or
not finished at all; with `state` in the index, the planner can count them
from the index instead of reading every matching row. The old index is a
prefix of the new one, so everything it served (an action's activity
summary, the runs list's completed_* windows) still uses this one, and the
runs table keeps one index to maintain, not two.

Built CONCURRENTLY so an upgrade doesn't lock the runs table (one of the
busiest) while it builds; that needs a non-atomic migration. A concurrent
build that fails partway leaves an INVALID index and this migration
unrecorded, so a re-run would fail with "already exists": dropping any
leftover first makes a re-run just work. The new index is built before the
old one is dropped, so the queries are never without one.
"""

from django.contrib.postgres.operations import AddIndexConcurrently, RemoveIndexConcurrently
from django.db import migrations, models


class Migration(migrations.Migration):
    atomic = False

    dependencies = [
        ("watches", "0011_watchactionbackfill"),
    ]

    operations = [
        migrations.RunSQL(
            sql="DROP INDEX CONCURRENTLY IF EXISTS watchrun_activity_state_idx;",
            reverse_sql=migrations.RunSQL.noop,
        ),
        AddIndexConcurrently(
            model_name="watchactionrun",
            index=models.Index(
                fields=["account_id", "action_id", "completed_at", "state"],
                name="watchrun_activity_state_idx",
            ),
        ),
        RemoveIndexConcurrently(
            model_name="watchactionrun",
            name="watchrun_activity_idx",
        ),
    ]
