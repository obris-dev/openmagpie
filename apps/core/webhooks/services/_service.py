"""An account's saved webhooks: list, read, create, edit, delete. The one
place `Webhook` rows are read or written, and the one place a webhook's
target is opened (through the vault, `vault.SecretService`: its URL, header
values and sign-in are all secrets). A read shows `shown`, written with it.
A write is checked as a step's target is (`WebhookTarget`): its shape on
input, a masked secret kept only from the saved one (`target_restored`), and
the URL's write-time check (`delivery_url_refusal`).

The row and its target are written as `vault.SecretOwnerWrites` writes any
owner's (the vault its own store; an edit writes only what changed, and is
refused when another edit wrote the row since it was read), so a webhook
never shows another target than the one it sends to."""

from __future__ import annotations

import builtins
import json
import logging
from collections.abc import Iterable, Sequence
from functools import cached_property
from typing import Any

from common.delivery_policy import delivery_url_refusal
from openmagpie_schema.masking import URL_MASKED_REFUSAL, SecretNotKeptError, looks_redacted_url
from openmagpie_schema.watch_actions import WebhookTarget
from openmagpie_schema.webhooks import WebhookInput
from vault.box import SecretsUnreadable
from vault.models import Secret
from vault.owners import SecretOwnerKind
from vault.services import SecretOwner, SecretOwnerWrites, SecretService, read_owned_secret

from ..models import Webhook
from ._errors import WebhookChanged, WebhookGone, WebhookRefused
from ._targets import shown_of, target_fields, typed_target

logger = logging.getLogger("webhooks")

_URL = "url"
_NAME = "name"
# What holds a webhook's secret, as the vault records it.
SECRET_OWNER_KIND = SecretOwnerKind.WEBHOOK

# A saved webhook's optional fields (method, headers, auth; any added later
# too): an edit that leaves one out keeps the saved value, so a file without
# `auth`, or a client that doesn't know a newer field, never clears it.
KEPT_WHEN_OMITTED = tuple(name for name, field in WebhookTarget.model_fields.items() if not field.is_required())


