"""Put the item before the step in the runs' unique key.

`(account_id, watch_id, feed_item_id, action_id)` holds the same runs unique
as `(account_id, watch_id, action_id, feed_item_id)` did; with the item before
the step, an item's runs in a watch are one range of its backing index (a
run's journey, and the queueing asking for an item's entry in the watch).

Both ways build the wanted unique index CONCURRENTLY, so the runs table isn't
locked while it builds, then swap the constraint onto it in one ALTER TABLE,
so a unique constraint holds throughout. The swap takes the table's lock only
for a moment; a `lock_timeout` makes it fail fast rather than queue every read
and write behind a long transaction, and a re-run picks up where it stopped:
each way first checks which constraint is in place, keeps an index already
built (a swap that timed out), and rebuilds one a failed build left INVALID. That needs a non-atomic
migration. Django's state is moved separately (`state_operations`).
"""

from django.db import migrations, models

TABLE = "watches_watchactionrun"
NEW_KEY = "uniq_watchactionrun_account_watch_item_action"
OLD_KEY = "uniq_watchactionrun_account_watch_action_item"
NEW_COLUMNS = "account_id, watch_id, feed_item_id, action_id"
OLD_COLUMNS = "account_id, watch_id, action_id, feed_item_id"


def _swap(schema_editor, *, want: str, columns: str, drop: str) -> None:
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("SELECT 1 FROM pg_constraint WHERE conname = %s", [want])
        if cursor.fetchone():
            return  # already swapped (a re-run after the ALTER committed)
        cursor.execute(
            "SELECT i.indisvalid FROM pg_class c JOIN pg_index i ON i.indexrelid = c.oid WHERE c.relname = %s",
            [want],
        )
        built = cursor.fetchone()
    if not (built and built[0]):  # none yet, or a build that failed partway (INVALID)
        schema_editor.execute(f"DROP INDEX CONCURRENTLY IF EXISTS {want}")
        schema_editor.execute(f"CREATE UNIQUE INDEX CONCURRENTLY {want} ON {TABLE} ({columns})")
    schema_editor.execute("SET lock_timeout = '5s'")
    try:
        schema_editor.execute(
            f"ALTER TABLE {TABLE} DROP CONSTRAINT {drop}, ADD CONSTRAINT {want} UNIQUE USING INDEX {want}"
        )
    finally:
        schema_editor.execute("RESET lock_timeout")


def item_first(apps, schema_editor) -> None:
    _swap(schema_editor, want=NEW_KEY, columns=NEW_COLUMNS, drop=OLD_KEY)


def step_first(apps, schema_editor) -> None:
    _swap(schema_editor, want=OLD_KEY, columns=OLD_COLUMNS, drop=NEW_KEY)


class Migration(migrations.Migration):
    atomic = False

    dependencies = [
        ("watches", "0022_run_entered_idx"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[migrations.RunPython(item_first, step_first)],
            state_operations=[
                migrations.RemoveConstraint(model_name="watchactionrun", name=OLD_KEY),
                migrations.AddConstraint(
                    model_name="watchactionrun",
                    constraint=models.UniqueConstraint(
                        fields=("account_id", "watch_id", "feed_item_id", "action_id"), name=NEW_KEY
                    ),
                ),
            ],
        ),
    ]
