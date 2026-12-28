"""The server's LLM settings (`ENGINE_BASE_URL`, `ENGINE_API_KEY`,
`ENGINE_MODEL`, `ENGINE_REASONING_EFFORT`) become each account's LLM
connection: every account there when this runs (not a service account, with
an active owner) gets one, its key sealed into the vault. An address with no
model stops the migration when there are accounts to hand it to (their
steps would all fail without one), saying to set ENGINE_MODEL; no address,
or one a connection wouldn't take, hands nothing off. A
server with no accounts yet hands them to its first signup instead
(`integrations.operations.seed.LLMConnectionSeedOperation`). Undone, the LLM
connections and their secrets are deleted. It also indexes connections by kind, for the reads across accounts (`llm_accounts`).

Self-contained (Django, cryptography, ulid and the standard library): a
migration doesn't import app code that may change after it (as webhooks
0002). The checks below are the connection's as of this migration
(`OpenAICompatSettings`), frozen here."""

import json
import logging
from urllib.parse import urlsplit

import ulid
from cryptography.fernet import Fernet
from django.conf import settings
from django.db import migrations, models

logger = logging.getLogger("integrations")

KIND = "llm"
API = "openai_compat"
OWNER_KIND = "connection"
EFFORTS = ("none", "minimal", "low", "medium", "high", "xhigh", "max")


NO_MODEL = (
    "ENGINE_BASE_URL is set but ENGINE_MODEL isn't, so this server's accounts can't be given their LLM "
    "connection: a connection needs a default model. Set ENGINE_MODEL to the model your filter and "
    "extract steps use when they name none, then run the upgrade again."
)


class NoModel(RuntimeError):
    """The upgrade can't hand the LLM over without a model (`NO_MODEL`)."""


# A connection's limits as of this migration (the schema's CONNECTION_*_MAX).
ADDRESS_MAX = 2048
SECRET_MAX = 4096
MODEL_MAX = 255


def _address_refusal(url: str) -> str | None:
    """Why an LLM connection wouldn't take `url` (`OpenAICompatSettings.base_url`
    and `check_delivery_url`), or None."""
    if len(url) > ADDRESS_MAX:
        return "the address is too long"
    if "\\" in url or any(char.isspace() for char in url):
        return "the address can't hold a space or a backslash"
    if any(ord(char) < 0x20 or ord(char) == 0x7F for char in url):
        return "the address can't hold a control character"
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return "the address must be an http(s) URL with a host"
    try:
        parts.port  # noqa: B018 - property access validates the port range
    except ValueError:
        return "the address has an out-of-range port"
    if parts.username is not None or parts.password is not None:
        return "the address holds a username or password"
    if "#" in url or "?" in url:
        return "the address holds # or ?"
    return None


def _key_refusal(key: str) -> str | None:
    """Why a connection wouldn't take `key` (empty is no key), or None."""
    if len(key) > SECRET_MAX:
        return "the API key is too long"
    if key and any(char.isspace() for char in key):
        return "the API key holds a space"
    if key and not (key.isascii() and key.isprintable()):
        return "the API key holds a character an API key doesn't"
    return None


def _model_refusal(model: str) -> str | None:
    if len(model) > MODEL_MAX:
        return "the model name is too long"
    if "\x00" in model:
        return "the model name holds a NUL"
    return None


def _llm_settings() -> tuple[dict, dict] | None:
    """The settings stored in the clear and the secrets sealed, or None when
    there's nothing a connection would take."""
    base_url = (getattr(settings, "ENGINE_BASE_URL", "") or "").strip()
    model = (getattr(settings, "ENGINE_MODEL", "") or "").strip()
    key = (getattr(settings, "ENGINE_API_KEY", "") or "").strip()
    effort = (getattr(settings, "ENGINE_REASONING_EFFORT", "") or "").strip() or None
    if not base_url:
        return None
    if not model:
        raise NoModel(NO_MODEL)
    if reason := _address_refusal(base_url) or _key_refusal(key) or _model_refusal(model):
        logger.warning("the ENGINE_* settings aren't a valid LLM connection, not handed to the accounts: %s", reason)
        return None
    if effort is not None and effort not in EFFORTS:
        logger.warning("ENGINE_REASONING_EFFORT isn't one a connection takes; handed off without it")
        effort = None
    public = {"api": API, "base_url": base_url.rstrip("/"), "default_model": model, "reasoning_effort": effort}
    if not key:
        public["api_key"] = ""  # an empty key isn't a secret; it's stored in the clear
    return public, ({"api_key": key} if key else {})


def hand_off(apps, schema_editor):
    Account = apps.get_model("accounts", "Account")
    UserProfile = apps.get_model("accounts", "UserProfile")
    Connection = apps.get_model("integrations", "Connection")
    Secret = apps.get_model("vault", "Secret")
    service_accounts = Account.objects.filter(is_service_account=True).values_list("id", flat=True)
    owners = (
        UserProfile.objects.filter(status="active", role="owner")
        .exclude(account_id__in=service_accounts)
        .order_by("-id")
        .values_list("account_id", "user_id")
    )
    # Newest first, so each account's first owner is the last written.
    first_owner = {str(account_id): str(user_id) for account_id, user_id in owners}
    if not first_owner:
        return  # a new install: its first signup gets the settings (`LLMConnectionSeedOperation`)
    llm = _llm_settings()
    if llm is None:
        return
    public, secrets = llm
    taken = set(Connection.objects.filter(kind=KIND).values_list("account_id", flat=True))
    fernet = Fernet(settings.SECRETS_ENCRYPTION_KEY)
    sealed_json = json.dumps(secrets, sort_keys=True)
    for account_id, user_id in first_owner.items():
        if account_id in taken:
            continue
        connection_id = str(ulid.ulid())
        secret = Secret.objects.create(
            id=str(ulid.ulid()),
            user_id=user_id,
            account_id=account_id,
            owner_kind=OWNER_KIND,
            owner_id=connection_id,
            sealed=fernet.encrypt(sealed_json.encode()).decode(),
        )
        Connection.objects.create(
            id=connection_id,
            user_id=user_id,
            account_id=account_id,
            kind=KIND,
            settings=public,
            secret_id=str(secret.id),
        )


def take_back(apps, schema_editor):
    Connection = apps.get_model("integrations", "Connection")
    Secret = apps.get_model("vault", "Secret")
    rows = Connection.objects.filter(kind=KIND)
    Secret.objects.filter(id__in=rows.values_list("secret_id", flat=True)).delete()
    rows.delete()


class Migration(migrations.Migration):
    dependencies = [
        ("integrations", "0002_openbowersignal"),
        ("accounts", "0001_initial"),
        ("vault", "0001_initial"),
    ]

    operations = [
        migrations.AddIndex(
            model_name="connection",
            index=models.Index(fields=["kind", "id"], name="connection_kind_id_idx"),
        ),
        migrations.RunPython(hand_off, take_back),
    ]
