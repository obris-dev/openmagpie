"""Give each stored RSS item the id ingest now makes: its feed's key, then the
entry's guid (`sources.connectors.rss.identity`), in the column and in the
stored payload both.

A feed's rows are unique on the old id, and a prefix only makes ids more
distinct, so the unique constraint can't trip. An item whose id already
starts with its feed's key is left as is, so a rerun after a failure changes
nothing. An item whose payload names no feed URL can't be keyed, and one a
poll stored again under its new id meanwhile is that post's older copy: both
are left as is (counted in a warning).

Non-atomic, so each batch commits on its own and no lock is held across the
whole scan: polls keep recording items while it runs, with the new ids.
There's no reverse: the old ids can collide.
"""

import hashlib
import logging
from typing import Any
from urllib.parse import urlsplit

from django.db import migrations

logger = logging.getLogger(__name__)

_BATCH = 1000
_EXTERNAL_ID_MAX = 255
_FEED_KEY_LENGTH = 12
_DEFAULT_PORTS = {80, 443}


# The key `sources.connectors.rss.identity` builds, kept inline: a migration
# doesn't import app code that may change after it.
def _feed_key(feed_url: str) -> str:
    parts = urlsplit(feed_url.strip())
    host = (parts.hostname or "").lower().removeprefix("www.")
    port = f":{parts.port}" if parts.port and parts.port not in _DEFAULT_PORTS else ""
    query = f"?{parts.query}" if parts.query else ""
    normalized = f"{host}{port}{parts.path.rstrip('/')}{query}"
    return hashlib.sha256(normalized.encode()).hexdigest()[:_FEED_KEY_LENGTH]


def _external_id(key: str, guid: str) -> str:
    whole = f"{key}:{guid}"
    if len(whole) <= _EXTERNAL_ID_MAX:
        return whole
    return f"{key}:sha256:{hashlib.sha256(guid.encode()).hexdigest()}"


def key_rss_items(apps, schema_editor) -> None:
    item_model = apps.get_model("feeds", "FeedItem")
    after = ""
    unkeyed = 0
    taken = 0
    while True:
        items = list(
            item_model.objects.filter(source_kind="rss", id__gt=after)
            .order_by("id")
            .only("id", "feed_id", "external_id", "data")[:_BATCH]
        )
        if not items:
            break
        after = items[-1].id
        planned: dict[str, tuple[Any, str]] = {}
        for item in items:
            data = item.data if isinstance(item.data, dict) else {}
            feed_url = data.get("feed_url")
            if not isinstance(feed_url, str) or not feed_url.strip():
                unkeyed += 1
                continue
            key = _feed_key(feed_url)
            if item.external_id.startswith(f"{key}:"):
                continue
            planned[str(item.id)] = (item, _external_id(key, item.external_id))
        # A poll that ran meanwhile may have stored the same post with its new
        # id already: this row is then its older copy and keeps its id.
        already = set(
            item_model.objects.filter(
                source_kind="rss",
                feed_id__in={item.feed_id for item, _ in planned.values()},
                external_id__in={new_id for _, new_id in planned.values()},
            ).values_list("feed_id", "external_id")
        )
        changed = []
        for item, new_id in planned.values():
            if (item.feed_id, new_id) in already:
                taken += 1
                continue
            item.external_id = new_id
            item.data = {**item.data, "external_id": new_id}
            changed.append(item)
        item_model.objects.bulk_update(changed, ["external_id", "data"])
    if unkeyed:
        logger.warning("%d RSS item(s) name no feed URL and keep their id.", unkeyed)
    if taken:
        logger.warning("%d RSS item(s) were stored again under their new id meanwhile and keep their old one.", taken)


class Migration(migrations.Migration):
    atomic = False

    dependencies = [
        ("feeds", "0005_feedcleanup"),
    ]

    operations = [
        migrations.RunPython(key_rss_items, migrations.RunPython.noop, atomic=False),
    ]