class WebhookService:
    """Saved webhooks of one account."""

    class Global:
        """Across accounts: what the vault's sweep asks."""

        @staticmethod
        def secret_id_by_webhook_id(webhook_ids: Sequence[str]) -> dict[str, str]:
            """A map of each of these webhooks' ids to the id of the secret it
            points at now; a webhook that's gone is missing from it. The
            vault's sweep asks a batch at a time (`vault.owners`)."""
            rows = Webhook.objects.filter(id__in=webhook_ids).values_list("id", "secret_id")
            return {str(webhook_id): str(secret_id) for webhook_id, secret_id in rows}

    def __init__(self, *, account_id: str) -> None:
        if not account_id:
            raise ValueError("WebhookService needs an account_id")
        self.account_id = account_id

    @cached_property
    def vault(self) -> SecretService:
        return SecretService(account_id=self.account_id)

    @cached_property
    def writes(self) -> SecretOwnerWrites:
        owner = SecretOwner(
            objects=Webhook.objects,
            kind=SECRET_OWNER_KIND,
            gone=WebhookGone,
            changed=WebhookChanged,
            taken=lambda webhook: self._name_taken(webhook.name),
        )
        return SecretOwnerWrites(owner, self.vault)

    # ── reads ──────────────────────────────────────────────────────────

    def list(self, *, after: str | None, limit: int) -> builtins.list[Webhook]:
        """Newest first, `limit` rows after the cursor id `after`."""
        rows = Webhook.objects.filter(account_id=self.account_id)
        if after:
            rows = rows.filter(id__lt=after)
        return list(rows.order_by("-id")[:limit])

    def get(self, webhook_id: str) -> Webhook:
        """The account's webhook `webhook_id`; raises `Webhook.DoesNotExist`."""
        return Webhook.objects.get(id=webhook_id, account_id=self.account_id)

    def find_by_id(self, webhook_id: str) -> Webhook | None:
        """The account's webhook `webhook_id`, or None."""
        return Webhook.objects.filter(id=webhook_id, account_id=self.account_id).first()

    def existing_ids(self, webhook_ids: Iterable[str], /) -> set[str]:
        """Of `webhook_ids`, the ones that are webhooks in this account. One
        query (as `FeedService.existing_ids`)."""
        return {
            str(i)
            for i in Webhook.objects.filter(account_id=self.account_id, id__in=set(webhook_ids)).values_list(
                "id", flat=True
            )
        }

    def names(self, webhook_ids: Iterable[str]) -> dict[str, str]:
        """Each of these webhooks' name, by id, in one query (one another
        account's, or gone, has no key). Unpaged: callers pass a chain's
        pointers, at most `PATH_MAX_ACTIONS`."""
        wanted = {webhook_id for webhook_id in webhook_ids if webhook_id}
        if not wanted:
            return {}
        rows = Webhook.objects.filter(account_id=self.account_id, id__in=wanted).values_list("id", "name")
        return {str(webhook_id): name for webhook_id, name in rows}

    def sendable_target_by_id(self, webhook_id: str) -> WebhookTarget:
        """Webhook `webhook_id`'s saved target, checked in full, as a send
        needs it, read through `read_owned_secret`: raises `SecretOwnerGone`
        when the webhook isn't the account's (or was deleted meanwhile),
        `SecretsUnreadable` when this server's key doesn't open it, pydantic's
        `ValidationError` when today's checks refuse it. Logs nothing: the
        caller says what it means for its send."""
        return read_owned_secret(lambda: self.find_by_id(webhook_id), self.sendable_target)

    def sendable_target(self, webhook: Webhook) -> WebhookTarget:
        """The saved target checked in full, as a send needs it (unlike
        `target_of`, which reads any row): raises `SecretsUnreadable` when the
        key doesn't open it, and pydantic's `ValidationError` for one today's
        checks refuse."""
        return WebhookTarget.model_validate(self._stored(webhook))

    # ── locks (in the caller's transaction) ────────────────────────────

    def lock_for_delete(self, webhook_id: str) -> Webhook | None:
        """The webhook, locked for its delete (`FOR UPDATE`), or None when
        it's gone (a delete that got here first)."""
        return Webhook.objects.select_for_update().filter(id=webhook_id, account_id=self.account_id).first()

    def lock_existing(self, webhook_ids: Iterable[str]) -> set[str]:
        """Lock these webhooks while a step pointing at them is written (`FOR
        NO KEY UPDATE`, which waits on a delete's `FOR UPDATE`) and return
        the ids still there, in a fixed order so two writers can't deadlock.

        Stronger than the guard needs, on purpose: `FOR NO KEY UPDATE` also
        conflicts with itself and with an edit of the webhook, so step saves
        pointing at one webhook, and its edit in Settings, take turns for the
        length of each save's transaction (short: a chain write). `FOR KEY
        SHARE`, what Postgres's own foreign keys take, would block only the
        delete, but Django can't ask for it without raw SQL; worth it only if
        saves on one webhook ever queue noticeably."""
        wanted = sorted({webhook_id for webhook_id in webhook_ids if webhook_id})
        if not wanted:
            return set()
        rows = (
            Webhook.objects.select_for_update(no_key=True)
            .filter(account_id=self.account_id, id__in=wanted)
            .order_by("id")
            .values_list("id", flat=True)
        )
        return {str(webhook_id) for webhook_id in rows}

    def target_of(self, webhook: Webhook) -> WebhookTarget | None:
        """The saved target, typed, for an edit or a test to keep its masked
        secrets from; None when the key doesn't open it (they're entered
        again). Otherwise never raises: a target today's checks refuse (saved
        before a check got stricter) still reads, as stored, so it can't fail
        its own edit; each part that doesn't parse at all reads as its default
        (an auth that doesn't is none, and is entered again). A send reads it
        through `sendable_target` instead, which checks it in full."""
        try:
            raw = self._stored(webhook)
        except SecretsUnreadable:
            logger.warning("webhook %s: its saved target can't be read with this server's key", webhook.id)
            return None
        return typed_target(raw, webhook_id=str(webhook.id))

    def _stored(self, webhook: Webhook) -> dict[str, Any]:
        """The saved target as stored in the vault. Raises `SecretsUnreadable`
        when the key doesn't open it, it's gone, or it isn't an object."""
        self._assert_scope(webhook)
        try:
            raw = json.loads(self.vault.open(webhook.secret_id, owner_kind=SECRET_OWNER_KIND, owner_id=str(webhook.id)))
        except Secret.DoesNotExist as exc:
            raise SecretsUnreadable() from exc
        if not isinstance(raw, dict):
            raise SecretsUnreadable()
        return raw

    # ── writes ─────────────────────────────────────────────────────────

    def resolve_target(self, submitted: WebhookTarget, prior: WebhookTarget | None) -> WebhookTarget:
        """`submitted` against the saved `prior` (None for a new one): each
        optional field it leaves out keeps its saved value (`KEPT_WHEN_OMITTED`:
        missing means keep, `null` / `{}` sent means clear), each secret it
        sends back masked is the saved one, and its URL is checked. Raises
        `WebhookRefused` naming the field, or pydantic's `ValidationError`
        for a kept value today's checks refuse."""
        if prior is not None:
            omitted = [key for key in KEPT_WHEN_OMITTED if key not in submitted.model_fields_set]
            submitted = submitted.model_copy(update={key: getattr(prior, key) for key in omitted})
        if prior is None and looks_redacted_url(submitted.url):
            raise WebhookRefused(URL_MASKED_REFUSAL, _URL)
        try:
            restored = submitted.target_restored(prior)
        except SecretNotKeptError as exc:
            raise WebhookRefused(str(exc), exc.field) from exc
        # Checked again in full: a value kept from a saved row (one saved
        # before a check got stricter) is refused here, under its field.
        target = WebhookTarget.model_validate({**target_fields(submitted), **restored})
        if refusal := delivery_url_refusal(target.url):
            raise WebhookRefused(refusal, _URL)
        return target

    def build(self, *, user_id: str, data: WebhookInput) -> Webhook:
        """A new webhook from `data`, unsaved (a dry run shows it as is;
        nothing goes in the vault)."""
        webhook, _target = self._build(user_id=user_id, data=data)
        return webhook

    def create(self, *, user_id: str, data: WebhookInput) -> Webhook:
        """Its target first, then the row pointing at it. A name taken
        between the check and here (the unique constraint) is the same
        refusal, and its secret is dropped."""
        webhook, target = self._build(user_id=user_id, data=data)
        self.writes.create(webhook, self._target_json(target))
        return webhook

    def update(self, webhook: Webhook, data: WebhookInput, *, dry_run: bool) -> Webhook:
        """Writes only what changed: a target change `shown` doesn't show (a
        token, a header value, the masked part of the URL) replaces the
        secret in place; a name alone updates the row; a target change it
        does show (with or without a new name) takes a new secret, the row
        switched to it (`SecretOwnerWrites.update`); a saved target that
        can't be read is written anew. Raises `WebhookChanged` when another
        edit wrote it since it was read, `WebhookGone` when it was deleted."""
        stored = (webhook.name, dict(webhook.shown))
        webhook, target, prior = self._build_update(webhook, data)
        if dry_run:
            return webhook
        target_changed = prior is None or target_fields(target) != target_fields(prior)
        row_changed = (webhook.name, webhook.shown) != stored
        self.writes.update(
            webhook,
            value=self._target_json(target) if target_changed else None,
            fields={"name": webhook.name, "shown": webhook.shown} if row_changed else {},
        )
        return webhook

    def delete(self, webhook: Webhook) -> None:
        """Delete the row and its secret, with no check. Deleting a webhook
        goes through `watches.operations.webhook_steps.WebhookDeleteOperation`,
        which locks it and refuses while a step sends to it (as a feed's
        delete goes through `FeedDeleteOperation`); called directly, a step
        still pointing at it would fail every send."""
        self._assert_scope(webhook)
        # Its secret goes once the delete commits (the operation's lock and
        # in-use check share its transaction).
        self.writes.delete(webhook)

    # ── helpers ────────────────────────────────────────────────────────

    @staticmethod
    def _target_json(target: WebhookTarget) -> str:
        """What the vault holds for a webhook: its whole target."""
        return json.dumps(target_fields(target), sort_keys=True)

    def _build(self, *, user_id: str, data: WebhookInput) -> tuple[Webhook, WebhookTarget]:
        target = self.resolve_target(data, None)
        self._refuse_taken_name(data.name, keep=None)
        webhook = Webhook(user_id=user_id, account_id=self.account_id, name=data.name, shown=shown_of(target))
        return webhook, target

    def _build_update(
        self, webhook: Webhook, data: WebhookInput
    ) -> tuple[Webhook, WebhookTarget, WebhookTarget | None]:
        self._assert_scope(webhook)
        prior = self.target_of(webhook)
        target = self.resolve_target(data, prior)
        self._refuse_taken_name(data.name, keep=str(webhook.id))
        webhook.name = data.name
        webhook.shown = shown_of(target)
        return webhook, target, prior

    @staticmethod
    def _name_taken(name: str) -> WebhookRefused:
        return WebhookRefused(f"another webhook is named {name}", _NAME)

    def _refuse_taken_name(self, name: str, *, keep: str | None) -> None:
        taken = Webhook.objects.filter(account_id=self.account_id, name=name)
        if keep is not None:
            taken = taken.exclude(id=keep)
        if taken.exists():
            raise self._name_taken(name)

    def _assert_scope(self, webhook: Webhook) -> None:
        if webhook.account_id != self.account_id:
            raise ValueError(f"webhook {webhook.id} is not in account {self.account_id}")
