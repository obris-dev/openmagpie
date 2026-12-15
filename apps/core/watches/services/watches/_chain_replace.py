"""Whole-chain replace (watch create / update): `ChainReplaceMixin`, mixed
into `WatchActionService`. Split from `_actions.py` to keep it under the
length cap; it uses the service's reads and writes (`list_for_path`,
`_clear_digest_windows`, `_renumber`)."""

from __future__ import annotations

import builtins
from typing import TYPE_CHECKING

from django.db import transaction

from common.locks import path_chain_lock
from openmagpie_schema.watch import PATH_MAX_ACTIONS, WatchActionInput
from openmagpie_schema.watch_actions import DeliveryConfigBase
from watches.models import WatchAction
from watches.policy import PolicyError, enforce_kind_unchanged
from watches.registry import known_kinds, load_config, merge_config

from ..delivery_values import ChainStep, DeliveryValuesService
from ._chain_errors import ChainFullError, ConcurrentChainError
from ._chain_inputs import resolve_prior, submitted_has_masked_secret


class ChainReplaceMixin:
    """`replace_chain`, for `WatchActionService`."""

    account_id: str

    if TYPE_CHECKING:  # the service's own, which this uses

        def list_for_path(self, path_id: str, /) -> builtins.list[WatchAction]: ...
        def _clear_digest_windows(self, action_ids: builtins.list[str]) -> None: ...
        def _renumber(self, ordered: builtins.list[WatchAction]) -> None: ...
        @property
        def delivery_values(self) -> DeliveryValuesService: ...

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

        Identity-by-id is what makes a reorder safe: there is no
        position-pairing to mis-restore a secret across endpoints (the old
        index heuristic's auth-token-leak edge is gone by construction). The
        only masked-secret refusal left is the one that's genuinely
        unrestorable: a masked secret on a brand-new action. A step's kind
        is fixed once it exists (`enforce_kind_unchanged`), so its history is of one kind.

        Takes `path_chain_lock` (like `add`/`remove`) so concurrent chain
        mutators on the path serialize ; the snapshot of existing rows is
        read INSIDE the lock. Self-locking because the lock is chain state,
        not watch state. Raises `ConcurrentChainError` on contention, or
        `PolicyError` (-> 400) on an unknown id, a changed kind, an
        unrestorable masked secret, or a value mapped from no step of the
        chain (`StepValueError`, a removed step's included)."""
        with path_chain_lock(path_id) as acquired:
            if not acquired:
                raise ConcurrentChainError()
            if len(actions) > PATH_MAX_ACTIONS:
                raise ChainFullError()
            existing = {str(a.id): a for a in self.list_for_path(path_id)}
            ordered: builtins.list[WatchAction] = []  # final chain order (updated + new)
            steps: builtins.list[ChainStep] = []  # the same, as the step-value check sees it
            updated: builtins.list[WatchAction] = []
            created: builtins.list[WatchAction] = []
            kept_ids: set[str] = set()
            windows_to_clear: builtins.list[str] = []  # edited away from digest
            temp_rank = len(existing) + 1  # park new rows past any existing rank
            for spec in actions:
                sid = (spec.id or "").strip()
                prior_row = resolve_prior(sid, existing, kept_ids)
                if prior_row is not None:
                    enforce_kind_unchanged(str(prior_row.id), str(prior_row.kind), spec.kind)
                # The prior row is the only thing a masked secret can restore
                # from. Without one (a new action), a masked secret is
                # unrestorable -> refuse, don't persist ***.
                if prior_row is None and submitted_has_masked_secret(spec):
                    raise PolicyError(
                        f"{spec.kind!r} action has a masked secret (***) but no prior to restore it "
                        f"from (a new action); provide the real value"
                    )
                merged = merge_config(
                    spec.kind,
                    spec.config.model_dump(mode="json"),
                    load_config(prior_row) if prior_row else None,
                )
                blob = merged.model_dump(mode="json")
                is_digest = isinstance(merged, DeliveryConfigBase) and merged.is_digest()
                # A new step has no id the client could have mapped from.
                steps.append(ChainStep(id=str(prior_row.id) if prior_row else None, kind=spec.kind, config=merged))
                if prior_row is not None:
                    kept_ids.add(str(prior_row.id))
                    prior_row.config = blob
                    updated.append(prior_row)
                    ordered.append(prior_row)
                    # An existing row edited away from digest must lose its
                    # window or its now-instant runs strand (see
                    # _clear_digest_windows). New rows have no window yet.
                    if not is_digest:
                        windows_to_clear.append(str(prior_row.id))
                else:
                    row = WatchAction(
                        account_id=self.account_id, path_id=path_id, kind=spec.kind, config=blob, rank=temp_rank
                    )
                    temp_rank += 1
                    created.append(row)
                    ordered.append(row)
            if (problem := self.delivery_values.problem(steps)) is not None:
                raise problem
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
            with transaction.atomic():
                if removed_ids:
                    WatchAction.objects.filter(account_id=self.account_id, id__in=removed_ids).delete()
                # Removed actions + edits leaving digest both shed their windows.
                self._clear_digest_windows(removed_ids + windows_to_clear)
                if updated:
                    WatchAction.objects.bulk_update(updated, ["config"])  # updated_at set by _renumber
                if created:
                    WatchAction.objects.bulk_create(created)
                if ordered:
                    self._renumber(ordered)
        return self.list_for_path(path_id)
