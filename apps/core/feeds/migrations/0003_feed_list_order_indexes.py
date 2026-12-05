"""Indexes for the feed detail's two time-ordered lists: items by publish time
(ingest time when there is none) and sources by most recent post.

Built CONCURRENTLY so an upgrade doesn't lock the items table (the biggest one)
while it builds; that needs a non-atomic migration. The model Meta declares the
same indexes so `makemigrations --check` stays clean.
"""

from django.contrib.postgres.operations import AddIndexConcurrently
from django.db import migrations, models
from django.db.models import F
from django.db.models.functions import Coalesce


class Migration(migrations.Migration):
    atomic = False

    dependencies = [
        ("feeds", "0002_lowercase_reddit_subreddit_slugs"),
    ]

    operations = [
        AddIndexConcurrently(
            model_name="feeditem",
            index=models.Index(
                F("account_id"),
                F("feed_id"),
                Coalesce("occurred_at", "created_at").desc(),
                F("id").desc(),
                name="feeditem_acct_feed_sortat_idx",
            ),
        ),
        AddIndexConcurrently(
            model_name="source",
            index=models.Index(
                F("account_id"),
                F("feed_id"),
                F("last_event_at").desc(nulls_last=True),
                F("id").desc(),
                name="feeds_src_acct_feed_recent_idx",
            ),
        ),
    ]
