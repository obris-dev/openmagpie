"""A saved webhook's target moves into the vault: its URL, header values and
sign-in are all secrets. Each row's `target` is sealed into a `vault.Secret`
(the webhook points at it by `secret_id`) and `shown` keeps what every read
shows: the method and the target masked. Reversible: undone, each target is
opened back into the row and its secret deleted.

Self-contained (Django, cryptography, ulid and the standard library): a
migration doesn't import app code that may change after it (as watches
0014). The masking below is the app's as of this migration (`redact_url`,
`WebhookTarget.target_redacted`), frozen here; `tests_vault_migration` holds
it to the app's for the rows it covers, so a later change to the app's
masking shows up there (and needs `shown` refreshed, since an edit keeps a
masked URL only when it's sent back exactly as shown)."""

import json
from typing import Any
from urllib.parse import urlsplit

import ulid
from cryptography.fernet import Fernet
from django.conf import settings
from django.db import migrations, models

OWNER_KIND = "webhook"
MASK = "***"
METHODS = ("POST", "PUT", "PATCH")
# Each sign-in kind's stored fields, and which one is its secret.
AUTH_FIELDS = {"bearer": ("token",), "basic": ("username", "password"), "api_key": ("header", "key")}
AUTH_SECRET = {"bearer": "token", "basic": "password", "api_key": "key"}


def _masked_url(url: str) -> str:
    """`scheme://host[:port]/***`, or `***` for a URL with no scheme or host
    (or a port out of range); an IPv6 host keeps its brackets."""
    try:
        parts = urlsplit(url)
        host = parts.hostname
        port = parts.port
    except ValueError:
        return MASK
    if not parts.scheme or not host:
        return MASK
    if ":" in host:
        host = f"[{host}]"
    netloc = f"{host}:{port}" if port else host
    return f"{parts.scheme}://{netloc}/{MASK}"


def _masked_auth(auth: Any) -> dict | None:
    """A sign-in of a known kind with all its fields shows with its secret
    masked (`bearer ***`), whether or not the rest of the target passes
    today's checks; anything else shows as none."""
    if not isinstance(auth, dict):
        return None
    kind = auth.get("kind")
    fields = AUTH_FIELDS.get(kind) if isinstance(kind, str) else None
    if fields is None or not all(isinstance(auth.get(name), str) and auth.get(name) for name in fields):
        return None
    return {"kind": kind, **{name: auth[name] for name in fields}, AUTH_SECRET[kind]: MASK}


def _shown(raw: dict) -> dict:
    """What a read shows of a stored target, from its stored fields."""
    stored_headers = raw.get("headers")
    headers = stored_headers if isinstance(stored_headers, dict) else {}
    method = raw.get("method")
    return {
        "method": method if method in METHODS else "POST",
        "url": _masked_url(str(raw.get("url") or "")),
        "headers": dict.fromkeys((str(name) for name in headers), MASK),
        "auth": _masked_auth(raw.get("auth")),
    }


def into_vault(apps, schema_editor):
    Webhook = apps.get_model("webhooks", "Webhook")
    Secret = apps.get_model("vault", "Secret")
    fernet = Fernet(settings.SECRETS_ENCRYPTION_KEY)
    for webhook in Webhook.objects.all().iterator():
        raw = webhook.target if isinstance(webhook.target, dict) else {}
        secret = Secret.objects.create(
            id=str(ulid.ulid()),
            user_id=webhook.user_id,
            account_id=webhook.account_id,
            owner_kind=OWNER_KIND,
            owner_id=webhook.id,
            sealed=fernet.encrypt(json.dumps(raw, sort_keys=True).encode()).decode(),
        )
        webhook.secret_id = secret.id
        webhook.shown = _shown(raw)
        webhook.save(update_fields=["secret_id", "shown"])


def out_of_vault(apps, schema_editor):
    Webhook = apps.get_model("webhooks", "Webhook")
    Secret = apps.get_model("vault", "Secret")
    fernet = Fernet(settings.SECRETS_ENCRYPTION_KEY)
    for webhook in Webhook.objects.all().iterator():
        secret = Secret.objects.filter(id=webhook.secret_id).first()
        if secret is None:
            # Never an empty target written in its place: the undo stops, naming it.
            raise RuntimeError(f"webhook {webhook.id}: its target's secret {webhook.secret_id} is missing")
        webhook.target = json.loads(fernet.decrypt(secret.sealed.encode()).decode())
        webhook.save(update_fields=["target"])
        secret.delete()


class Migration(migrations.Migration):
    dependencies = [
        ("webhooks", "0001_initial"),
        ("vault", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="webhook",
            name="shown",
            field=models.JSONField(default=dict, verbose_name="shown"),
        ),
        migrations.AddField(
            model_name="webhook",
            name="secret_id",
            field=models.CharField(default="", max_length=26, verbose_name="secret id"),
            preserve_default=False,
        ),
        migrations.RunPython(into_vault, out_of_vault),
        migrations.RemoveField(model_name="webhook", name="target"),
    ]
