"""An account's saved webhooks: list, read, create, edit, delete. The one
place `Webhook` rows are read or written. A write is checked as a step's
target is (`WebhookTarget`): its shape on input, a masked secret kept only
from the saved one (`target_restored`), and the URL's write-time check
(`delivery_url_refusal`)."""

from __future__ import annotations

import builtins
import logging
from collections.abc import Iterable
from typing import Any

from django.db import IntegrityError, transaction
from pydantic import TypeAdapter, ValidationError

from common.delivery_policy import delivery_url_refusal
from openmagpie_schema.watch_actions import WebhookAuth, WebhookTarget
from openmagpie_schema.watch_actions._secrets import REDACTED, SecretNotKeptError, looks_redacted_url
from openmagpie_schema.watch_enums import WebhookMethod
from openmagpie_schema.webhooks import WebhookInput

from ..models import Webhook

logger = logging.getLogger("webhooks")

_URL = "url"
_NAME = "name"
_AUTH = TypeAdapter(WebhookAuth)

# A saved webhook's optional fields (method, headers, auth; any added later
# too): an edit that leaves one out keeps the saved value, so a file without
# `auth`, or a client that doesn't know a newer field, never clears it.
KEPT_WHEN_OMITTED = tuple(name for name, field in WebhookTarget.model_fields.items() if not field.is_required())


class WebhookRefused(ValueError):
    """A saved webhook write that can't be taken, naming the `field` it's
    about (`name`, `url`, `auth.bearer.token`, `headers.X-Team`), so the 400
    puts it under that field."""

    def __init__(self, message: str, field: str) -> None:
        super().__init__(message)
        self.field = field


def target_fields(target: WebhookTarget) -> dict[str, Any]:
    """`target`'s own fields as stored (secrets as typed): what a row keeps."""
    return target.model_dump(mode="json", include=set(WebhookTarget.model_fields))


def _or_default(read: Any, default: Any) -> Any:
    """`read()`, or `default` when the stored value doesn't parse."""
    try:
        return read()
    except (ValueError, ValidationError):
        return default


class WebhookService:
    """Saved webhooks of one account."""

    def __init__(self, *, account_id: str) -> None:
        if not account_id:
            raise ValueError("WebhookService needs an account_id")
        self.account_id = account_id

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

    @staticmethod
    def sendable_target(webhook: Webhook) -> WebhookTarget:
        """The saved target checked in full, as a send needs it (unlike
        `target_of`, which reads any row): raises pydantic's
        `ValidationError` for one today's checks refuse."""
        return WebhookTarget.model_validate(webhook.target)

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

    @staticmethod
    def target_of(webhook: Webhook) -> WebhookTarget:
        """The saved target, typed. Never raises: a row today's checks refuse
        (saved before a check got stricter) still reads, as stored, so one
        such row can't fail the list or its own edit; each part that doesn't
        parse at all reads as its default (an auth that doesn't is none, and
        is entered again). A send reads it through `sendable_target`
        instead, which checks it in full."""
        try:
            return WebhookTarget.model_validate(webhook.target)
        except ValidationError:
            logger.warning("webhook %s: its saved target doesn't pass today's checks", webhook.id)
        raw = webhook.target if isinstance(webhook.target, dict) else {}
        headers = raw.get("headers")
        return WebhookTarget.model_construct(
            url=str(raw.get("url") or ""),
            method=_or_default(lambda: WebhookMethod(raw.get("method")), WebhookMethod.POST),
            headers={str(name): str(value) for name, value in headers.items()} if isinstance(headers, dict) else {},
            auth=_or_default(lambda: _AUTH.validate_python(raw["auth"]), None) if raw.get("auth") else None,
        )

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
            raise WebhookRefused(f"the URL can't be {REDACTED}: enter it", _URL)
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
        """A new webhook from `data`, unsaved (a dry run shows it as is)."""
        target = self.resolve_target(data, None)
        self._refuse_taken_name(data.name, keep=None)
        return Webhook(user_id=user_id, account_id=self.account_id, name=data.name, target=target_fields(target))

    def create(self, *, user_id: str, data: WebhookInput) -> Webhook:
        webhook = self.build(user_id=user_id, data=data)
        self._save(webhook)
        return webhook

    def build_update(self, webhook: Webhook, data: WebhookInput) -> Webhook:
        """`webhook` with `data` applied, unsaved: a secret sent back masked
        keeps the saved one."""
        self._assert_scope(webhook)
        target = self.resolve_target(data, self.target_of(webhook))
        self._refuse_taken_name(data.name, keep=str(webhook.id))
        webhook.name = data.name
        webhook.target = target_fields(target)
        return webhook

    def update(self, webhook: Webhook, data: WebhookInput, *, dry_run: bool) -> Webhook:
        webhook = self.build_update(webhook, data)
        if not dry_run:
            self._save(webhook)
        return webhook

    def delete(self, webhook: Webhook) -> None:
        """Delete the row, with no check. Deleting a webhook goes through
        `watches.operations.webhook_steps.WebhookDeleteOperation`, which locks
        it and refuses while a step sends to it (as a feed's delete goes
        through `FeedDeleteOperation`); called directly, a step still pointing
        at it would fail every send."""
        self._assert_scope(webhook)
        webhook.delete()

    # ── helpers ────────────────────────────────────────────────────────

    def _refuse_taken_name(self, name: str, *, keep: str | None) -> None:
        taken = Webhook.objects.filter(account_id=self.account_id, name=name)
        if keep is not None:
            taken = taken.exclude(id=keep)
        if taken.exists():
            raise WebhookRefused(f"another webhook is named {name}", _NAME)

    def _save(self, webhook: Webhook) -> None:
        """Saved; a name taken between the check and the save (the unique
        constraint) is the same refusal."""
        try:
            with transaction.atomic():
                webhook.save()
        except IntegrityError as exc:
            raise WebhookRefused(f"another webhook is named {webhook.name}", _NAME) from exc

    def _assert_scope(self, webhook: Webhook) -> None:
        if webhook.account_id != self.account_id:
            raise ValueError(f"webhook {webhook.id} is not in account {self.account_id}")
