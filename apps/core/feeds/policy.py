"""Server-side Feed-config POLICY (the Django/settings-coupled guards
that can't live in the pure shared `openmagpie-schema` package).

`enforce_policy` runs at the validation seams (serializer -> 400;
service). Idempotent; pure predicates.

Guards on the feed config:
  - retention_days in [1, 365] (0/negative would prune everything;
    unbounded would grow the item log forever).

Source guards, run on the sources a write ADDS (`validate_source_specs`):
  - the connector kind is registered (`enforce_connectors_registered`),
  - the server has the settings it needs (`enforce_connector_settings`),
  - its fetched URL is safe (`enforce_source_spec_safety`).

Per-source watermark guards (rows on a different model than the config):
  - `enforce_source_watermark` rejects a future `last_event_at` ; run by
    every operator-supplied write (create / set / seek). On create / set a
    new source's chosen start is checked first, per source and in the form's
    words, by `SourceSetMixin.check_starts`, so there it only runs as the
    row's backstop (`new_source_row`). The poll path's
    `advance_watermark` never runs it: it is a compare-and-set that only
    moves a mark to an item time the connector actually returned.
  - `default_and_enforce_source_watermark` fills a missing value with now,
    then runs the check ; the Source create / set paths only.
  - `enforce_seek_target` rejects a seek target in the future or older than
    the feed's retention window (`enforce_seek_floor`) ; the seek path, in
    words that name no field. A new source's chosen start gets the
    same floor (`seek_floor`) on a feed that has polled, in
    `SourceSetMixin.check_starts`, which also refuses one on a paused feed.

Raises `PolicyError` (ValueError); callers map it to a 400. The watermark
guards raise `SourceWatermarkError`, a subclass, so the HTTP layer can key
a rejected target at the field it was sent as (`to`, or a resume's
`resync_from`) and a
feed-level refusal at `detail` (a refused
start on create / set is keyed at `sources`, as the other source refusals).
"""

from __future__ import annotations

import ipaddress
from collections.abc import Iterable, Iterator, Mapping
from datetime import datetime, timedelta
from urllib.parse import urlparse

from django.conf import settings
from django.utils import timezone

from feeds.configs import FeedConfig
from openmagpie_schema.configs import PluginSourceSpec, SourceSpec
from sources import registry as source_registry
from sources.required_settings import setup_problem

RETENTION_MIN_DAYS = 1
RETENTION_MAX_DAYS = 365


class PolicyError(ValueError):
    """A feed config violates server policy. Mapped to a 400 at the HTTP
    boundary; the message is operator-facing."""


class SourcesRefused(PolicyError):
    """A feed write's SOURCES break policy (a connector that isn't set up, an
    unsafe URL), as opposed to its config. The HTTP layer keys it at
    `sources`, the way a plain `PolicyError` from the config is keyed at
    `data`."""


class SourceWatermarkError(PolicyError):
    """A watermark target that policy rejects: in the future, or older than
    the feed's retention window, or a new source's start on a paused feed. On a
    seek it's about the target's value, so the HTTP layer keys it at that
    field (`to`, or a resume's `resync_from`); on create
    / set it's keyed at `sources`, a 400 like any refused source (paused too:
    the request fixes it by dropping the start, where a paused seek's only fix
    is the feed's state, hence its 409 `FeedPausedError`). A plain
    `PolicyError` from the same seam is about the feed (e.g. a kind that has
    no sources)."""


def enforce_source_watermark(value: datetime) -> datetime:
    """Reject a future per-source `last_event_at` (it would silently disable
    the source until then) on the create / set rows (via
    `default_and_enforce_source_watermark`, a backstop behind `check_starts`,
    which refuses a future start first and names its source). Keyed at
    `sources`, so its words name the field. Returns the value unchanged (a
    naive datetime is read as UTC, `timezone.now()`'s zone, the same reading
    the shared window resolver gives a naive ISO value)."""
    now = timezone.now()
    v = value if value.tzinfo else value.replace(tzinfo=now.tzinfo)
    if v > now:
        raise SourceWatermarkError(
            f"last_event_at is in the future ({value.isoformat()}); a future watermark silently disables the source until then"
        )
    return value


def enforce_seek_target(to: datetime, *, retention_days: int, now: datetime) -> datetime:
    """Reject a seek target in the future or older than the feed's retention
    window (`enforce_seek_floor`), both against the caller's `now`. Its words
    name no field: the HTTP layer keys them at the one the target was sent as
    (`to`, or a resume's `resync_from`), and each client shows them under its
    own label for it."""
    if to > now:
        raise SourceWatermarkError("That's in the future. Pick a time up to now.")
    return enforce_seek_floor(to, retention_days=retention_days, now=now)


def seek_floor(*, retention_days: int, now: datetime | None = None) -> datetime:
    """The deepest seek target the feed allows: `now - retention_days`. One
    definition, used by `enforce_seek_floor` (the check) and as the `oldest`
    keyword's referent (the target, via `resolve_window_value(floor=)`), so the
    two can't disagree."""
    return (now or timezone.now()) - timedelta(days=retention_days)


