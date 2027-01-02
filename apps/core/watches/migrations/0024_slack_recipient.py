"""Fold a Slack step's `channel_id` / `channel_name` or `user_id` /
`user_name` into its `recipient`: `{"kind": "channel", "id": ..., "name":
...}` for a channel, `{"kind": "user", ...}` for a user, and the old keys
go. A step has one recipient from here on. Reversed, a channel's goes back
to `channel_id` / `channel_name` and a user's to `user_id` / `user_name`.

Batched by id, as the table spans every account, so memory stays bounded;
all of it in one transaction, so a fold that fails leaves every row as it
was.
"""

from django.db import migrations

_BATCH = 500
# Kept inline: a migration doesn't import app code that may change after it.
_KIND = "slack"
_OLD_KEYS = ("channel_id", "channel_name", "user_id", "user_name")


def _folded(config: dict) -> dict:
    """`config` with its old recipient keys folded into `recipient`."""
    kept = {key: value for key, value in config.items() if key not in _OLD_KEYS}
    if config.get("user_id"):
        kept["recipient"] = {"kind": "user", "id": config["user_id"], "name": config.get("user_name") or ""}
    else:
        kept["recipient"] = {
            "kind": "channel",
            "id": config.get("channel_id") or "",
            "name": config.get("channel_name") or "",
        }
    return kept


def _unfolded(config: dict) -> dict:
    """`config` with its `recipient` back in the old keys."""
    kept = {key: value for key, value in config.items() if key != "recipient"}
    recipient = config.get("recipient") or {}
    if recipient.get("kind") == "user":
        kept.update(
            channel_id="", channel_name="", user_id=recipient.get("id", ""), user_name=recipient.get("name", "")
        )
    else:
        kept.update(channel_id=recipient.get("id", ""), channel_name=recipient.get("name", ""))
    return kept


def _rewrite(apps, *, has_key: str, change) -> None:
    action_model = apps.get_model("watches", "WatchAction")
    after = ""
    while True:
        batch = list(
            action_model.objects.filter(id__gt=after, kind=_KIND, config__has_key=has_key)
            .order_by("id")
            .only("id", "config")[:_BATCH]
        )
        if not batch:
            return
        after = batch[-1].id
        for row in batch:
            row.config = change(row.config)
        action_model.objects.bulk_update(batch, ["config"])


def recipient_forward(apps, schema_editor) -> None:
    _rewrite(apps, has_key="channel_id", change=_folded)


def recipient_back(apps, schema_editor) -> None:
    _rewrite(apps, has_key="recipient", change=_unfolded)


class Migration(migrations.Migration):
    dependencies = [
        ("watches", "0023_run_unique_item_first"),
    ]

    operations = [
        migrations.RunPython(recipient_forward, recipient_back),
    ]
