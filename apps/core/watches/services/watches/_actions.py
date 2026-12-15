"""WatchActionService: account-scoped CRUD on the action chain of a path.

Owns everything about a path's `WatchAction` rows: the ordered chain
read, whole-chain replace (used by watch create/update), and the
per-action sub-router mutations (add at a rank, remove + renumber).

Rank is dense (0..N-1, contiguous) within a path, unique `(account_id,
path_id, rank)`. Concurrent chain mutations on one path are serialized by
`path_chain_lock(path_id)` (cache-backed, the same primitive as
`feed_set_lock`) ; the path is the right grain since rank uniqueness is
per-path, and locking the path (not its rows) also covers the
add-first-action race a row lock would miss. The loser of the race gets
`ConcurrentChainError` -> 409. At ~2-10 actions/path the renumber is free.
"""

import builtins
from functools import cached_property

from django.db import transaction
from django.db.models import Count, QuerySet
from django.utils import timezone

from common.locks import path_chain_lock
from openmagpie_schema.watch import PATH_MAX_ACTIONS, WatchActionInput
from openmagpie_schema.watch_actions import DeliveryConfigBase, WatchActionConfigBase
from watches.models import WatchAction, WatchActionDigestWindow
from watches.policy import PolicyError, enforce_kind_unchanged
from watches.registry import load_config, merge_config, validate_config

from ..delivery_values import ChainStep, DeliveryValuesService
from ._chain_errors import ChainFullError, ConcurrentChainError
from ._chain_replace import ChainReplaceMixin


class WatchActionGlobal:
    """Static methods only. Span all accounts. Telemetry only."""

    @staticmethod
    def count_by_kind() -> dict[str, int]:
        """{action kind: count} across all accounts (telemetry gauge)."""
        rows = WatchAction.objects.values("kind").annotate(n=Count("id"))
        return {row["kind"]: row["n"] for row in rows}


