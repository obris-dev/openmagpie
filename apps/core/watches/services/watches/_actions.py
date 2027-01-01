"""WatchActionService: account-scoped CRUD on the action chain of a path.

Owns a path's `WatchAction` rows: the ordered chain read, whole-chain replace
(watch create/update), and per-action mutations (add at a rank, edit, remove +
renumber, and move, `_chain_move.py`).

Rank is dense (0..N-1, contiguous) within a path, unique `(account_id,
path_id, rank)`. Concurrent chain mutations on one path are serialized by
`path_chain_lock(path_id)` (cache-backed, the same primitive as
`feed_set_lock`) ; the path is the right grain since rank uniqueness is
per-path, and locking the path (not its rows) also covers the
add-first-action race a row lock would miss. The loser of the race gets
`ConcurrentChainError` -> 409. At ~2-10 actions/path the renumber is free.
"""

import builtins
from collections.abc import Iterable
from typing import Any

from django.db import transaction
from django.db.models import Count, QuerySet
from django.utils import timezone

from common.locks import path_chain_lock
from openmagpie_schema.watch import PATH_MAX_ACTIONS, WatchActionInput
from openmagpie_schema.watch_actions import DeliveryConfigBase, WatchActionConfigBase
from watches.models import WatchAction, WatchActionDigestWindow, WatchPath
from watches.policy import PolicyError, enforce_kind_unchanged
from watches.registry import known_kinds, load_config, merge_config

from ._chain_errors import ChainFullError, ConcurrentChainError
from ._chain_inputs import resolve_prior
from ._chain_move import ChainMoveMixin
from ._chain_place import StepLookupMixin
from ._resources import ResourcesMixin
from ._save_prep import SavePrepMixin
from ._step_checks import check_new_step, check_step_edit
from ._step_input_checks import ChainStep, chain_steps, problem, refuse_removal


class WatchActionGlobal:
    """Static methods only. Span all accounts. Telemetry only."""

    @staticmethod
    def count_by_kind() -> dict[str, int]:
        """{action kind: count} across all accounts (telemetry gauge)."""
        rows = WatchAction.objects.values("kind").annotate(n=Count("id"))
        return {row["kind"]: row["n"] for row in rows}


