"""Fill `entry_keys` (added by 0013) for deliveries made before it.

It fills the deliveries runs point at (a run's latest attempt), from the posts
still stored; an entry whose post is already gone can't be recovered and stays
out. Older attempts no run points at are left empty: no run's detail reads
them.

Non-atomic, so each batch commits on its own (`bulk_update` writes a batch in
one transaction) and no lock is held across the whole scan of runs: deliveries
keep being recorded while it runs. A delivery recorded meanwhile already has
its keys, and a re-run after a failure only merges the same keys again.
"""

from django.db import migrations

_BATCH = 1000


def _key(item) -> str:
    # The format `watches.delivery_key` builds (source_kind:external_id), kept
    # inline: a migration doesn't import app code that may change after it.
    return f"{item.source_kind}:{item.external_id}"


def backfill_entry_keys(apps, schema_editor) -> None:
    run_model = apps.get_model("watches", "WatchActionRun")
    delivery_model = apps.get_model("watches", "WatchActionDelivery")
    item_model = apps.get_model("feeds", "FeedItem")
    after = ""
    while True:
        runs = list(
            run_model.objects.filter(id__gt=after)
            .exclude(delivery_id="")
            .order_by("id")
            .values_list("id", "delivery_id", "feed_item_id")[:_BATCH]
        )
        if not runs:
            return
        after = runs[-1][0]
        items = item_model.objects.filter(id__in={feed_item_id for _, _, feed_item_id in runs}).only(
            "id", "source_kind", "external_id"
        )
        key_by_item = {str(item.id): _key(item) for item in items}
        keys_by_delivery: dict[str, dict[str, str]] = {}
        for _, delivery_id, feed_item_id in runs:
            if str(feed_item_id) in key_by_item:
                keys_by_delivery.setdefault(str(delivery_id), {})[str(feed_item_id)] = key_by_item[str(feed_item_id)]
        # A digest's attempt is linked from many runs, maybe across batches:
        # merge into what an earlier batch wrote.
        deliveries = list(delivery_model.objects.filter(id__in=keys_by_delivery).only("id", "entry_keys"))
        for delivery in deliveries:
            delivery.entry_keys = {**(delivery.entry_keys or {}), **keys_by_delivery[str(delivery.id)]}
        delivery_model.objects.bulk_update(deliveries, ["entry_keys"])


class Migration(migrations.Migration):
    atomic = False

    dependencies = [
        ("watches", "0013_watchactiondelivery_entry_keys"),
        ("feeds", "0004_feeditem_occurred_index"),
    ]

    operations = [
        # Nothing to undo: 0013's reverse drops the column.
        migrations.RunPython(backfill_entry_keys, migrations.RunPython.noop, atomic=False),
    ]
