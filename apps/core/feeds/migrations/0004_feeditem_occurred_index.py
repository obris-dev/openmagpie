"""Index the item list's order: (account_id, feed_id, newest occurred_at, id).

Built CONCURRENTLY so an upgrade doesn't lock the items table (the biggest one)
while it builds; that needs a non-atomic migration.

A concurrent build that fails partway (cancelled, a deadlock) leaves an INVALID
index behind and this migration unrecorded, so a re-run would fail with
"already exists". Dropping any leftover first makes a re-run just work.
"""

from django.contrib.postgres.operations import AddIndexConcurrently
from django.db import migrations, models


class Migration(migrations.Migration):
    atomic = False

    dependencies = [
        ("feeds", "0003_occurred_at_required"),
    ]

    operations = [
        migrations.RunSQL(
            sql="DROP INDEX CONCURRENTLY IF EXISTS feeditem_acct_feed_occ_idx;",
            reverse_sql=migrations.RunSQL.noop,
        ),
        AddIndexConcurrently(
            model_name="feeditem",
            index=models.Index(fields=["account_id", "feed_id", "-occurred_at", "-id"], name="feeditem_acct_feed_occ_idx"),
        ),
    ]
