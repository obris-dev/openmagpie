"""An account keeps several connections of a kind that keeps several (an
LLM's), each named, one its default; one of any other kind, with no name.
An account had at most one LLM connection before this: it becomes the
account's default, named for its address's host (as the hand-off names one,
`connection_name_for`), so its steps keep running on it.

Self-contained: the naming below is the app's as of this migration
(`openmagpie_schema.connections.connection_name_for`), frozen here. Undone
only while every account keeps one connection of each kind (what came
before allows no more)."""

from urllib.parse import urlsplit

from django.db import migrations, models

KIND = "llm"
FALLBACK_NAME = "LLM"


def name_for(base_url: str) -> str:
    """A connection's name from its address: its host, with its port when
    the address gives one."""
    parts = urlsplit(base_url)
    host = parts.hostname
    if not host:
        return FALLBACK_NAME
    if ":" in host:
        host = f"[{host}]"
    try:
        port = parts.port
    except ValueError:
        port = None
    return f"{host}:{port}" if port else host


def name_and_default_each_llm_connection(apps, schema_editor):
    Connection = apps.get_model("integrations", "Connection")
    for connection in Connection.objects.filter(kind=KIND, name="").iterator(chunk_size=500):
        connection.name = name_for(str(connection.settings.get("base_url", "")))
        connection.is_default = True
        connection.save(update_fields=["name", "is_default"])


def refuse_undo_with_several(apps, schema_editor):
    """Before this, an account kept one connection of a kind: undoing it
    with more would fail on the unique key, so it's refused saying which."""
    Connection = apps.get_model("integrations", "Connection")
    several = (
        Connection.objects.values("account_id", "kind")
        .annotate(count=models.Count("id"))
        .filter(count__gt=1)
        .order_by("account_id", "kind")
        .first()
    )
    if several is not None:
        raise RuntimeError(
            f"Account {several['account_id']} has {several['count']} {several['kind']} connections. "
            "Delete all but one of each kind before undoing this migration."
        )


class Migration(migrations.Migration):

    dependencies = [
        ('integrations', '0003_llm_connections_from_settings'),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name='connection',
            name='uniq_connection_account_kind',
        ),
        migrations.AddField(
            model_name='connection',
            name='is_default',
            field=models.BooleanField(default=False, verbose_name='is default'),
        ),
        migrations.AddField(
            model_name='connection',
            name='name',
            field=models.CharField(blank=True, default='', max_length=255, verbose_name='name'),
        ),
        migrations.RunPython(name_and_default_each_llm_connection, refuse_undo_with_several),
        migrations.AddConstraint(
            model_name='connection',
            constraint=models.UniqueConstraint(fields=('account_id', 'kind', 'name'), name='uniq_connection_account_kind_name'),
        ),
        migrations.AddConstraint(
            model_name='connection',
            constraint=models.UniqueConstraint(condition=models.Q(('is_default', True)), fields=('account_id', 'kind'), name='uniq_connection_default'),
        ),
    ]
