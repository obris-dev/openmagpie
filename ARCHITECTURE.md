# ARCHITECTURE.md

How code in this repo is shaped, across core, the CLI and the web. Each rule
says what to do and points at code that does it. The per-app mechanics live
in [apps/core/AGENTS.md](apps/core/AGENTS.md),
[apps/cli/AGENTS.md](apps/cli/AGENTS.md) and [web/AGENTS.md](web/AGENTS.md);
the UI's rules live in [web/packages/ui/DESIGN.md](web/packages/ui/DESIGN.md).

When a review or a conversation settles a new principle, add it here in the
same change.

## Truth and state

- **One truth per fact.** A fact lives in one place and is read there, never
  copied onto the rows that depend on it. A paused watch is `Watch.is_active`,
  read where work is picked up (`watches/services/runs/_drain.py`), not a
  state copied onto each run.
- **Separate stores are written as separate databases.** No transaction
  spans them and the happy path never leans on cleaning up after itself: write
  the store that can be left over harmlessly first (a secret before the row
  that points at it), and update in place when only one store changes
  (`vault/services/_owned.py`, `SecretOwnerWrites`).
- **Work is bounded by what's due when it starts.** A pass handles the work
  due at its start and ends; a continuous worker is its own design, never a
  loop grown inside a pass (`process_due_runs`).

## Kinds

- **Generalize at the second kind.** The first kind is written plainly; when a
  second one arrives, the shared part becomes one piece both use, rather than
  a copy (`ActionResource` and `ResourceDeleteOperation` in
  `watches/operations/resource_steps.py`, shared by saved webhooks and saved
  signals). Nothing is built for a kind that doesn't exist yet: one
  connection per kind per account, with no name, until a kind needs several.
- **One table per kind, handed whole.** Everything known about a kind is one
  entry in one table, and code takes the entry rather than props passed at
  each call site, so a new kind is one entry: `_KIND_SPECS`
  (`watches/services/watches/_resources.py`), `ResourceKind`
  (`web/apps/app/src/app/_lib/resource-kinds.ts`), the step form registry
  `STEP_EDITORS`. A test holds each table to its enum
  (`test_every_resource_kind_has_a_spec`).
- **An unexpected kind fails loudly.** Logic written for some kinds or states
  raises on one it doesn't handle, through the shared preflight check where
  there is one (`_assert_curated` in `feeds/services/`), never a quiet
  `if ...: return` or a catch-all `else` that does nothing.
- **Each thing an account saves is its own model.** A saved signal is
  `OpenBowerSignal` beside `Connection` in `integrations/models/`, never a row
  in a generic kind-plus-JSON table.

## Boundaries

- **Dependencies point one way.** The app that uses another's records owns
  the contract, as a `Protocol` (`ResourceService[Row]` in
  `watches/services/watches/_resources.py`); the owning app's models and
  services never import the consumer, and only its views call the consumer's
  operations (`webhooks/views.py`, `integrations/openbower/views.py`).
- **An integration owns its outside service.** Its API, shapes, errors and
  checks live in `integrations/<service>/`; other apps use its normalized
  shapes ([apps/core/AGENTS.md](apps/core/AGENTS.md), "Integrations").
- **Trust the destination.** Don't repeat a check the receiving service
  makes: OpenBower checks a column's type and skips a key its signal doesn't
  hold (openbower#194), so a step neither matches types nor refuses a removed
  column; a wrong mapping shows as a failed run with OpenBower's reason.
- **A rule lives on the server.** Clients check what they can for a quick
  answer, but the server enforces every rule, and a fix to a rule lands
  there, never in one client only.
- **The server says what's wrong; each client says how to fix it.** A refusal
  carries a code, the field it's about and plain words; the CLI adds the
  command to run, the web adds the link (`ConnectionNeededResponse`).
- **An older client degrades, it doesn't negotiate.** Shared wire models read
  what they can't parse as unreadable rather than failing
  (`config_unreadable`), and the client says to upgrade; no feature flags
  between client and server.

## Code shape

- **A class per job, owning its own shape.** Services, operations and
  outside clients are classes (`OpenBowerClient`), and each owns its shape:
  `SecretBox` (`vault/box.py`) seals strings and never picks a stored format,
  which the service that stores them owns.
- **Pass ids, not objects, when the object isn't read.**
  `ResourceDeleteOperation(account_id, resource)` takes ids; a helper takes
  the object only when it reads its fields.
- **Shared row methods live in one mixin**, not repeated per service
  (`ResourceRowsMixin`, `common/resource_rows.py`).
- **Names say what a thing is.** `resource`, not `destination` or "saved
  resource"; a call site names its kind (`_signal_resource`,
  `_webhook_resource`); a pointer is `<thing>_id`. Code says item where the UI
  says post ([apps/core/AGENTS.md](apps/core/AGENTS.md), "Naming in code"),
  and a fix to UI words never renames a field, type or identifier.
- **Words a person reads live in one place.** A setting's name in messages is
  in the schema (`FIELD_WORDS`, `OPENBOWER_SIGNAL_FIELD_WORDS`), the web's
  shared words in one module (`web/apps/app/src/app/_lib/signal-columns.ts`);
  a message says what's wrong, never how the feature works (DESIGN.md,
  "Words").

## Changes

- **Each PR is a slice that works when merged**, end to end, under about a
  thousand lines; no PR that only prepares for a later one.
- **Do it right rather than merge an odd pattern.** A shape that needs a
  workaround to fit is replaced in the PR that finds it, not carried.
- **A PR's description matches its code** after every change to the PR.
- **Examples in the repo are generic** (`openmagpie.example.com`), never
  someone's own setup.