def enforce_seek_floor(to: datetime, *, retention_days: int, now: datetime | None = None) -> datetime:
    """Reject a seek target older than the feed's retention window.

    The item log forgets on one clock (prune deletes rows recorded more than
    `retention_days` ago) and the watermark could otherwise point past it. Dedup
    lives on the item log, so an item whose row was pruned comes back from a
    re-poll as brand new: a fresh ULID that every watch then processes again
    (paid judge calls, duplicate deliveries). An item is always recorded AFTER
    it occurred, so anything with `occurred_at` later than `now - retention`
    still has its row and dedups; `now - retention` is where a rewind starts
    resurrecting, assuming retention has been constant for at least that window.
    It has NOT been if `retention_days` was just raised: rows pruned under the
    old window stay gone while the floor moves out to the new one, so a seek
    into that gap resurrects them. A new source's chosen start has the same
    hazard on a feed that has polled (dedup is keyed on the item's external id,
    not the source row, so a dropped-then-re-added source with a backdated
    `last_event_at` re-fetches pruned items too), so `check_starts` holds it to
    `seek_floor` in its own words.
    And the check is made when the seek WRITES the mark but relied on when the
    next poll READS it: prune runs every cycle (after the fetches, see
    `FeedPollOperation.run`), so if that source's first fetch after the seek
    fails, the prune line passes its mark and the next successful fetch
    re-records that slice. `oldest` sits exactly on the floor, so it has no
    slack against this. All three limits share one follow-up: have prune record
    a per-feed `pruned_through` mark and clamp the poller's fetch cursor to
    `max(last_event_at, pruned_through)`, one guard at the single reader."""
    floor = seek_floor(retention_days=retention_days, now=now)
    if to < floor:
        raise SourceWatermarkError(
            f"That's further back than this feed keeps ({retention_days} day(s), to "
            f"{floor.isoformat(timespec='seconds')}). Pick a later time, or oldest."
        )
    return to


def default_and_enforce_source_watermark(value: datetime | None) -> datetime:
    """Fill a missing per-source `last_event_at` with wall-clock now, then
    `enforce_source_watermark`. Returned value is used as-is on the new
    Source row, making `last_event_at is None` impossible post-validation
    so the poller can treat it as a hard invariant. Operators who want
    a backfill window pass an explicit past datetime. Create / set ONLY ;
    the seek path calls `enforce_source_watermark` directly."""
    if value is None:
        return timezone.now()
    return enforce_source_watermark(value)


def _check_url_ip(candidate: str) -> None:
    """Reject `candidate` if it parses as a URL whose host is an IP LITERAL in a
    blocked range (loopback / private / link-local / metadata). A plain hostname is
    left for the connector to resolve + re-check at poll time, and a non-URL string
    parses to no host and is skipped."""
    try:
        # Both the parse AND the .hostname access are inside the try: since the scan
        # now feeds arbitrary plugin-blob strings, a malformed URL like `http://[::1`
        # raises ValueError from urlparse itself (not just ipaddress), which would 500
        # the write. A string that can't yield a blocked IP literal is a skip, not a 400.
        parsed = urlparse(candidate)
        if not parsed.hostname:
            return
        ip = ipaddress.ip_address(parsed.hostname)
    except ValueError:
        return  # not a parseable URL / not an IP literal host ; nothing to block here
    if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
        raise PolicyError(f"SOURCE_BLOCK_PRIVATE_IPS is set; URL host resolves to blocked IP {ip}")


