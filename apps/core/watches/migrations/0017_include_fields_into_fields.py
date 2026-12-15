"""Fold a Webhook or Log step's `include_fields` into its `fields` map.

`include_fields: [title, url]` meant what `fields: {title: title, url: url}`
says, so a step's saved `include_fields` becomes that map, and the key goes:
`fields` is the one way a step says what it sends. A step that also has a
`fields` map (refused since `fields` came in) keeps its map. The config
models still take `include_fields` on input (an older CLI sends it), but
never store it.

Steps are few (at most 128 per watch path), so one pass in batches.
"""

from django.db import migrations

_BATCH = 500
# The kinds whose config had `include_fields`, kept inline: a migration
# doesn't import app code that may change after it.
_KINDS = ("webhook", "log")


def fold(config: dict) -> dict:
    """`config` with its `include_fields` folded into `fields` and dropped."""
    folded = {key: value for key, value in config.items() if key != "include_fields"}
    names = config.get("include_fields") or []
    if names and not folded.get("fields"):
        folded["fields"] = {name: name for name in names}
    return folded


def include_fields_into_fields(apps, schema_editor) -> None:
    action_model = apps.get_model("watches", "WatchAction")
    rows = action_model.objects.filter(kind__in=_KINDS, config__has_key="include_fields").only("id", "config")
    changed = []
    for row in rows.iterator(chunk_size=_BATCH):
        row.config = fold(row.config)
        changed.append(row)
    action_model.objects.bulk_update(changed, ["config"], batch_size=_BATCH)


class Migration(migrations.Migration):
    dependencies = [
        ("watches", "0016_cause_only_retry_messages"),
    ]

    operations = [
        # Nothing to undo: the config models read either shape.
        migrations.RunPython(include_fields_into_fields, migrations.RunPython.noop),
    ]
