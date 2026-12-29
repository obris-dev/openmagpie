"""`ResourceRowsMixin`: a resource's rows (what a watch step can point at: a
webhook, an OpenBower signal, an LLM connection), the account's, read and locked by id. One by
id, which of some ids are the account's, their names, and the two locks a
step's pointer at one needs (while a step is written, and for its delete):
the row-backed side of `watches`' `ResourceService`. A service sets `model`
and has its own `account_id`. `watches` is never imported here, so the owners
(`webhooks`, `integrations`) stay below it."""

from __future__ import annotations

from collections.abc import Iterable

from django.db import models


class ResourceRowsMixin[Row: models.Model]:
    """For a service bound to `account_id`, over `model`'s rows (each with
    `account_id` and `name`)."""

    model: type[Row]
    account_id: str

    def _rows(self) -> models.QuerySet[Row]:
        return self.model._default_manager.filter(account_id=self.account_id)

    def find_by_id(self, row_id: str) -> Row | None:
        """The account's row `row_id`, or None."""
        return self._rows().filter(id=row_id).first()

    def existing_ids(self, ids: Iterable[str], /) -> set[str]:
        """Of `ids`, the account's, in one query."""
        return {str(row_id) for row_id in self._rows().filter(id__in=set(ids)).values_list("id", flat=True)}

    def names(self, ids: Iterable[str], /) -> dict[str, str]:
        """Each one's name, by id, in one query (another account's, or gone,
        has no key). Unpaged: callers pass a chain's pointers, at most
        `PATH_MAX_ACTIONS`."""
        wanted = {row_id for row_id in ids if row_id}
        if not wanted:
            return {}
        return {str(row_id): name for row_id, name in self._rows().filter(id__in=wanted).values_list("id", "name")}

    def lock_for_delete(self, row_id: str, /) -> Row | None:
        """The row, locked for its delete (`FOR UPDATE`, which waits on a step
        write's `lock_existing`), or None when it's gone (a delete that got
        here first)."""
        return self._rows().select_for_update().filter(id=row_id).first()

    def lock_existing(self, ids: Iterable[str], /) -> set[str]:
        """Lock these while a step pointing at them is written (`FOR NO KEY
        UPDATE`) and return the ids still there, in a fixed order so two
        writers can't deadlock. A delete takes `FOR UPDATE` (`lock_for_delete`),
        so it either went first (the step write refuses) or waits and sees the
        step (the delete refuses, `ResourceDeleteOperation`).

        Stronger than the guard needs, on purpose: `FOR NO KEY UPDATE` also
        conflicts with itself and with an edit of the row, so step saves
        pointing at one row, and its edit in Settings, take turns for the
        length of each save's transaction (short: a chain write). `FOR KEY
        SHARE`, what Postgres's own foreign keys take, would block only the
        delete, but Django can't ask for it without raw SQL; worth it only if
        saves on one row ever queue noticeably."""
        wanted = sorted({row_id for row_id in ids if row_id})
        if not wanted:
            return set()
        rows = (
            self._rows()
            .select_for_update(no_key=True)
            .filter(id__in=wanted)
            .order_by("id")
            .values_list("id", flat=True)
        )
        return {str(row_id) for row_id in rows}