def _iter_strings(value: object) -> Iterator[str]:
    """Every string leaf of a (possibly nested) dumped model value."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _iter_strings(item)
    elif isinstance(value, list | tuple):
        for item in value:
            yield from _iter_strings(item)


def _enforce_source_url_safety(spec: SourceSpec) -> None:
    """Operational SSRF gate at the create seam: reject a spec carrying a URL whose
    host is a blocked IP literal (a 400, not a poll-time fetch).

    Two scopes, so the check lands on fields the connector actually FETCHES:
    - A built-in spec declares its fetched-URL fields via `URL_FIELDS` (empty for a
      spec with none, e.g. reddit / hn), so only those are checked. A display-only
      field (e.g. RssSourceSpec.name) is NOT scanned and won't 400 for containing a
      private-IP-looking string it never dereferences. `URL_FIELDS` must name SCALAR
      string fields: a list/dict-valued field would `str(...)` to a non-URL and be
      skipped (put a multi-URL spec behind the open plugin fallback, which walks leaves).
    - The plugin fallback (`PluginSourceSpec`) is an open blob with no declared fields,
      so EVERY string leaf is scanned: a fork spec that exposes an operator-supplied
      URL gets this defense-in-depth for free (the tradeoff is that a private-IP-looking
      string in an unrelated plugin field is also rejected; the fork controls its blob).

    Best-effort and write-time only: a plain hostname passes here and MUST still be
    re-checked by the connector at poll time (DNS can change between create and poll; a
    public host can 302 to an internal target). Structural URL checks for the built-in
    RSS spec already ran in the schema (`RssSourceSpec._validate_url_structural`)."""
    if not settings.SOURCE_BLOCK_PRIVATE_IPS:
        return
    url_fields = getattr(spec, "URL_FIELDS", None)
    # `isinstance` MUST come first (not just `url_fields is None`): PluginSourceSpec is
    # extra="allow", so an operator could smuggle a `"URL_FIELDS": []` key into the blob,
    # which surfaces via getattr and would steer the else-branch scan away from the real
    # URL fields. The short-circuit forces the open blob down the full-scan path.
    if isinstance(spec, PluginSourceSpec) or url_fields is None:
        # Scan every string leaf when the fields aren't known: the open plugin blob, OR
        # a typed spec that DIDN'T declare URL_FIELDS. Fail SAFE: an undeclared spec is
        # over-scanned, not silently skipped (a spec with no fetched URL opts out
        # explicitly with URL_FIELDS = (), which is distinct from "forgot to declare").
        # mode="json" (not "python") so a pydantic URL field (HttpUrl / AnyUrl) dumps as
        # a string, not a `Url` object the str-only walk would skip (matches canonical_spec).
        candidates: Iterator[str] = _iter_strings(spec.model_dump(mode="json"))
    else:
        # Declared: check only the connector's fetched-URL fields (skips display-only
        # fields, so they don't 400 for containing a private-IP-looking string).
        candidates = (str(getattr(spec, field)) for field in url_fields)
    for candidate in candidates:
        _check_url_ip(candidate)


def enforce_source_spec_safety(specs: list[SourceSpec]) -> None:
    """Apply server-policy URL safety guards to every spec. Called from
    `SourceService.set_sources` so a CLI / API create or replace fails
    loud with a 400 instead of reaching the connector."""
    for spec in specs:
        _enforce_source_url_safety(spec)


def enforce_connectors_registered(specs: list[SourceSpec]) -> None:
    """Refuse specs whose connector kind isn't loaded in this deployment, naming
    the kind, rather than saving a row that never polls (the poll path would only
    log and skip it)."""
    missing: set[str] = set()
    for spec in specs:
        try:
            source_registry.get(spec.kind)
        except KeyError:
            missing.add(spec.kind)
    if missing:
        raise PolicyError(
            "no connector registered for source kind(s): "
            + ", ".join(sorted(missing))
            + " (this deployment is missing the connector; remove the offending sources or upgrade the server)"
        )


def validate_source_specs(specs: list[SourceSpec], *, setup: Mapping[str, str | None] | None = None) -> None:
    """Every write-time guard on sources being added to a feed: the connector is
    registered, the server has the settings it needs, and its URL is safe. The one
    entry point for feed create (dry run included), `set_sources` and the batch
    check. `setup` is each kind's setup answer when the caller already has it
    (`setup_problems`, asked once for a whole batch); read only."""
    enforce_connectors_registered(specs)
    enforce_connector_settings(specs, setup=setup)
    enforce_source_spec_safety(specs)


def setup_problems(kinds: Iterable[str]) -> dict[str, str | None]:
    """Each registered kind's setup answer: what's missing, or None when it's
    ready (`sources.required_settings.setup_problem`), asked once per kind. A
    kind with no registered connector is left out; the registration check
    reports it."""
    answers: dict[str, str | None] = {}
    for kind in dict.fromkeys(kinds):
        try:
            connector = source_registry.get(kind)
        except KeyError:
            continue
        answers[kind] = setup_problem(kind, connector)
    return answers


def enforce_connector_settings(specs: list[SourceSpec], *, setup: Mapping[str, str | None] | None = None) -> None:
    """Refuse specs whose connector isn't set up on this server: a required
    setting that is empty (a Product Hunt source without PRODUCT_HUNT_TOKEN), or
    the connector's own `setup_problem()` (X without sign-in cookies), saying
    what's missing and how to load it. The same answer `/v1/source-kinds` gives,
    so the app and a write never disagree. Uses `setup`'s answers where given
    (never changing it) and asks for any kind it lacks."""
    kinds = list(dict.fromkeys(spec.kind for spec in specs))
    known = setup or {}
    answers = {**setup_problems(kind for kind in kinds if kind not in known), **known}
    problems = [message for kind in kinds if (message := answers.get(kind))]
    if problems:
        raise PolicyError(" ".join(problems))


def _enforce_retention(config: FeedConfig) -> None:
    """retention_days must be a sane bound."""
    days = getattr(config, "retention_days", None)
    if days is None:
        return
    if not (RETENTION_MIN_DAYS <= days <= RETENTION_MAX_DAYS):
        raise PolicyError(f"retention_days must be between {RETENTION_MIN_DAYS} and {RETENTION_MAX_DAYS} (got {days})")


def enforce_policy(config: FeedConfig) -> FeedConfig:
    """Apply every server policy guard on the feed config; return the
    config or raise `PolicyError`. Idempotent. Per-source watermark
    policy runs on the Source create/set paths, not here."""
    _enforce_retention(config)
    return config
