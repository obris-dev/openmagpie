"""Index the item list's order: (account_id, feed_id, newest occurred_at, id).

Built CONCURRENTLY so an upgrade doesn't lock the items table (the biggest one)
while it builds; that needs a non-atomic migration.
"""

from django.contrib.postgres.operations import AddIndexConcurrently
from django.db import migrations, models


class Migration(migrations.Migration):
    atomic = False

    dependencies = [
        ("feeds", "0003_occurred_at_required"),
    ]

    operations = [
        AddIndexConcurrently(
            model_name="feeditem",
            index=models.Index(fields=["account_id", "feed_id", "-occurred_at", "-id"], name="feeditem_acct_feed_occ_idx"),
        ),
    ]
