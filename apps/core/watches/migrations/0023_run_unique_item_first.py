"""Put the item before the step in the runs' unique key.

`(account_id, watch_id, feed_item_id, action_id)` holds the same runs unique
as `(account_id, watch_id, action_id, feed_item_id)` did; with the item before
the step, an item's runs in a watch are one range of its backing index (a
run's journey, and a first-step backfill asking which items are already in
the watch).

The new unique index is built CONCURRENTLY so an upgrade doesn't lock the
runs table while it builds, then one ALTER TABLE swaps the constraint onto it
(dropping the old one), so a unique constraint holds throughout. That needs a
non-atomic migration. A concurrent build that fails partway leaves an INVALID
index and this migration unrecorded, so dropping any leftover first makes a
re-run just work. Django's state is moved separately (`state_operations`).
"""

from django.db import migrations, models

NEW_INDEX = "uniq_watchactionrun_account_watch_item_action"
OLD = "uniq_watchactionrun_account_watch_action_item"


class Migration(migrations.Migration):
    atomic = False

    dependencies = [
        ("watches", "0022_run_entered_idx"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunSQL(
                    sql=f"DROP INDEX CONCURRENTLY IF EXISTS {NEW_INDEX};",
                    reverse_sql=migrations.RunSQL.noop,
                ),
                migrations.RunSQL(
                    sql=(
                        f"CREATE UNIQUE INDEX CONCURRENTLY {NEW_INDEX} ON watches_watchactionrun "
                        "(account_id, watch_id, feed_item_id, action_id);"
                    ),
                    reverse_sql=migrations.RunSQL.noop,
                ),
                migrations.RunSQL(
                    sql=(
                        f"ALTER TABLE watches_watchactionrun DROP CONSTRAINT {OLD}, "
                        f"ADD CONSTRAINT {NEW_INDEX} UNIQUE USING INDEX {NEW_INDEX};"
                    ),
                    reverse_sql=(
                        f"ALTER TABLE watches_watchactionrun DROP CONSTRAINT {NEW_INDEX}, "
                        f"ADD CONSTRAINT {OLD} UNIQUE (account_id, watch_id, action_id, feed_item_id);"
                    ),
                ),
            ],
            state_operations=[
                migrations.RemoveConstraint(model_name="watchactionrun", name=OLD),
                migrations.AddConstraint(
                    model_name="watchactionrun",
                    constraint=models.UniqueConstraint(
                        fields=("account_id", "watch_id", "feed_item_id", "action_id"), name=NEW_INDEX
                    ),
                ),
            ],
        ),
    ]
