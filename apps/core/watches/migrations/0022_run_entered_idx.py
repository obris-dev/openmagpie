"""Index where items entered their watches, for Activity's entered figure.

`watchrun_acct_entered_idx`: the account's runs with a blank prior run (the
one where each item entered its watch), newest created first; `watch_id`
trails for `?watch=`. Partial on the blank prior run, so it holds the entries,
one per item per watch as the queueing keeps them.

Built CONCURRENTLY so an upgrade doesn't lock the runs table while it builds;
that needs a non-atomic migration. A concurrent build that fails partway
leaves an INVALID index and this migration unrecorded, so dropping any
leftover first makes a re-run just work.
"""

from django.contrib.postgres.operations import AddIndexConcurrently
from django.db import migrations, models


class Migration(migrations.Migration):
    atomic = False

    dependencies = [
        ("watches", "0021_run_backfill_prior"),
    ]

    operations = [
        migrations.RunSQL(
            sql="DROP INDEX CONCURRENTLY IF EXISTS watchrun_acct_entered_idx;",
            reverse_sql=migrations.RunSQL.noop,
        ),
        AddIndexConcurrently(
            model_name="watchactionrun",
            index=models.Index(
                condition=models.Q(("prior_run_id", "")),
                fields=["account_id", "-created_at", "-id", "watch_id"],
                name="watchrun_acct_entered_idx",
            ),
        ),
    ]
