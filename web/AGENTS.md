# web/AGENTS.md

Conventions for the web monorepo. Cross-cutting rules live in [../AGENTS.md](../AGENTS.md).

## Layout

pnpm workspace at `web/`. Three apps, all Next.js 16 + React 19 + TypeScript + Tailwind v4:

- `apps/app`, the product UI + auth (port 3001).
- `apps/marketing`, the public landing (port 3000).
- `apps/blog`, the MDX blog served at `openmagpie.ai/blog` (port 3002).

The shared `@source` glob (see Tailwind v4 below) already covers every app, so a new app needs no per-app Tailwind wiring.

Packages:

- `@magpie/schema`, the generated zod contract (from the Pydantic `schema.json`); server-shared shapes come from here (see the Schemas + types section)
- `@magpie/ui`, shared UI primitives (Button, Input, PasswordInput, FormField, Logo, Emblem, ...)
- `@magpie/api-utils`, route registry + fetch wrapper + zod schemas + one action per endpoint
- `@magpie/auth`, Zustand store + auth hooks
- `@magpie/tailwind-config`, Tailwind theme + source globs
- `@magpie/eslint-config`, the ESLint 9 flat configs: `./next` for the Next apps, the default (library) preset for everything else

## Lint

`pnpm lint` runs `eslint .` in every project (Next 16 removed `next lint`). Each project's `eslint.config.mjs` only re-exports a preset from `@magpie/eslint-config`, so rule changes happen in one place. CI fails on any warning (`--max-warnings=0`); fix the cause rather than adding a disable comment.

## Tests

