# App design

How the signed-in app looks. Measured from Stripe, PostHog and Clay (list,
detail, analytic and empty screens), so the app reads like the tools people
already use rather than like a template. Product-neutral: OpenBower can adopt
the same rules.

## Foundations

- **Type.** Inter (the app's `font-sans`) at 14px / 20px for everything that
  isn't a heading. Page title 24px semibold, tracking tight. Section heading
  16px semibold. Table headers, field labels and meta lines 12px. Poppins is
  the brand face only (`font-brand`: the wordmark), never UI text.
- **Two text greys.** `text-foreground` for content and names, `text-muted`
  for everything that describes it (meta lines, headers, labels). `text-faint`
  only for disabled or placeholder text.
- **One ground.** Page, sidebar and header share `bg-canvas` (white / ink);
  hairlines (`border-hairline`) separate regions. `bg-surface` is only for
  what floats or holds input: menus, popovers, fields, analytic tiles.
- **No shadows on content.** A container, when one is needed (an analytic
  tile, an input), is a 1px `border-hairline` box with a 6px radius
  (`rounded-sm`). Shadows are for menus, popovers and toasts only.
- **Radius.** 6px (`rounded-sm`) for everything in the signed-in app:
  buttons, inputs, nav items, tiles, tags, skeletons, empty states and
  panels. Only what floats (menus, popovers, toasts) is rounder. (The
  sign-in screens keep their own centered-card layout for now.)
- **Accent.** `text-accent` (signal at a readable step) for links that lead
  somewhere in the app (a detail's parent link) and the current nav item's
  icon. Names that link to a detail stay `text-foreground` and underline on
  hover.
- **Separators.** Space first, then a hairline. Between values in a meta
  line, a pipe (`|`) in muted text, the convention Magpie and OpenBower
  share (OpenBower's `LAYOUT.md`).
- **Counts.** `formatCount` ("1,093"), never a bare `toLocaleString()`: the
  server and the browser can have different locales, and "1,093" against
  "1.093" is a hydration error.

## Buttons

`Button` / `buttonClasses`: 32px (`sm`) beside a title or in a section, 36px
(`md`) in forms. `outline` is the default for page and section actions;
`primary` (the filled brand color) is the one main action of a page or form,
at most one per view; `ghost` for low-weight inline actions; `danger` for
destructive confirms.

## Status

`StatusDot`: a 6px dot and a plain word ("● Active"). The word carries the
meaning, the dot helps scanning. Tones: positive (healthy, running), neutral
(a state the user chose, like Paused), warning (degraded), danger (failing).
No pill backgrounds.

## Views

Three kinds of page, each with its own frame. Every page sits in `PageFrame`
(max width 6xl, 32px top) under a `PageHeader`.

**List** (Feeds, Watches): `PageHeader` with the title, a one-line description
and the page's actions on the right; a toolbar (search left, filters right)
only when the list needs one; then `Table`, full width with no container:
sentence-case 12px muted headers over a hairline, ~44px rows divided by
hairlines, the first column the record's name (foreground, links to the
detail), the rest muted. Mobile first, nothing dropped: below `md` the
metadata columns fold into a muted meta line under the name (`|` between
values), so a phone row says everything a desktop row does; only the columns'
layout changes. Under the table, a hairline-topped footer (`ListFooter`)
while more rows exist: how far through you are on the left ("50 of 1,093
sources", or "50 feeds" when the total isn't known) and an outline "Show
more" on the right. Once everything is shown the list simply ends (the page
or tab already carries the count), unless the end needs explaining: a feed's
items stop at its retention ("That's everything from the last 30 days. Older
items are cleared."). A list the app pages sends a cursor only when more
rows exist (the server reads one row past the page), so "Show more" never
loads an empty page; a list endpoint the app starts paging moves to the same
rule.

**Detail** (a feed, a watch): `PageHeader` with the parent as a link above the
title ("Feeds", sentence case, accent) and actions on the right. A record with
several big lists gives each its own tab (`Tabs`, one route per tab under a
shared layout, e.g. a feed's Items and Sources), and the Details column links
counts to them; a small related list stays a section. A drawer is for
inspecting one row without leaving its list, never for browsing a list. Then two
columns: the main column holds the tabs or `Section`s (16px semibold heading with an
optional count and action, a hairline under it, its rows divided by
hairlines), separated by space, never boxed; the right column is "Details", a
`DescriptionList` of label / value pairs (12px muted label, 14px value).
Below `lg` the columns stack with Details first (it comes first in the
document), its pairs spread two or three across so they stay short.

**Analytic** (Activity): a toolbar (time range, filters, "Updated 3m ago",
refresh) over a grid of tiles. A tile is a 1px hairline box, 6px radius, no
shadow, with a 16px semibold title, a one-line muted description, then the
chart or number.

## Forms and dialogs

- **Creating something with parts** (a feed and its sources) is a page
  (`/feeds/new`): the fields, then the parts, then Cancel and the one primary
  action at the bottom right, named for what it does ("Create feed with 7
  sources").
- **A short edit** (a feed's settings) and **anything that needs a yes** open
  a `Dialog` over the page. `ConfirmDialog` says plainly what happens and what
  can't be undone; a destructive action is the red button and keeps its verb
  ("Delete", busy: "Deleting…"). When the server refuses, the dialog says why
  and what to do (a feed in use names its watches) instead of a toast.
- **Fields** are `md` controls with their label above (`FormField`),
  `Select` for a short fixed list, `Textarea` for pastes. Errors sit under
  the field they belong to (the form checks what it can; the server's refusal
  is mapped back by `fieldErrors`); only an error that belongs to no field
  goes above the buttons.
- **Batches** (sources) preview before saving: each row with its verdict as a
  status dot ("New", "Already on this feed", "Can't add" + why), a tally
  ("28 to add | 2 already on this feed"), and per-row remove.

## Empty states

- **Inside a section or list:** `EmptyState`, a dashed 1px outline with one
  line saying what's missing and, when there is one, the action that adds it
  (a button once the form exists; until then, the CLI command).
- **A whole page:** `PageState` (icon, title, one sentence, one action).

## Times

`RelativeTime` ("3m ago", refreshed each minute, the exact time on hover) for
recency in rows and details; `LocalTime` for dates. Both render UTC on the
server and the reader's zone after hydration; never hand-format a time. A
moment expected ahead passes `pastLabel`: "Next poll" reads "in 2m", then
"Due now" once it is under a minute off or past, never "just now" or
"1m ago".