class WatchActionService(SavePrepMixin, ResourcesMixin, StepLookupMixin, ChainMoveMixin):
    """Account-scoped service for a path's WatchAction chain."""

    Global = WatchActionGlobal

    def __init__(self, *, account_id: str) -> None:
        if not account_id:
            raise ValueError("WatchActionService requires account_id")
        self.account_id = account_id

    # ── Reads ──────────────────────────────────────────────────────────

    def chain_for_path(self, path_id: str, /) -> QuerySet[WatchAction]:
        """The path's actions in rank order (the chain), as a query: its rows, its ids, or a count."""
        return WatchAction.objects.filter(account_id=self.account_id, path_id=path_id).order_by("rank")

    def list_for_path(self, path_id: str, /) -> builtins.list[WatchAction]:
        """The path's actions, dense rank order (the chain)."""
        return builtins.list(self.chain_for_path(path_id))

    def in_watch(self, watch_id: str, action_ids: Iterable[str], /) -> dict[str, WatchAction]:
        """Those of `action_ids` that are steps of `watch_id`, on any of its paths, by id: one query."""
        paths = WatchPath.objects.filter(account_id=self.account_id, watch_id=watch_id).values("id")
        rows = WatchAction.objects.filter(account_id=self.account_id, id__in=action_ids, path_id__in=paths)
        return {str(row.id): row for row in rows}

    def get(self, action_id: str, /) -> WatchAction:
        """Raises WatchAction.DoesNotExist if missing / other-account."""
        return WatchAction.objects.get(id=action_id, account_id=self.account_id)

    def next_in_chain(self, action: WatchAction, /) -> WatchAction | None:
        """The next action down the same path (smallest rank STRICTLY GREATER), or
        None at the chain tail. The drain calls this to advance after a SUCCEEDED
        run."""
        return self._adjacent(action, forward=True)

    def prev_in_chain(self, action: WatchAction, /) -> WatchAction | None:
        """The previous action up the same path (largest rank STRICTLY LESS), or None
        at the chain head. The backfill resolves it to find the step whose SUCCEEDED
        passes seed a re-run of `action`."""
        return self._adjacent(action, forward=False)

    def _adjacent(self, action: WatchAction, /, *, forward: bool) -> WatchAction | None:
        """The chain neighbor of `action` on its path: the next-greater rank
        (`forward`) or the next-smaller. Strictly-greater/less (not `rank +/- 1`) so a
        sparse-rank chain (the planned gap/rebalance) traverses correctly, not
        dead-ends on a gap; rides `(account, path, rank)` as a range seek. From
        the step's place now, not the row's in memory: a run's step read before
        a slow judge may have moved since, and its posts go on along the chain
        as it stands (gone meanwhile, the place it had)."""
        current = self.chain_for_path(str(action.path_id)).filter(pk=action.pk).values_list("rank", flat=True).first()
        rank = action.rank if current is None else current
        rank_filter = {"rank__gt": rank} if forward else {"rank__lt": rank}
        chain = self.chain_for_path(str(action.path_id)).filter(**rank_filter)
        return chain.order_by("rank" if forward else "-rank").first()

    # ── Writes ─────────────────────────────────────────────────────────

    def replace_chain(self, *, path_id: str, actions: builtins.list[WatchActionInput]) -> builtins.list[WatchAction]:
        """Reconcile a path's chain to `actions` (list order = rank 0..N-1).
        Used by watch create/update ; an empty `actions` clears the chain.
        Each input's `config` is re-validated (shape + policy) so the
        persisted blob is normalized ; `kind` is the spec's discriminator.

        UPSERT BY ID, not delete-and-recreate. Each spec carries an optional
        `id`: a spec WITH a known id updates that existing row IN PLACE, so
        the action's id and its `WatchActionRun` audit history survive an
        edit, and its masked secret restores from THAT same row (matched by
        id, never by list position). A spec with no id is a brand-new action
        (server mints the id). An existing row absent from `actions` is
        deleted. Ranks are renumbered densely by submitted order, so a
        reorder just rewrites `rank` ; nothing is destroyed.

        A reorder can't mis-restore a secret (none is paired by position); a
        step's kind is fixed once it exists (`enforce_kind_unchanged`).

        Takes `path_chain_lock` (like `add`/`remove`) so concurrent chain
        mutators on the path serialize, then one transaction; the snapshot of
        existing rows is read INSIDE both. Raises `ConcurrentChainError` on
        contention, or `PolicyError` (-> 400) on an unknown id, a changed
        kind, an unrestorable masked secret, or a resource gone or a new
        model its connection doesn't list (`StepInputError`, under its step)."""
        with path_chain_lock(path_id) as acquired:
            if not acquired:
                raise ConcurrentChainError()
            with transaction.atomic():
                return self.replace_chain_locked(path_id=path_id, actions=actions)

    def replace_chain_locked(
        self, *, path_id: str, actions: builtins.list[WatchActionInput]
    ) -> builtins.list[WatchAction]:
        """`replace_chain`'s body, for a caller already holding the path's
        chain lock and inside its own transaction (a whole-watch edit, so its
        name, feeds and chain commit or roll back together), or one whose
        path nobody else can see yet (a create). Raises `RuntimeError` outside a
        transaction: its deletes, writes and two-pass renumber would commit one
        at a time, so a refusal partway would leave half a chain."""
        if not transaction.get_connection().in_atomic_block:
            raise RuntimeError("replace_chain_locked runs inside the caller's transaction")
        if len(actions) > PATH_MAX_ACTIONS:
            raise ChainFullError()
        existing = {str(a.id): a for a in self.list_for_path(path_id)}
        ordered: builtins.list[WatchAction] = []  # final chain order (updated + new)
        steps: builtins.list[ChainStep] = []  # the same, for the input-map check
        updated: builtins.list[WatchAction] = []
        created: builtins.list[WatchAction] = []
        kept_ids: set[str] = set()
        windows_to_clear: builtins.list[str] = []  # edited away from digest
        temp_rank = len(existing) + 1  # park new rows past any existing rank
        choices: builtins.list[tuple[WatchActionConfigBase, dict[str, Any] | None]] = []  # for the model check
        for spec in actions:
            sid = (spec.id or "").strip()
            prior_row = resolve_prior(sid, existing, kept_ids)
            if prior_row is not None:
                enforce_kind_unchanged(str(prior_row.id), str(prior_row.kind), spec.kind)
            # The prior row is the only thing a masked secret can restore
            # from; merge_config refuses one on a new action.
            merged = merge_config(
                spec.kind,
                spec.config.model_dump(mode="json"),
                load_config(prior_row) if prior_row else None,
            )
            steps.append(ChainStep(id=str(prior_row.id) if prior_row else None, kind=spec.kind, config=merged))
            choices.append((merged, prior_row.config if prior_row else None))  # read before apply_config replaces it
            is_digest = isinstance(merged, DeliveryConfigBase) and merged.is_digest()
            if prior_row is not None:
                kept_ids.add(str(prior_row.id))
                self.apply_config(prior_row, merged)
                updated.append(prior_row)
                ordered.append(prior_row)
                # An existing row edited away from digest must lose its
                # window or its now-instant runs strand (see
                # _clear_digest_windows). New rows have no window yet.
                if not is_digest:
                    windows_to_clear.append(str(prior_row.id))
            else:
                row = WatchAction(account_id=self.account_id, path_id=path_id, kind=spec.kind, rank=temp_rank)
                self.apply_config(row, merged)
                temp_rank += 1
                created.append(row)
                ordered.append(row)
        self.assert_chain_models(choices)
        if (found := problem(steps)) is not None:
            raise found
        removed_ids = [sid for sid in existing if sid not in kept_ids]
        # Refuse a full-replace that would delete an action the client was never
        # shown. watch_view omits a row whose stored kind isn't a known kind
        # (unrenderable: a removed kind / manual corruption), so an edit seeded from
        # that censored detail lacks its id; this delete would then silently drop it
        # AND its run history. Reject rather than lose it (the server has the true set).
        kinds = known_kinds()  # read once; the registry is fixed for the request
        hidden = [sid for sid in removed_ids if str(existing[sid].kind) not in kinds]
        if hidden:
            raise PolicyError(
                f"actions {hidden} have an unreadable kind and aren't shown to the client; "
                "resolve them (migrate or remove) before replacing this watch's action chain"
            )
        self.lock_chain_resources(ordered)
        if removed_ids:
            WatchAction.objects.filter(account_id=self.account_id, id__in=removed_ids).delete()
        # Removed actions + edits leaving digest both shed their windows.
        self._clear_digest_windows(removed_ids + windows_to_clear)
        if updated:
            # updated_at set by _renumber
            WatchAction.objects.bulk_update(updated, ["config", *WatchAction.RESOURCE_FIELDS])
        if created:
            WatchAction.objects.bulk_create(created)
        if ordered:
            self._renumber(ordered)
        return self.list_for_path(path_id)

    def _clear_digest_windows(self, action_ids: builtins.list[str]) -> None:
        """Delete these actions' digest-window rows, whenever an action is
        removed or its config moves AWAY from digest: claim_due skips a run
        whose action HAS a window row (whatever its close_at), so one left
        behind strands the now-instant runs PENDING. Idempotent (instant
        actions have none); mirrors WatchService.delete. Call inside the
        mutator's transaction."""
        if action_ids:
            WatchActionDigestWindow.objects.filter(account_id=self.account_id, action_id__in=action_ids).delete()

    def add(
        self, *, path_id: str, action: WatchActionInput, rank: int | None = None, dry_run: bool = False
    ) -> WatchAction:
        """Insert one action into the chain, readied by its kind first (`prepared`).
        `rank=None` appends; an explicit rank inserts there, shifting later actions
        up, renumbered dense. Returns the created row. Raises `ConcurrentChainError`
        if another chain mutation holds the path lock. When `dry_run`, validate +
        build the would-be row in memory (at its would-be rank) and return it
        WITHOUT a lock, save, or renumber."""
        [action] = self.prepared([action])
        config = merge_config(action.kind, action.config.model_dump(mode="json"), None)
        row = WatchAction(account_id=self.account_id, path_id=path_id, kind=action.kind)
        resource = self.apply_config(row, config)
        self.assert_llm([row])
        self.assert_model_served(config, None)
        if dry_run:
            self.assert_resources([resource])
            # The would-be row, built here (no lock/save) so the preview shares
            # watch_action_wire with the whole-watch dry run (redaction + summary).
            row.rank = check_new_step(self.list_for_path(path_id), action.kind, config, rank)
            return row
        with path_chain_lock(path_id) as acquired:
            if not acquired:
                raise ConcurrentChainError()
            with transaction.atomic():
                self.lock_step_resources([row])
                chain = self.list_for_path(path_id)
                insert_at = check_new_step(chain, action.kind, config, rank)
                # Save the new row at a temporary rank past the end so it
                # can't collide with an existing rank; _renumber then
                # assigns every row its final dense rank.
                row.rank = len(chain) + 1
                row.save(force_insert=True)
                chain.insert(insert_at, row)
                self._renumber(chain)
        return row

    def set_config(self, action: WatchAction, /, *, spec: WatchActionInput, dry_run: bool = False) -> WatchAction:
        """Replace one action's config in place (same rank, same row). `action` is
        the existing row; `spec` is the new desired state, readied by its kind
        (`prepared`, with the row's id, so its hook reads what it has saved).

        The new config is re-validated (shape + merge + policy), normalized; its
        `kind` must match the action's (fixed once it exists: `PolicyError`, see
        `enforce_kind_unchanged`). The prior config goes to `merge_preserving`, so
        a redacted secret left masked is carried forward.

        It takes the chain lock (raising `ConcurrentChainError`), as add, remove
        and move do: its input-map check (`check_edit`) judges the chain's
        order, so a move can't slip between the check and the write. The row
        write + window cleanup share one transaction, so an edit AWAY from
        digest can't strand runs behind a lingering window (claim_due skips a
        run while its action has one); an edit INTO digest leaves any alone.

        When `dry_run`, apply it in memory and return the row WITHOUT saving."""
        if str(action.account_id) != self.account_id:
            raise ValueError(f"action account_id mismatch: {action.account_id!r} not in scope {self.account_id!r}")
        [spec] = self.prepared([spec.model_copy(update={"id": str(action.id)})])
        path_id = str(action.path_id)
        if dry_run:  # validated + merged in memory; persist nothing, touch no window, take no lock
            edited = check_step_edit(self.list_for_path(path_id), action, spec)
            self.assert_model_served(edited, action.config)  # against the saved choice, before it's replaced
            self.apply_config(action, edited)
            self.assert_llm([action])
            self.assert_resources([action.resource])
            return action
        with path_chain_lock(path_id) as acquired:
            if not acquired:
                raise ConcurrentChainError()
            merged = check_step_edit(self.list_for_path(path_id), action, spec)
            self.assert_model_served(merged, action.config)
            self.apply_config(action, merged)
            self.assert_llm([action])
            is_digest = isinstance(merged, DeliveryConfigBase) and merged.is_digest()
            with transaction.atomic():
                self.lock_step_resources([action])
                action.save(update_fields=["config", *WatchAction.RESOURCE_FIELDS, "updated_at"])
                if not is_digest:
                    self._clear_digest_windows([str(action.id)])
        return action

    def remove(self, action: WatchAction, /) -> None:
        """Delete one action and close the rank gap on its path. Drops the
        removed action's digest window (if any). Raises `ConcurrentChainError`
        if another chain mutation holds the lock, `StepInUseError` while another
        step takes its outputs."""
        if str(action.account_id) != self.account_id:
            raise ValueError(f"action account_id mismatch: {action.account_id!r} not in scope {self.account_id!r}")
        path_id = str(action.path_id)
        action_id = str(action.id)  # capture before delete() nulls it in memory
        with path_chain_lock(path_id) as acquired:
            if not acquired:
                raise ConcurrentChainError()
            chain = self.list_for_path(path_id)
            refuse_removal(action_id, chain_steps(chain))
            with transaction.atomic():
                action.delete()
                self._clear_digest_windows([action_id])
                self._renumber([row for row in chain if str(row.id) != action_id])

    def _renumber(self, ordered: builtins.list[WatchAction]) -> None:
        """Assign dense ranks 0..N-1 in list order (all rows already saved).

        Two-phase to dodge the unique `(path_id, rank)` constraint: offset
        past the max LIVE rank, then write finals. The offset is
        `max(rank)+1`, NOT `len(ordered)`: replace_chain parks new rows
        above the survivor count, and SQLite checks the constraint per-row
        mid-`UPDATE`, so a count-based offset can collide with a parked
        rank. `updated_at` is set by hand on the final pass (bulk_update
        skips `auto_now`); the offset pass writes `rank` only."""
        now = timezone.now()
        offset = max((row.rank for row in ordered), default=0) + 1
        for i, row in enumerate(ordered):
            row.rank = i + offset
        WatchAction.objects.bulk_update(ordered, ["rank"])
        for i, row in enumerate(ordered):
            row.rank = i
            row.updated_at = now
        WatchAction.objects.bulk_update(ordered, ["rank", "updated_at"])