`pnpm -r test` runs vitest in every project that has tests: `@magpie/api-utils` (the request funnel's session refresh, the server-side read, the activity, feed, watch, webhook, connection and saved signal actions, `fieldErrors` and `safeNext`), `@magpie/ui` (time and count formatting, a grouped picker's search) and `apps/app` (the auth `_lib`: a refused sign-in or sign-up split by field, and the fields left empty; the activity `_lib`: each row's join, its word and tone, the lists held to the contract's figures, By watch's order, selection and count, a run's time on each list, the chart's words and points; the shared `_lib/range`, the time range model; the feeds `_lib`: the line parser, the source batch model, poll intervals, the feed form (its checks, which edits clear which messages), a new source's first poll (`first-poll`), a resync's time (`collect-from`) and its words (`resync`: a whole feed's sources, a resume that didn't move them); the watches `_lib`: what a start with earlier posts that queued none says (`start`), the step registry and its form side (`step-forms`: each kind's form, Filter, Extract, Log, Webhook and OpenBower with their field keys and row checks, an OpenBower step's New signal (its starting columns, checks, body, and how each connect answer sorts) and its save (what each answer shows, sets and announces), a delivery step's starting rows, what it can add and its bounds held to the contract, a webhook's masked URL, auth and headers kept on an edit, the step cap, a refusal's messages by field, row and map entry, where a step's fields read is for (`inputsPlace`: a saved step, or a new one's place, none when last), moving a step (which ways it can go, the rank a drop asks for, the order while it saves, a refusal's steps and words)), a step's run rows; the settings `_lib`: Settings' sidebar areas, an LLM connection's form (its checks, what it sends, the fields it shows, a refusal split, the address hint, each status's words), a saved webhook's form (its checks, what Save and Send test send, a refusal split by field, which edits clear which messages), Settings | OpenBower's connection form (its checks, a refusal split by field, which edits clear which messages, a refusal that means the page is out of date), and its saved signal's form (its checks, what it sends, a refusal split by field); `src/app/_lib`: the local time math, the masked stand-in, the webhook, connection and signal channels between tabs, a signal's column words, what a test's or a check's notification says). `apps/app`'s `vitest.config.ts` gives tests the same `@/` alias as `tsconfig.json`, and runs them in America/New_York, a zone with daylight saving, so the date math is tested where a day isn't always 24 hours. Tests sit next to the code as `*.test.ts`. CI runs them after typecheck.

## App-local code

Per-app non-component helpers (data registries, constants, URL/format utils) live in `src/app/_lib/`; `src/app/_components/` holds only React components.

## Tailwind v4

Source scanning is driven by `@source` globs in `packages/tailwind-config/theme.css`, which covers every package + every app under the workspace. Don't add per-package globs; the shared theme glob picks them up.

Theme tokens (Ink / Paper / Signal / Glow scales, fonts) live in the same file. Components color through the semantic roles defined there (`bg-canvas`, `bg-surface`, `text-foreground`, `text-muted`, `text-faint`, `border-hairline`, ...), which carry their own light/dark pair, rather than palette classes plus `dark:` variants. The signed-in app overrides two of them in its own `globals.css`: `--font-sans` (Inter; Poppins stays `font-brand`, the wordmark) and the ground roles (`canvas` / `surface`), so page, sidebar and header share one ground (see `packages/ui/DESIGN.md`). Apps import it by package specifier (`@import "@magpie/tailwind-config"`); the package declares a `style` export so Tailwind v4's CSS resolver finds `theme.css` (no deep relative path).

## Dark mode

Class-strategy via `next-themes` (`attribute="class"`) with `@custom-variant dark (&:where(.dark, .dark *))` in `globals.css`. Render both light + dark variants and let CSS pick to avoid hydration flicker.

The theme contract (cookie name, localStorage key, `light`/`dark`/`system` values) lives in `@magpie/ui`'s `theme-constants.ts`. The provider, toggle, and blocking head-script all key off it, so a bare literal can't drift and silently reintroduce the first-paint flash.

## Blog (`apps/blog`)

- **Bundler:** the blog runs Webpack (`next dev/build --webpack`), not the Turbopack default the other apps use. Its MDX pipeline (`@next/mdx` + custom rehype/recma with Shiki) isn't Turbopack-compatible yet, so don't "fix" the flag to match the siblings. Deploy is unaffected: `opennextjs-cloudflare build` runs the app's own `build` script, inheriting the flag.
- **Brand assets read off disk for OG cards must stay in sync with the `@magpie/ui` bundle.** Satori (the OG image renderer) can't use bundled imports, so each app rendering an OG card keeps a `public/brand/*` copy read at build time: `apps/blog/public/brand/emblem.svg`, `apps/marketing/public/brand/emblem.svg`, and `apps/marketing/public/brand/mascot.png` (the blog favicon is a third emblem copy). When a brand asset changes, update the `@magpie/ui` original AND every `public/brand` copy (blog emblem + favicon, marketing emblem + mascot) together.

## `@magpie/api-utils`

### Routes

Two namespaces in `src/routes.ts`:

- `apiRoutes` mirrors the Django URL surface (`apiRoutes.auth.me`, `apiRoutes.auth.deviceSessionInfo(id)`).
- `webRoutes` mirrors the Next.js page surface (`webRoutes.login`).

`withNext(path, next)` / `safeNext(next, fallback)` standardize post-login redirect threading; `loginUrl(next)` and `returnPath()` build the login redirect and the current page as a `next`. `safeNext` resolves the value the way the browser will (`new URL` against a placeholder origin) and keeps it only if it stays on that origin and isn't `/logout`, so tab/newline/backslash tricks can't reach another host. Server-only helpers (the layout's `/me`) live at `@magpie/api-utils/server`, guarded by `server-only`.

When a route changes in Django, update `routes.ts` and `types.ts` together. TypeScript is the single source of truth on the client side.

### Schemas + types: zod is the single source

Split by origin:

- **Server-shared shapes** (anything the Django API returns, e.g. `AuthUser`) come from `@magpie/schema`, which is GENERATED from the Pydantic contract (`packages/openmagpie-schema` → `schema.json` → zod; see that package's generator). Import the schema + inferred type from there; never hand-redeclare a server shape, or it drifts from the one contract the server and CLI also validate against:

```ts
import { AuthUserSchema, type AuthUser } from "@magpie/schema";
```

- **Browser-only shapes** (request bodies the client builds, UI-local state, anything with no server counterpart) live in `src/types.ts` as a zod schema with the TS type inferred from it:

```ts
export const SomeClientBodySchema = z.object({ ... });
export type SomeClientBody = z.infer<typeof SomeClientBodySchema>;
```

Either way: one declaration, two outputs (a TypeScript type AND a runtime `.parse(...)` validator) that can't drift, and server shapes stay anchored to the shared contract.

### The request funnel (current) and `apiFetch` (legacy)

New code calls `request()` / `http.*` (`src/request.ts`). It returns an `ApiResult` (`ok` | `unauthenticated` | `error`) instead of throwing and validates the body against the schema it is given. An `error` carries a typed `reason` (`FAILURE`: `unreachable` | `refused` | `contract`) to branch on, and a `message` that is user copy only, never compared. `isGone(res)` is a 404 the API itself coded `not_found` (`NOT_FOUND_CODE`): the record was deleted elsewhere, never an older API's missing route, which is a 404 too.

`apiFetch` / `apiFetchParsed` (`src/fetch-wrapper.ts`) are the legacy wrapper the auth forms still use until they move over. They throw `ApiError` on non-2xx; `apiFetchParsed` runs a zod schema, `apiFetch<T>` is an unchecked cast for write endpoints whose body the caller ignores. Don't add new callers.

### One action per endpoint

Call sites don't thread `(schema, route, method, body)`. They call a named action that already binds those:

```ts
// in src/actions/auth.ts
export const authActions = {
  me: () => http.get(apiRoutes.auth.me, AuthUserSchema),
  signup: (body: AuthSignupBody) =>
    apiFetchParsed(BrowserAuthResponseSchema, apiRoutes.auth.signup, {
      method: "POST",
      body,
    }),
  ...
};

// call site
const result = await authActions.signup({ email, password });
```

When you add a new endpoint, add an action. Don't call `http.*` (or the legacy `apiFetchParsed`) directly from UI components.

### Fetch invariants

- `credentials: "include"` on every API call so the session cookies ship.
- On a 401 the funnel calls `refreshSession()` and replays the request once, so `unauthenticated` means the session is really over. Only a 401 from the refresh endpoint signs out; any other refresh failure is an `error`. Refreshes are single-flight in a tab and serialized across tabs by a Web Lock (`navigator.locks`). Refresh runs in the browser only: a server component can't set cookies, so a rotation there would lose the new pair.
- Every funnel request has a 10s default timeout (a caller can pass its own `signal`); a timeout is `reason: unreachable`. The server-side `/me` gives up after 3s and the middleware's instance lookup after 2s.
- The funnel joins base + path with `buildApiFetchUrl(path)`: on the server it uses `API_INTERNAL_URL` when set, otherwise the public origin from `resolveApiBase()`. URLs a browser follows use `buildApiUrl(path)`. In production `resolveApiBase()` throws if `NEXT_PUBLIC_API_URL` is missing (no silent localhost), and the throw surfaces on the first request instead of reading as "unreachable". Resolution is lazy, so importers stay side-effect-free.

### Data pages (the Feeds screens are the reference)

- **First paint on the server.** A page reads with the session cookie through `@magpie/api-utils/server` (`fetchParsedWithCookie` and one wrapper per resource, e.g. `fetchFeedWithCookie`). It returns a `ServerFetchResult`: `ok` renders, `missing` (a real 404 only) calls `notFound()`, `error` throws to the group's `error.tsx` (a down API never reads as "not found" or "empty").
- **A refused session throws; pages never handle it.** On a 401/403 the server read throws `SessionLapsedError` (digest `SESSION_LAPSED_DIGEST`; Next keeps a thrown error's own digest in production). `(app)/error.tsx` sees the digest, resumes the session in the browser (`/me` through the funnel refreshes a lapsed access cookie; the server can't, the refresh cookie is scoped to the API's auth routes), then `unstable_retry()` re-renders the segment with the new cookie; a session that's really over goes to login. This must not live in a layout: a click inside the app keeps the layout as it was, so only the page's own read sees the lapse. Never `redirect(login)` from a server read.
- **Then the client.** The server passes `initial*` props to a client component that owns paging and mutations. Paged lists use `useKeysetList(initial, fetchPage)` (`apps/app/src/app/_lib/use-keyset-list.ts`): `next_cursor` is opaque and goes back as `after` via `pageAfter(path, after, params)`; `items === null` means not loaded (never shown as empty), and a failed read retries inline. A record with several lists (a feed's Items, Sources and Watches) shares a `layout.tsx` that reads the record once, with a tab per list (`(app)/_components/tabs.tsx`). The layout's client shell holds the record and provides it through a context (`FeedContext` / `useFeed`, `feeds/_lib/feed-context.ts`); a tab page reads only its own list and takes anything else about the record (a total, a retention) from the context, never by reading the record again, so the page shows one copy and a mutation (Pause) reaches every part.
- **Forms** keep plain `useState` and check what they can before sending. A refused write's body rides on the error (`res.body`, 400 and 409 only); `fieldErrors(res.body)` flattens it to dotted keys (`name`, `data.retention_days`, `sources[0].spec.rss.url`) to put each message under its field. Feed forms: the fields in `feeds/_components/feed-fields.tsx`, their values, checks and write body in `feeds/_lib/feed-form.ts`; a feed's sources: the model in `feeds/_lib/source-batch.ts` (pure, tested), held by `useSourceBatch`, shown by `AddSourcesPanel` in the `FeedDrawer`; where new sources' first poll starts: `feeds/_lib/first-poll.ts` (pure, tested), shown by `FirstPollField` under the form's Advanced; how far back a watch started with earlier posts goes: `watches/_lib/occurred-since.ts`, shown by `StartWatchDialog`; both pick their time ago with `TimeAgoField` over `_lib/time-ago.ts` (pure, tested). A resync's time: `feeds/_lib/collect-from.ts` (pure, tested), shown by `CollectFromField` in the `ResyncDrawer`, the one form under a resync (`SeekDrawer`) and a resume with one (`ResumeResyncDrawer`), its words in `feeds/_lib/resync.ts`. A watch step's form: each kind's values, checks and settings in `watches/_lib/step-forms/` (pure, tested; `STEP_KINDS`, with each kind's role, `STEP_ROLE`: filter, delivery or other, which a link's `?add=` and Activity's guide read, and `testable`, a kind with a receiver to Send a test to (webhook, OpenBower; the server's `delivery_action_for`), which the step drawer reads; the step cap), its fields paired with it in `watches/_components/step-forms/` (`STEP_EDITORS`, typed over the kind enum; `null` for a kind with no form yet; `save` on a kind whose values can save some other way than as a step, run in place of the step save and answering a `SaveOutcome`: an OpenBower step's new signal, `step-forms/bower-save.ts`, the connect sorted by `connectOutcome`), shown by `StepDrawer`, which knows no kind's own save. A step's controls are one hook for the watch page's rows and the step's own page (`watches/_components/use-step-controls.tsx`: `useStepControls`, Edit, Add and Remove with what they mount, and `onLeave` for a page its step is gone from); the watch page's moves are `watches/_lib/use-step-move.ts` (`useStepMove`: the page's watch stays the server's order and the moves not yet in a read are laid over it, saved one at a time, each saying where its step was (`from_rank`, so a stale list's move is a 409), put back with the moves made after one that fails, and the page read again once the last is answered); `useStepControls` returns its state and `StepEditors` renders what it opens; a step is dragged by mouse in `step-drag.tsx` (`StepDragList` / `StepDragRow`, `@dnd-kit/core`: from anywhere on its row but its own controls, `ROW_CONTROL_ATTR` marking one that isn't a button, a mouse sensor only, so a touch screen and a keyboard move it from its menu; the drop is the gap nearest the pointer; `StepNumber`'s `grip` shows the grip on hover), its words in `_lib/step-forms/menu-words.ts` (`STEP_MENU`, `MOVE_REFUSED`, `REMOVE_FAILED`), its logic pure in `_lib/step-forms/move.ts` (`movesOf`, `rankForGap`, `reordered`, `shownSteps`, `withoutFailed`, `refusedSteps`, `moveRefusal`, `moveFailure`). Settings: its pages live under `(app)/settings/` (one folder per area, listed once in `settings/_lib/settings-areas.ts`, which `AppShell` turns into the sidebar's sections on `/settings/*`); a saved webhook's form is `settings/webhooks/_lib/webhook-form.ts` with `WebhookDrawer`, the same target fields as a step's; its Used by (a tab of its edit drawer) and in-use delete are Settings' shared `settings/_components/used-by.tsx` (`useUsedByTabs` + `UsedByTabs`, an edit drawer's Settings and "Used by N" tabs; `useUsedBy`, `UsedByList`: a row per watch, the first few, then Show all reads the rest a page at a time) and `delete-in-use-dialog.tsx` (`DeleteInUseDialog`: reads on open, lands on the refusal), each handed the kind whole: a `ResourceKind` (`src/app/_lib/resource-kind.ts`), everything the app knows of one kind of thing a step points at (its noun, list and get, Used by reader and its empty words (`usedByNone`), delete, in-use code and what an in-use delete asks first (`inUseFix`, and `lastInUseFix` for the last one of a kind steps on the default run on, the server's words), what its delete question says, its tab channel, its Settings routes), one per kind in one table (`src/app/_lib/resource-kinds.ts`: `WEBHOOK_RESOURCE`, `SIGNAL_RESOURCE`, `LLM_CONNECTION_RESOURCE`, the kinds in the server's `_KIND_SPECS`); a new kind is one entry there, and the Send to list, Used by, the in-use delete and Settings' open-from-a-link (`useOpenAsked`) all take it whole; a saved signal's drawer and delete use the same pieces. A webhook step's Send to (`step-forms/send-to-field.tsx`) picks a saved webhook or the step's own URL, and an OpenBower step's (`signal-send-to-field.tsx`, in `bower-fields.tsx`) a saved signal; both read their list through `use-saved-list.ts` (`useSavedList` over the kind, its `SavedSource` slice, with `unreadWords` from its noun: up to ten pages at once, read again when the tab is shown or another tab saves one, a thing made in Settings handed to the step once a read holds it (`NewSavedPick`, `send-to-pick.ts`), and `replace` for a fresher copy of one, a signal's refreshed columns); New webhook opens `webRoutes.settingsWebhooksNew` and Import signal `webRoutes.settingsOpenBowerImport` in a new tab (Settings | OpenBower opens Import from `?import=1` and a signal from `?edit=<id>`, both Settings lists through `settings/_lib/use-open-asked.ts`, given the kind), and a save there reaches the step's tab through `src/app/_lib/webhook-channel.ts` / `signal-channel.ts` (each a `tabChannel`, `tab-channel.ts`). An OpenBower step's New signal (a signal made from the step's own columns when it's saved): its values, starting columns, checks and how the connect's answer sorts (`connectOutcome`) in `step-forms/new-signal.ts`, its fields in `step-forms/new-signal-fields.tsx`, its save in `step-forms/bower-save.ts`. An OpenBower step's form is `step-forms/bower.ts` (`BOWER_FORM`: the signal, a `ColumnFill` per column key with its source, `withSignal`, `unfilledColumns`, `presetSource` (Text columns only, from earlier steps only), `goneColumns`) with `columns-field.tsx` (From | Column | ×, Add a column with "Add all N columns", Refresh columns through `src/app/_lib/signal-refresh.ts`, shared with Settings' signal drawer); a signal's column words (type names, its hints, what a Refresh found, OpenBower not answering) are `src/app/_lib/signal-columns.ts`. What a Send test or a Check key found is a notification, its words from `src/app/_lib/test-notice.ts` (`testNotice`, `checkNotice`, `CHECK_WORDS`; a step's test, Settings' and each connection's; `checkedFieldOf` picks the box a failed check is about from the fields on screen), never a line in the footer. Settings | LLM | Connections (`settings/llm/`): the account's LLM connections (`LlmConnectionsList`, each one's status read with the page from `/v1/engines`), each made and edited in `LlmConnectionDrawer` with `settings/llm/_lib/llm-connection-form.ts` (its checks, the fields shown before a check reached it, a refusal split, the address hint and its fix, each status's words); the default's delete while others are left is `DefaultDeleteDialog`. Settings | OpenBower (`settings/openbower/`): the account's connection in the page's status line (`OpenBowerConnectionPage`), connected and managed in `ConnectionDrawer` with `settings/openbower/_lib/connection-form.ts` (its checks, refusal split, `staleOf`); it reads the connection again when another tab changes it (`src/app/_lib/connection-channel.ts`) and when its tab is shown again. Its saved signals sit below the status line (`SavedSignals`, its actions, Import signal and New signal (off until `connected`), drawn into the page header through its `header` prop): `NewSignalDrawer` creates one in OpenBower (a name and its columns, with `settings/openbower/_lib/new-signal-form.ts`: its rows, checks, refusal split, and the footer for a create OpenBower didn't answer); `SignalDrawer` imports one (its webhook URL and a name; Import signal reads its columns as it saves, a URL that isn't a signal's refused under its box) or edits one (rename, Replace the URL, Refresh columns; a save sends only what changed, `signalEditOf`, the URL only when replaced), with `settings/openbower/_lib/signal-form.ts` (its checks, refusal split). A delivery step builds on `step-forms/delivery.ts`: Log and Webhook on its rows (every helper that reads or writes the map takes its name, `fields`) with `InputMapField`, and every delivery step on its cadence (`Cadence`, `cadenceOf`, `cadenceConfig`, `checkCadence`) with `CadenceFields`; a webhook target's URL, auth, method and headers are `src/app/_lib/webhook-target.ts`'s `targetOf` / `targetConfig` / `checkTarget` with `TargetFields` / `TargetAdvancedFields` / `AuthFields` (`(app)/_components/webhook-target/`). Every list inside a form is built from `(app)/_components/row-list.tsx` (`ListGroup`, the heading and its note; `ColumnHeads`; `RemoveCell`; a step's `NameCell`, a name with its "Saved as", in `step-forms/name-cell.tsx`), its classes in `src/app/_lib/row-list.ts` (`LIST_FRAME`, `rowClass`, `SECOND_CELL`, `cell`) and its focus in `useListFocus` (`src/app/_lib/use-list-focus.ts`); a form's check fills a `newCheck()` (`CheckInto`, `src/app/_lib/form-check.ts`, with `savedEntryError`; `said` gives what a missing part needs in place of "Required", "Add at least one column."), and every saved secret is shown by `SavedOr` (`(app)/_components/saved-or.tsx`; `MASKED` / `isMaskedUrl` in `src/app/_lib/masked.ts`). A form whose setting is a map (a delivery step's `fields`, Webhook's `headers`) lists it in `maps`: the server names a refused entry by its key (`config.fields.who.[key]`), so the drawer keeps that path and the fields find the row saved as that key (`savedEntryError`).
- **Mutations** go through an action and `ensureOk(res, notify, title)` (`apps/app/src/app/_lib/ensure-ok.ts`): an ended session goes to login, a failure toasts (the app mounts `NotificationProvider`), ok proceeds; update state from the response. A page's on and off buttons that swap places (Pause and Resume, Pause and Start) switch through `useSwapFocus` (`apps/app/src/app/_lib/use-swap-focus.ts`), which moves the focus to the one now showing; a drawer or dialog that switched them calls `overlaySwitched`, and its `afterLeave` calls `afterOverlay`.
- **Times** render with `@magpie/ui`'s `RelativeTime` ("3m ago", refreshed each minute; `pastLabel` for a moment expected ahead, e.g. "Due now") or `LocalTime`; both render UTC on the server and switch to the reader's zone after hydration, so never hand-format a time in a component. **Counts** go through `formatCount` (pinned to one locale), never a bare `toLocaleString()`. A count that stands on its own (a step's counts, tab counts, a record's Details) renders with `CompactCount`: every digit up to 9,999, then "12K" / "1.2M" with the exact number on hover and for screen readers; a count inside a sentence ("Removed 12 sources") stays `formatCount`.
- **Look and layout** follow `packages/ui/DESIGN.md` (measured from Stripe, PostHog and Clay): list, detail and analytic views, no shadows on content, forms in drawers, status as a dot and a word (or icons with counts on a section heading). Shared pieces: `Table`, `StatusDot`, `DescriptionList`, `EmptyState`, `RelativeTime`, `LocalTime`, `formatCount`, `buttonClasses`, `Drawer`, `ConfirmDialog`, `DeleteDialog` (every delete of one named record; `DeleteQuestion` for one that builds its own dialog), `Dialog` (a refusal with nothing to confirm, or a one-field ask like `StartWatchDialog`; `afterLeave` as the Drawer's), `FormActions` (a `note` on its own line above the buttons, a `secondary` action like Send test on the left), `Tooltip` (a reason on hover and focus, over an `aria-disabled` button whose visible reason is elsewhere on the page), `FormField`, `Select`, `SearchMenu` ("+ Add a …" opening a searchable menu, to add one of many; a group may end with an action that takes what it shows, "Add all N columns"; with `buttonContent` it picks a row's value, which its name reads out), `Combobox` (a standing search field), `AdvancedSettings` (a form's settings with good defaults, collapsed, its heading naming any changed), `Checkbox`, `Textarea`, `UrlInput` (a URL box with its scheme built in, `https://` by default; a pasted scheme moves into it), `Dropdown`, `DropdownActionItem` (a menu action with a second line, an off one keeping its place with its reason; a header's "⋯" and `SplitButton` list theirs with it), `DropdownDivider` (a hairline between a menu's groups), `SplitButton` (a button doing an action's common way, its chevron's menu listing every way; DESIGN.md, "Split buttons"), `Popover` (a small form that opens from a button), `RangeCalendar` (a month of days for a range, react-day-picker on the theme), `MetaLine` (a `|` line that wraps cleanly), `CompactCount` (a short count with the exact one on hover), `searchGroups` / `Highlight` (a grouped picker's search, a heading's words keeping its whole group, and the matched words in bold), `Sidebar` (sections with an optional heading, and a back link: Settings' own sidebar), `WebhookIcon` (`@magpie/ui`); `LinkButton` (`src/app/_components`); `OutboundLink` (a link that opens a new tab, off the app or to another of its pages like Settings: outbound icon), `ClampedText` (long text cut at four lines, "Show more" in place), `ReadFailed` (a read that failed, where its answer would be: red words and Retry), `ShowAllToggle` ("Show all N" / "Show fewer" under a list cut short, opening the rest in place), `TimeAgoField` ("How long ago": an amount and minutes or hours ago, `_lib/time-ago.ts`, or the `units` given: a resync's adds days) (`(app)/_components`); `PanelTabs` (tabs switching panels in place inside a drawer, every panel kept mounted) (`@magpie/ui`); `TOUCH_TARGET` (a 24px hit area for a small link in a line of text) (`src/app/_lib/touch.ts`); `ROW_ICON_BUTTON` / `REMOVE_ICON_BUTTON` / `ADD_ROW_BUTTON` (a row's ⋯ or pencil, muted; a row's remove ×, faint until hovered; "+ Add a …" as a list's last row) (`src/app/_lib/icon-button.ts`); `LINK_ROW` / `ROW_LINK` / `ROW_LINK_ATTR` / `ABOVE_ROW_LINK` / `SELECTED_ROW` (a list row that is itself a link: the soft hover tint, the stretched link and its mark, the layer for anything else clickable in the row, and the selected row holding the tint) (`src/app/_lib/row-link.ts`); `isPlainClick` (a click a link handles in place; a modifier or middle click is left to the browser) (`src/app/_lib/plain-click.ts`); `useOpenOnLoad` (a link's ask, `?new=1`, `?add=`, `?start=1`, opened once on load and dropped from the address whether or not the page can act on it; Settings' `useOpenAsked` is built on it), `useDrawer`, `activeStatus` (the Active / Paused dot for a feed or watch), `PAUSED`, `formatInterval`, `interval` (an amount and a unit to seconds and back, shared by a feed's poll interval, a delivery's batches, a resync's time ago, a new source's first poll and a watch started with earlier posts; `AGO_UNIT_LABEL` words a unit as a time ago), `local-time` (day and week starts in the reader's time zone, shared by the resync drawer and the range picker), `useHydrated` (what reads in the reader's zone waits for it) (`src/app/_lib`); `BarSeries` (`@magpie/ui/charts`: Recharts in our look, its own entry so nothing else loads it; DESIGN.md, "Charts"); `useSwitchInPlace` (`_lib`: views that differ by query switch in place, read before the URL changes; `Tabs` and Activity's figures); `RangePicker` / `RangeExact` (`(app)/_components/range-picker.tsx`) and `useRange` (`_lib/use-range.ts`, over `_lib/range.ts`): a page's time range in the URL; `PageFrame`, `PageHeader` (`range`, the main `actions`, and `secondary` actions in a "⋯" menu, a `shown` one (Edit) a button from `sm` up and left out of the menu there (`useWide`); one off has `off`, its reason, as its second line in the menu), `Section`, `Tabs` with `TAB_ROW_HEADING` (a heading level with the tab bar), `ListFooter` (`(app)/_components`); `(app)/not-found.tsx`.

## `@magpie/auth`

Zustand store + two hooks:

- `useUser()` runs the `/v1/auth/me` check once per hook instance via a `phase` state machine, through the request funnel (so a lapsed access token is refreshed first). Returns `{ user, loading, error, failure }` (`failure` is the funnel's `reason` when the check errored). Distinguishes `unauthenticated` ("logged out") from transient failure ("don't know").
- `useRequireAuth(redirectTo)` waits for `loading=false` and redirects only when the funnel says `unauthenticated` (a 401 or 403 that a refresh could not resume), never on a failure. Preserves the current URL as `?next=...`.

Cross-tab sign-out is not propagated; a page reload re-runs the `/me` check.

## Async/await over promise chains

Default to `async/await` in components and hooks. `useEffect` callbacks can't be async themselves, so the pattern is an inner async function + a `cancelled` flag:

```ts
useEffect(() => {
  let cancelled = false;
  async function load() {
    try {
      const x = await someAction();
      if (!cancelled) setX(x);
    } catch (err) {
      if (cancelled) return;
      // handle
    }
  }
  load();
  return () => { cancelled = true; };
}, [deps]);
```

## Independent reads run together

Reads that don't depend on each other start together and are awaited together (`Promise.all`), in a route and in a client alike: a page waits for its slowest read, never for the sum. A read that needs another's answer (the summary's `setup` decides whether the watches are read) starts as soon as that answer is in and is awaited with the reads that follow, never on its own before them (`(activity)/page.tsx`).

## State-machine values

(Cross-cutting rule from root `AGENTS.md`, restated for TS clarity.)

Phase / status values get a `const` object + derived union type from the start. Never bare string literals in match arms or status checks:

```ts
const PHASE = {
  CONFIRM: "confirm",
  COMPLETING: "completing",
  COMPLETE: "complete",
} as const;
type Phase = (typeof PHASE)[keyof typeof PHASE];
```

## Env

- `NEXT_PUBLIC_API_URL` is **required in production**. `resolveApiBase()` throws if missing. `/` (`SAME_ORIGIN_API`) means the API is on the page's own origin: the browser calls `/v1/...` on whatever address served the page. The self-hosted app image (`apps/app/Dockerfile`, published as `openmagpie-web`) is built that way, behind the install's proxy, so it names no host.
- `API_INTERNAL_URL` (server-side only, read at runtime) is how the Next server itself reaches the API when the public origin doesn't work from inside its network, e.g. `http://core:8000` in Docker Compose. Unset, server-side fetches use `NEXT_PUBLIC_API_URL`; with `NEXT_PUBLIC_API_URL=/` it's required (there's no origin a server can use), and without it the funnel throws, so every page fails (the middleware's instance read goes through it). Never handed to the browser.
- `NEXT_PUBLIC_API_VERSION` is the prefix string (default `"v1"`); keep in lockstep with Django's `API_VERSION_PREFIX`.
- `NEXT_PUBLIC_SITE_URL` is the CURRENT app's own origin, **bare (scheme + host, no path)**, used for canonical / OG / sitemap / feed (`siteMeta.url`). For the blog set it to the bare apex (`https://openmagpie.ai`), NOT `.../blog`: the blog composes its `/blog` URLs in code via `blogBaseUrl` (which prepends `BLOG_BASE_PATH`), so a value carrying `/blog` would double-prefix. It's stripped defensively, but keep it bare.
- `NEXT_PUBLIC_MARKETING_URL` / `NEXT_PUBLIC_APP_URL` / `NEXT_PUBLIC_BLOG_URL` are the **bare origins** of the sibling apps, for cross-app links (`origins` in `api-utils/src/site.ts`). Each are **required in production** for the origins an app actually links to: `resolveOrigin()` throws at build if one is missing (the same fail-loud contract as `NEXT_PUBLIC_API_URL`), rather than baking in localhost. Dev falls back to the ports (3000 / 3001 / 3002). In prod marketing + blog share the apex (`https://openmagpie.ai`) and the app is on its subdomain (`https://app.openmagpie.ai`); the blog's `/blog` segment is appended by `BLOG_BASE_PATH` (see `blogLinkUrl`), so keep these bare origins and never bake `/blog` into `NEXT_PUBLIC_BLOG_URL`.
- **No deployment-mode build var.** Hosted vs self-hosted is the server's `OPENMAGPIE_DEPLOYMENT` setting, read at runtime from the public `GET /v1/instance` by the app's middleware (`getInstanceInfo()` in `@magpie/api-utils`: held in module memory for 60s per worker, 2s timeout, an unreachable API counts as self-hosted; branch with `isHosted()`, never the raw value). When hosted, the middleware rewrites every page to the static `/self-host` page (URL kept), so no page fetches the mode itself and the auth pages stay static. Self-hosted: the middleware gates on the session cookie, so a self-host with the app and API on sibling subdomains needs core's `AUTH_COOKIE_DOMAIN` set to the parent domain, or page requests never carry the cookie to the app (core refuses to start without it; see `common/session_scope.py`).
- `ASSETS_URL` (used by `apps/email-render`) is the public base for brand image URLs baked into emails — the recipient's mail client fetches them, so it must be publicly reachable. Defaults to the marketing site; dev sets it to `http://localhost:3000` (see the `web` service in `docker-compose.yml`). Set it in prod to wherever `/brand/*` is served.
- `NEXT_PUBLIC_POSTHOG_KEY` enables PostHog analytics in **all three apps (marketing, blog, app)**. Public / build-time (inlined into the client bundle), so it's a plain build var, not a secret. **Optional**: without the key, analytics is a complete no-op (posthog-js never loads and nothing is tracked). posthog-js lives in `@magpie/ui` (lazy-loaded, code-split); each app renders `<AnalyticsInitializer />` in its `Providers`, which captures **pageviews** (on load + App Router client nav) and **autocapture** (clicks / inputs) for anonymous visitors, powering Web Analytics + trends + paths. Use `track(event, props)` for custom events (e.g. `install_command_copied`) and `identifyUser(user)` on session load in the app to tie events to a logged-in account. NOTE: the three apps deploy as **separate Workers**, so set the key on **each** build, else that app tracks nothing. (This is the client-side product/marketing analytics; it's independent of core's server-side opt-in telemetry.)
  - `NEXT_PUBLIC_POSTHOG_HOST` (default `https://us.i.posthog.com`) is the ingestion host. Point it at a **first-party reverse proxy** (e.g. `https://a.openmagpie.ai`, a `DNS-only` CNAME to PostHog's managed-proxy target) to serve analytics from your own domain.
  - `NEXT_PUBLIC_POSTHOG_UI_HOST` (default `https://us.posthog.com`) is the real PostHog app, kept separate from the ingestion host so the toolbar + "view in PostHog" links still work when ingestion rides the proxy. Use the EU hosts (`eu.i.posthog.com` / `eu.posthog.com`) for an EU project.
  - **URL privacy (deliberate)**: a `before_send` hook (`scrubEvent`) reduces the query string on every URL an event carries down to `ANALYTICS_QUERY_ALLOWLIST` (utm + attribution params), so sensitive query params (the app's `?next=` redirect targets, token-bearing links) are dropped before send. It covers the page URL + referrer, the session-entry URL + referrer (stamped on every event), the person-property bags (`$set`/`$set_once`: both the `$initial_*` first-touch URLs and the unprefixed `$current_url`/`$referrer`), and autocapture click hrefs (`$elements` array, `$elements_chain`, and the top-level `$external_click_url` on cross-host clicks). Nested URLs in `$web_vitals`/`$$heatmap` are remote-config-gated + off by default (scrub them if you enable either). Extend the allowlist when you add an attribution param. **Scope**: this is a QUERY-STRING scrub only. A secret in a PATH segment (`/verify/<token>`) is NOT removed, so never route secrets through the path and expect analytics to hide them. Build the manual pageview URL from `window.location` (NOT `usePathname()`, which strips the blog's `/blog` basePath).
  - Autocapture records clicked-element **text**, not input values. On the authenticated app, add the `ph-no-capture` class to any element whose label is itself sensitive (or gate/disable autocapture there) if labels could carry account data.
