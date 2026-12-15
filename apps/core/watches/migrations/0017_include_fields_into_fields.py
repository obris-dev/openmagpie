"""Fold a Webhook or Log step's `include_fields` into its `fields` map.

`include_fields: [title, url]` meant what `fields: {title: title, url: url}`
says, so a step's saved `include_fields` becomes that map, and the key goes:
`fields` is the one way a step says what it sends. A step that also has a
non-empty `fields` map (refused since `fields` came in) keeps its map. The
config models refuse `include_fields` from here on (only an older CLI's `[]`
passes, and is dropped).

Batched by id, each batch written on its own: the table spans every account,
so nothing bounds it but the batch.
"""

from django.db import migrations

_BATCH = 500
# The kinds whose config had `include_fields`, kept inline: a migration
# doesn't import app code that may change after it.
_KINDS = ("webhook", "log")


def _fold(config: dict) -> dict:
    """`config` with its `include_fields` folded into `fields` and dropped."""
    folded = {key: value for key, value in config.items() if key != "include_fields"}
    names = config.get("include_fields") or []
    if names and not folded.get("fields"):
        folded["fields"] = {name: name for name in names}
    return folded


def include_fields_into_fields(apps, schema_editor) -> None:
    action_model = apps.get_model("watches", "WatchAction")
    after = ""
    while True:
        batch = list(
            action_model.objects.filter(id__gt=after, kind__in=_KINDS, config__has_key="include_fields")
            .order_by("id")
            .only("id", "config")[:_BATCH]
        )
        if not batch:
            return
        after = batch[-1].id
        for row in batch:
            row.config = _fold(row.config)
        action_model.objects.bulk_update(batch, ["config"])


class Migration(migrations.Migration):
    dependencies = [
        ("watches", "0016_cause_only_retry_messages"),
    ]

    operations = [
        # Nothing to undo: the code before this reads `fields` too, and a folded
        # step sends what its list did.
        migrations.RunPython(include_fields_into_fields, migrations.RunPython.noop),
    ]
