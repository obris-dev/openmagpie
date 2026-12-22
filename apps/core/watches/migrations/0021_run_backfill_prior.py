"""Leave `prior_run_id` blank only on an item's entry into its watch.

A backfill used to leave `prior_run_id` blank whatever the item had run
before, so a blank prior run didn't yet mean the item entered its watch. Of
an item's blank-prior runs in a watch, the first (by id, so by when it was
queued) stays blank, its entry; each later one points at it, the rule new
runs follow (`_priors`). Only blank-prior runs count, so an item whose entry a
past `replace` deleted, while a later run of it survived, keeps the requeued
run as its entry. The first by id is a best reading of history: if an older
later-step backfill run (left blank) predates the run a past `replace`
requeued, the older one is kept as the entry, dated when it was queued. One
pass over the blank-prior runs, sorted once by
(account, watch, item, id). Fills a blank field only; nothing is deleted, and
the reverse leaves the values in place.
"""

from django.db import migrations

FILL_PRIOR = """
UPDATE watches_watchactionrun AS run
SET prior_run_id = blanks.entry
FROM (
    SELECT id,
           FIRST_VALUE(id) OVER (PARTITION BY account_id, watch_id, feed_item_id ORDER BY id) AS entry
    FROM watches_watchactionrun
    WHERE prior_run_id = ''
) AS blanks
WHERE run.id = blanks.id AND blanks.id <> blanks.entry;
"""


class Migration(migrations.Migration):
    dependencies = [
        ("watches", "0020_run_activity_idx"),
    ]

    operations = [
        migrations.RunSQL(sql=FILL_PRIOR, reverse_sql=migrations.RunSQL.noop),
    ]