class WatchActionService(ChainReplaceMixin):
    """Account-scoped service for a path's WatchAction chain."""

    Global = WatchActionGlobal

    def __init__(self, *, account_id: str) -> None:
        if not account_id:
            raise ValueError("WatchActionService requires account_id")
        self.account_id = account_id

    @cached_property
    def delivery_values(self) -> DeliveryValuesService:
        """The value-map checks every chain change runs."""
        return DeliveryValuesService(account_id=self.account_id)

    # ── Reads ──────────────────────────────────────────────────────────

    def chain_for_path(self, path_id: str, /) -> QuerySet[WatchAction]:
        """The path's actions in rank order (the chain), as a query: its rows, its ids, or a count."""
        return WatchAction.objects.filter(account_id=self.account_id, path_id=path_id).order_by("rank")

    def list_for_path(self, path_id: str, /) -> builtins.list[WatchAction]:
        """The path's actions, dense rank order (the chain)."""
        return builtins.list(self.chain_for_path(path_id))

    def count_for_path(self, path_id: str, /) -> int:
        """How many actions the chain has: a COUNT, no rows (a dry-run add places its rank)."""
        return self.chain_for_path(path_id).count()

    def assert_room(self, path_id: str, /) -> int:
        """The chain's length, or `ChainFullError` when it can't take another step: the
        unlocked preflight a dry run or a side-effecting caller runs first (`add` checks again in the lock)."""
        if (count := self.count_for_path(path_id)) >= PATH_MAX_ACTIONS:
            raise ChainFullError()
        return count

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
        dead-ends on a gap; rides `(account, path, rank)` as a range seek."""
        rank_filter = {"rank__gt": action.rank} if forward else {"rank__lt": action.rank}
        chain = self.chain_for_path(str(action.path_id)).filter(**rank_filter)
        return chain.order_by("rank" if forward else "-rank").first()

    # ── Writes ─────────────────────────────────────────────────────────

    def _clear_digest_windows(self, action_ids: builtins.list[str]) -> None:
        """Delete the digest-window rows for these actions. MUST be called
        whenever an action is removed or its config moves AWAY from digest:
        claim_due excludes a run purely by its action HAVING a window row
        (ignoring close_at), so a lingering row strands the action's
        now-instant runs PENDING forever (the flush stops surfacing them once
        a close clears close_at). Idempotent — a no-op when no row exists
        (instant actions never have one). Mirrors WatchService.delete's
        window cleanup. Call inside the mutator's transaction."""
        if action_ids:
            WatchActionDigestWindow.objects.filter(account_id=self.account_id, action_id__in=action_ids).delete()

    def add(
        self, *, path_id: str, action: WatchActionInput, rank: int | None = None, dry_run: bool = False
    ) -> WatchAction:
        """Insert one action into the chain. `rank=None` appends ; an
        explicit rank inserts there, shifting later actions up. Renumbers
        to keep the chain dense. Returns the created row. Raises
        `ConcurrentChainError` if another chain mutation holds the path lock.
        When `dry_run`, validate + build the would-be row in memory (at its
        would-be rank) and return it WITHOUT a lock, save, or renumber -
        nothing is persisted."""
        config = validate_config(action.kind, action.config.model_dump(mode="json"))
        if dry_run:
            # Build the would-be row in the service (no lock/save) so a
            # single-action preview reuses the watch_action_mutation serializer
            # for redaction + summary. The whole-watch dry-run reaches the same
            # serialization via watch_action_input_wire (serializer layer); both
            # share watch_action_wire, so neither path duplicates the preview.
            chain_len = self.assert_room(path_id)
            insert_at = chain_len if rank is None else max(0, min(rank, chain_len))
            self._check_step_values(self.list_for_path(path_id), action.kind, config, insert_at)
            return WatchAction(
                account_id=self.account_id,
                path_id=path_id,
                kind=action.kind,
                config=config.model_dump(mode="json"),
                rank=insert_at,
            )
        with path_chain_lock(path_id) as acquired:
            if not acquired:
                raise ConcurrentChainError()
            with transaction.atomic():
                chain = self.list_for_path(path_id)
                if len(chain) >= PATH_MAX_ACTIONS:
                    raise ChainFullError()
                insert_at = len(chain) if rank is None else max(0, min(rank, len(chain)))
                self._check_step_values(chain, action.kind, config, insert_at)
                # Save the new row at a temporary rank past the end so it
                # can't collide with an existing rank; _renumber then
                # assigns every row its final dense rank.
                created = WatchAction.objects.create(
                    account_id=self.account_id,
                    path_id=path_id,
                    kind=action.kind,
                    config=config.model_dump(mode="json"),
                    rank=len(chain) + 1,
                )
                chain.insert(insert_at, created)
                self._renumber(chain)
        return created

    def set_config(self, action: WatchAction, /, *, spec: WatchActionInput, dry_run: bool = False) -> WatchAction:
        """Replace one action's config in place (same rank, same row). `action` is
        the existing row ; `spec` is the new desired state.

        The new config is re-validated (shape + merge + policy) so the persisted
        blob is normalized ; `kind` is the spec's top-level discriminator and must
        match the action's (a step's kind is fixed once it exists; raises
        `PolicyError` otherwise, see `enforce_kind_unchanged`). The prior config is
        fed to `merge_preserving` so edit-round-trip state (a redacted secret
        the operator left masked) is carried forward.

        Takes the chain lock (raises `ConcurrentChainError`): the edit is checked
        against the rest of the chain (`_check_edit`: a value it maps that no step
        offers, or a field it drops that another step maps), so a step added
        meanwhile can't slip past. Rank is untouched (a digest is allowed at any
        position, head included). The row write +
        window cleanup share one transaction so an edit AWAY from digest can't
        half-apply (config instant but window lingering = stranded runs, since
        claim_due excludes a run while its action has a window). An edit INTO digest
        just leaves any existing window alone; the trigger or the advance opens one
        when the next item arrives.

        When `dry_run`, apply the validated + merged config in memory and return the
        row WITHOUT saving or clearing windows - nothing is persisted."""
        if str(action.account_id) != self.account_id:
            raise ValueError(f"action account_id mismatch: {action.account_id!r} not in scope {self.account_id!r}")
        enforce_kind_unchanged(str(action.id), str(action.kind), spec.kind)
        merged = merge_config(spec.kind, spec.config.model_dump(mode="json"), load_config(action))
        if dry_run:  # validated + merged in memory; persist nothing, touch no window
            self._check_edit(action, merged)
            action.config = merged.model_dump(mode="json")
            return action
        is_digest = isinstance(merged, DeliveryConfigBase) and merged.is_digest()
        # Its values, or the fields it offers, against the rest of the chain:
        # under the chain lock, so a step added meanwhile can't map a field
        # this edit drops.
        with path_chain_lock(str(action.path_id)) as acquired:
            if not acquired:
                raise ConcurrentChainError()
            self._check_edit(action, merged)
            action.config = merged.model_dump(mode="json")
            with transaction.atomic():
                action.save(update_fields=["config", "updated_at"])
                if not is_digest:
                    self._clear_digest_windows([str(action.id)])
        return action

    def _check_edit(self, action: WatchAction, merged: WatchActionConfigBase, /) -> None:
        """Refuse an edit that maps a value no step offers, or drops a field
        another step maps: a StepValueError, at this step's own value when it
        is the one mapping it, else naming the step that does."""
        chain = self.delivery_values.chain_steps(self.list_for_path(str(action.path_id)))
        index = next(i for i, step in enumerate(chain) if step.id == str(action.id))
        chain[index] = ChainStep(id=str(action.id), kind=str(action.kind), config=merged)
        problem = self.delivery_values.problem(chain)
        if problem is None:
            return
        users = self.delivery_values.users_of(str(action.id), chain)
        if problem.index == index or not users:
            raise problem
        raise PolicyError(f"{', '.join(users)} sends a field this edit removes; change it first")

    def _check_step_values(
        self, rows: builtins.list[WatchAction], kind: str, config: WatchActionConfigBase, insert_at: int
    ) -> None:
        """Refuse a new step (`config`, going in at `insert_at`) that maps a
        value no step of the chain offers."""
        chain = self.delivery_values.chain_steps(rows)
        chain.insert(insert_at, ChainStep(id=None, kind=kind, config=config))
        if (problem := self.delivery_values.problem(chain)) is not None:
            raise problem

    def remove(self, action: WatchAction, /) -> None:
        """Delete one action and close the rank gap on its path. Drops the
        removed action's digest window (if any). Raises `ConcurrentChainError`
        if another chain mutation holds the lock, and `StepInUseError` while
        another step maps a value from it."""
        if str(action.account_id) != self.account_id:
            raise ValueError(f"action account_id mismatch: {action.account_id!r} not in scope {self.account_id!r}")
        path_id = str(action.path_id)
        action_id = str(action.id)  # capture before delete() nulls it in memory
        with path_chain_lock(path_id) as acquired:
            if not acquired:
                raise ConcurrentChainError()
            # The chain before the delete: refused while another step maps a
            # value from it, and what's left renumbered (no second read).
            chain = self.list_for_path(path_id)
            self.delivery_values.refuse_removal(action_id, self.delivery_values.chain_steps(chain))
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
