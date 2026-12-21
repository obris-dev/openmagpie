"""Leave `prior_run_id` blank only on an item's first run in its watch.

A backfill used to leave `prior_run_id` blank whatever the item had run
before, so a blank prior run didn't yet mean the item entered its watch. Each
blank-prior run whose item already had an earlier run in the watch gets that
earlier run (the latest before it, of any step) as its prior run, the rule new
runs follow (`_priors`). Which runs change is exact: only a run
created after another of its item's runs in the watch. One pass over the runs,
sorted once by (account, watch, item, created). Fills a blank field only;
nothing is deleted, and the reverse leaves the values in place.
"""

from django.db import migrations

FILL_PRIOR = """
UPDATE watches_watchactionrun AS run
SET prior_run_id = earlier.prev
FROM (
    SELECT id, prior_run_id,
           LAG(id) OVER (PARTITION BY account_id, watch_id, feed_item_id ORDER BY created_at, id) AS prev
    FROM watches_watchactionrun
) AS earlier
WHERE run.id = earlier.id AND earlier.prior_run_id = '' AND earlier.prev IS NOT NULL;
"""


class Migration(migrations.Migration):
    dependencies = [
        ("watches", "0020_run_activity_idx"),
    ]

    operations = [
        migrations.RunSQL(sql=FILL_PRIOR, reverse_sql=migrations.RunSQL.noop),
    ]
