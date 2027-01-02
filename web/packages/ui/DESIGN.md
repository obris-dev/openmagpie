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
  what floats or holds input: menus, popovers, a dragged step's copy,
  fields.
- **No shadows on content.** A container, when one is needed (a card, an
  input), is a 1px `border-hairline` box with a 6px radius
  (`rounded-sm`). Shadows are for menus, popovers, tooltips, toasts and a
  dragged step's copy only.
- **Radius.** 6px (`rounded-sm`) for everything in the signed-in app:
  buttons, inputs, nav items, tiles, tags, skeletons, empty states and
  panels. Only what floats (menus, popovers, tooltips, toasts, a dragged
  step's copy) is rounder; a chart's tooltip is the exception, a hairline
  box at 6px with no shadow (see "Charts"). Round on purpose: a status dot,
  the "+ Add a step" pill on the line between steps, and Activity's guide
  (its numbered circles, its progress bars, its placeholder rows' lines),
  with the halo around its current step in `signal-soft`. (The
  sign-in screens keep their own centered-card layout for now.)
- **Accent.** `text-accent` (signal at a readable step) is for text only:
  links that lead somewhere in the app (a detail's parent link), the
  guide's current step number. Fills and
  selection marks take the brand teal, `signal`, the same in both themes:
  a primary button, the open tab's underline (`tabClasses`, Activity's
  figures), a selected step's number, the guide's done steps, the Entered
  figure's bars, the range picker's days, the line that adds or drops a
  step between steps, the current nav item's icon. Names that link to a detail
  stay `text-foreground` and underline on hover. A row that is itself the
  link (a watch's steps, a step's runs, a run's journey) doesn't underline:
  while its link is hovered (not something else in it, like a run's title
  that leaves the app), it tints with a soft wash (`wash` at 60%: 3% ink on
  light, 6% paper on dark), a little wider than its column and inside its
  hairlines, so nothing moves. The selected row of such a list (the run
  being read, in its journey) holds that tint and isn't a link (you're
  there already), and its number fills with the brand teal (`SELECTED_ROW`,
  `StepNumber`'s `current`).
- **Icons.** Heroicons' outline (one it lacks drawn at its stroke,
  `WebhookIcon`), muted, the brand teal on the current item. Another
  service's own mark (Slack in Settings' sidebar) is the file from that
  service's media kit, in its own colours, never one drawn or recoloured
  here (`SlackIcon`).
- **Leaving the app.** A link to another site (a post on its source) opens
  in a new tab and starts with the outbound icon (`OutboundLink`: Heroicons'
  arrow out of a square, muted, before the first word): the first thing you
  see, so it reads as leaving before the click, and it never wraps alone
  onto a line or falls off a clamped end. A screen reader hears "opens in a
  new tab". It is only as wide as its text, so the empty space beside a
  short title doesn't leave the app. A title cut at two lines clamps on the
  link itself as an inline box (`OutboundLink`'s `clamp`), never on a line
  around it: that line's clip would cut the link's focus ring.
- **Opening a new tab inside the app.** Anything that opens a new tab
  carries the same outbound icon, before its words: a link ("Edit in
  Settings", `OutboundLink`) and a menu choice alike (a `Select` option's
  `icon`, with a line under it saying so: "Opens Settings in a new tab").
- **Separators.** Space first, then a hairline. Between values in a meta
  line, a pipe (`|`) in muted text, the convention Magpie and OpenBower
  share (OpenBower's `LAYOUT.md`). A meta line that can wrap uses `MetaLine`,
  so a wrapped line never starts with a pipe; a count keeps its words
  (non-breaking spaces: "394 filtered out"). It clips only its sides, each
  4px out from the text, so a linked item's focus ring and hit area stay
  whole at either end.
- **Touch targets.** Controls are 44px on a phone by their own size: header
  buttons (`HEADER_BUTTON_CLASS`, 40px), menu items, and tabs (44px tall).
  A small link set in a line of text (a step's counts) gets an invisible
  hit area of at least 24px instead (`TOUCH_TARGET`, WCAG 2.5.8's minimum),
  so its text and the layout don't move; 44px there would cover the line
  above when the line wraps. A link over another link (a count over its
  row's stretched link) sits above it (`z-20` over `z-10`). Not every link
  has it yet: new ones in a line of text should.
- **Tabs that don't fit** scroll sideways in one row, never wrap or fold
  into a menu: every tab and its count stays a swipe away. The open tab is
  scrolled into view, and an edge with more tabs past it fades under a
  chevron (Heroicons) that scrolls the row. A tab's focus ring is drawn
  inside it, so the scroll box can't clip it.
- **Tabs over one list** (a step's outcomes, `?outcome=`; Activity's
  figures, `?stage=`) switch in place:
  a click changes only the URL's query, so the page keeps its scroll and
  only the list reloads (Back, Forward and a copied link still work). Tabs
  that are their own pages (a feed's Items and Sources) navigate. On a
  stacked layout a page opened on a chosen tab scrolls to the tab bar.
- **Counts.** `formatCount` ("1,093"), never a bare `toLocaleString()`: the
  server and the browser can have different locales, and "1,093" against
  "1.093" is a hydration error. Where a count stands on its own (a step's
  counts, tab counts, a record's Details: Feeds, Steps, Sources, Watches),
  `CompactCount`: every digit up to 9,999 ("4,821"), then compact ("12K",
  "1.2M"), the exact number on hover and for screen readers. Not from 100:
  people compare these numbers against the list behind them. A count inside
  a sentence ("Removed 12 sources", "50 of 400 runs") stays exact.

## Buttons

`Button` / `buttonClasses`: 32px (`sm`) beside a title or in a section, 36px
(`md`) in forms. `outline` is the default for page and section actions;
`primary` (the filled brand color) is the one main action of a page or form,
at most one per view; `ghost` for low-weight inline actions; `danger` for
destructive confirms. A destructive action that only opens a confirm (Delete
in a header, in a "⋯" menu) is outline or plain with red text
(`text-danger`), not a filled red button: the red fill is the confirm's. A
button's label is fixed: it says what it does ("Create feed", "Save
changes", "Resync"), never a live count that changes as the form does; the
busy state swaps the verb ("Saving…").

**Split buttons** (`SplitButton`): when one action has a common way and
others (a paused watch's Start, which can also start with earlier posts; a
paused feed's Resume, which can also resync), the
button does the common way in one click, and a chevron joined to it opens a
menu listing every way, the common one first. Each item has a second line
saying what it gives ("With new posts from now on"); an item that can't be
done now stays in place, off, its reason as that line ("Add a step first").
An item that needs more opens a dialog asking only that ("Start with earlier
posts…", then "How long ago"; "Resume and resync from…", then the resync
drawer), the problem under the field.
After the main action, the focus moves to the button that replaces it
(Pause).

## Focus

- **One focus ring, from one global rule** (`:focus-visible` in
  `@magpie/tailwind-config`'s theme): a 2px outline 2px outside the
  element, in the `focus` role (a darker teal on light, a lighter one on
  dark). Components don't style focus themselves, so it never switches
  between the browser's blue and the brand's teal. The exceptions only move
  the ring, never recolor it (always `outline-focus`): a field draws its own
  (`fieldClasses`), a link stretched over a row draws it round the row, and
  a tab inside its scrolling row draws it inside the tab.
- **Never clip it:** nothing that takes focus sits in an `overflow-hidden`
  box that would cut the ring off; a row that has to scroll (tabs that
  don't fit) draws its items' rings inside them instead.

## Status

`StatusDot`: a 6px dot and a plain word ("● Active"). The word carries the
meaning, the dot helps scanning. Tones: positive (healthy, running), neutral
(a state the user chose, like Paused), warning (degraded), danger (failing).
No pill backgrounds.

Where several states are counted at once (a section of sources: 1 needs
you, 24 ready, 1 duplicate), each is an icon and its count, the words on
hover and for screen readers: a warning triangle in the warning color, a
check in the positive color, a muted minus. A problem's count stands out
(warning color, medium weight); the rest stay quiet.

## Views

Three kinds of page, each with its own frame. Every page sits in `PageFrame`
(max width 6xl, 32px top, left-aligned against the sidebar, never centered)
under a `PageHeader`; a list page uses its narrower
`list` width (4xl), so the header and its actions, the table and its footer
share one edge and a row stays one easy eye movement across however few its
columns.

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

**Settings** opens from the account menu, never the left nav, and on its
pages the sidebar holds Settings' own areas instead of the app's, grouped
under small headings ("Sending: Webhooks"), with "Back to app" first
(Linear's pattern; the same `Sidebar`, given other sections). `/settings`
opens its first area, so the menu's link always lands on a real page. Each
area is titled by its name ("Webhooks"), or by its own title when its name
reads only under its group's heading (LLM | Connections: "LLM
connections"): a list page for what the account
keeps several of, a status page for a connection (see A connection's page
below). A record that is
mostly its form (a saved webhook, a saved signal) has no page of its own: its
name opens its Edit drawer, and the one thing it has beside the form (its
Used by) is a tab of that drawer (see Forms and drawers).

**A kind of connection the account keeps several of** (Settings | LLM |
Connections, titled "LLM connections") is a list page: name, address, status
and default model, the default marked by a quiet "Default" tag beside its
name (a hairline box, muted 12px, never a filled pill). Its status is a
`StatusDot` from the last check, never a call made by opening the page:
"Reachable" (positive), "Problem" (warning: it answered but refused a
setting, what it said on hover), "Can't reach" (warning, why on hover), and
"Not checked yet" or "Checking…" (neutral, the latter while its Check now
runs). A kind whose service has accounts (a Slack workspace) shows the one
its last check reached in a column right after the name, headed by what the
service calls one ("Workspace"). A status that couldn't be read says so
above the table, with Retry. A row's ⋯ holds Edit, Make default (off on the default, "Already the
default"), Check now and Delete; Check now says how it went in a
notification. The default can't be deleted while others are left: its
Delete opens a dialog saying to make another the default first, with only
Close. Its drawer's "Check connection" asks the service without saving
("Connection works", "Check failed") and turns Default model into a pick of
what it serves, offered while the address and key are the ones it checked
(changed, it's typed again until the next check). It needs only the address: a new connection's drawer shows
Name, Address and API key with "Check connection" as its button, and the
rest (Default model, the default checkbox, Advanced) with "Create
connection" once a check reached it. Each time the address box is left,
its hint is read again and then kept while it's typed in (it never changes
under the cursor); it says what usually goes wrong with one like it: a local host
on `https://` or a hosted one on `http://` (just "Did you mean http://?",
a button that switches it; the scheme is never switched for you),
a local host with no port (the usual servers' ports), and Ollama's own
`/api`; none repeats the field's own hint.
It's read again too when the scheme is picked from the box's menu, and it
stays under a failed check's error, where its fix is wanted. A hint may
carry one action that fixes what it names; pressed, the focus goes back to
its box.
When a failed check found where the LLM answers (`answers_at`: the path,
the scheme or the usual port fixed), a `FieldCallout` under the Address
error says "Found one at <address>." with the parts that differ from what
was typed tinted, and one outline button, "Use this address", that fills the
box and checks it again. It stays while the box holds the address checked.
A hint line is a guess from the text; a callout is something a check found,
with the one action that applies it: a hairline box on the wash, its words on
the left (wrapping), the action at the right centered against them, no icon
and no colour of its own.

**Slack connections** (Settings | Sending | Slack) are such a list without a
default: name, workspace and status, a row's
⋯ holding Edit, Check now and Delete. Its delete says the Slack app stays in
the workspace.

**A connection whose app is made in another service** (a Slack app) starts
its New drawer with that service's steps, numbered, in a hairline box above
the fields. The first is a button that opens the service in a new tab with
our settings filled in (the outbound icon), so nothing is copied by hand;
the rest say what to copy back and what to do there after. An edit has no
steps.

**A connection's page** (Settings | OpenBower) says whether the account is
connected in a status line under its title, a `StatusDot` and `MetaLine`
("● Not connected | Connect", "● Connected | openbower.example.com |
Manage"), whose last item is the one action it needs: Connect or Manage,
each opening the connection's drawer. The drawer checks the key with the
service before it saves (a refusal under the box it's about); Manage shows
the saved key as "Saved" with Replace, offers "Check key" on the left of
the button row (what it found is a notification, as a test's is: "Key works", "Check
failed"; a failed check's words go under the box it names, as a refused
save's do, and the notification only says it failed), and Disconnect at the end of
the form as red outline text, which asks in a `ConfirmDialog` first, naming
what's deleted and that the key still works in the service ("The API key
saved here for OpenBower is deleted. It still works in OpenBower."): not
"can't be undone", since entering the key again reconnects. The
status line changing is the confirmation: no toast. The drawer keeps the
connection it opened on. The page reads the connection again when another
tab changes it (a `BroadcastChannel`) and when its tab is shown again (the
CLI, another browser); a save or check that finds it changed meanwhile
(disconnected, or connected, elsewhere) closes the drawer and says so in a
toast, since that change wasn't made here.

Below the status line, what the account saved there (Settings | OpenBower's
signals) is a list like any other (name, then its columns, a "⋯" with Edit
and Delete; the columns fold under the name below `md`), read in the browser
so a list that can't load never takes the connection with it, and again when
its tab is shown. Its two creates sit in the page header: New signal
(primary, on or off: made in OpenBower), which needs the connection, so
until then it stays in its place, off, with "Connect OpenBower to create
one" right under it; and Import signal (outline, always on: an existing one
by its URL). The
empty list offers both, as the header does, when connected, and Import signal
when not. New
signal's drawer is a name and its columns (Column | Type, a row each, "+ Add
a column" its last row); Create signal ("Creating…") makes it, and when
OpenBower doesn't answer the footer says the signal may have been made and
to check before trying again, never a plain "try again". A name taken
meanwhile (another tab) is saved as the next free one, and a toast says so
("Saved as Hiring leads 2"). Import's
drawer asks for the webhook URL first, then the name, and Import signal (its
button named as the header's, "Importing…" while it saves) reads
the signal's columns as it saves (no separate read step); a URL that isn't a
signal's is refused under its box, OpenBower not answering in the footer
("OpenBower didn't answer. Try again in a minute."). Editing one sends only
what changed: the URL through `SavedOr` (Replace), the columns read-only with
Refresh columns at the list's heading, what it found in the hint's place
("Columns are up to date.", "2 columns changed."). One deleted elsewhere closes the drawer with a
toast. An edit's drawer has tabs, Settings and its Used by (the watches with
a step that sends to it), as a saved webhook's. Its delete says what stays
("The signal stays in OpenBower; only the copy saved here is deleted."), and
checks when it opens, as a webhook's: one a step sends to lands on "This
signal is in use" with the watches in the way and Close.

**Acting on rows.** A record's own actions (Edit, Delete) sit in a "⋯" menu
at the end of its row (`Dropdown`), so a list never needs a detail page to
rename or delete. Actions on several rows appear once rows are selected (a
checkbox column): "2 selected | Clear" on the left, the actions on the
right, and until then one muted line saying what selecting is for. When the
whole page is selected and more rows exist, "Select all N" reaches past the
page. No action buttons on every row. An action the record's state rules out
stays in its place, disabled, with a muted reason saying what brings it back
("Add a source first"), tied to it with `aria-describedby`: in a menu, the
reason is the item's second line. A selection's action that no selection can
take while the record is in that state (Resync on a paused feed) is left out
instead. Never a disabled button with no visible reason (a
tooltip doesn't reach phones; one may add the reason on top: a `Tooltip`,
shown on hover and on focus, around an `aria-disabled` button a mouse and a
keyboard can reach, never a native `title`, which a keyboard never sees), and never a button that just
disappears. Three exceptions: the selection's action above, and two more. An action whose answer can change behind the
page (another tab edits a watch): deleting a feed watches read, or a saved
webhook or signal a step sends to, stays enabled, and its dialog checks when
it opens, landing on the refusal when it's still in use (see Forms and
drawers). And an action the row's own place rules out, its reason in sight
in the list itself: the first step has no Move step up and the last no Move
step down (see "Editing a watch's steps").

**Detail** (a feed, a watch): `PageHeader` with the parent as a link above
the title ("Feeds", sentence case, accent) and actions on the right (a time
range the page's numbers cover goes first, in `PageHeader`'s `range`). A
page's actions are its main one (`actions`: a feed's Pause / Resume, a
watch's Pause / Start, as a watch made in the app starts paused, before it
has ever run; a paused watch's Start and a paused feed's Resume are split
buttons, see Buttons) and its
secondary ones (`secondary`), held in a "⋯" menu after the main action at
every width: plain ones first, then a divider and a destructive one (Delete)
last, never a stray tap from Pause. The one a page uses most (its Edit,
`shown`) is a button before the main action from `sm` up and joins the menu
on a phone. On a phone the title takes its own line, never cut short, and
one row sits under it: the range on the left, the main action and the "⋯"
on the right, so the header stays two lines however many actions a page
gains. Header buttons are
40px tall on a phone (`HEADER_BUTTON_CLASS`), menu items 44px. A record with
several big lists gives each its own tab (`Tabs`, one route per tab under a
shared layout, e.g. a feed's Items, Sources and Watches), and the Details
column links counts to them; a small related list stays a section. A drawer
is for inspecting one row without leaving its list, or for a form (see Forms
and drawers), never for browsing a list of its own; a short list beside a
form (a saved webhook's, signal's or LLM connection's Used by, its rest read in place) is a tab
of the form's drawer. Then two columns: the main column
holds the tabs or `Section`s (16px semibold heading with an optional count
and action, a hairline under it, its rows divided by hairlines), separated
by space, never boxed; the right column is "Details", a `DescriptionList` of
label / value pairs (12px muted label, 14px value). Below `lg` the columns
stack with Details first (it comes first in the document), its pairs spread
two or three across so they stay short.

The header's actions sit level with the title, not the parent link: the
parent link is its own line above, and the buttons' tops meet the title's,
so a line appearing under the title (a description) never moves them. The
"Details" heading and the tab bar share one height (`TAB_ROW_HEADING`), so
their hairlines meet in one line. Every tab's content starts 16px under the
tab bar (`Tabs` keeps the gap, the same Details leaves under its heading); a
tab adds no top space of its own, so a list's first row and a table's header
row drop their top padding (`first:pt-0`, `pt-0`) and line up with the
first Details label.

**A chain** (a watch's steps) is a numbered list, the numbers being the
order each post runs through it: per step its label, a muted meta line of
facts (`|` between), and its body (a filter's criteria, a delivery's target,
extract's fields as chips). How each kind of step reads comes from one
registry (`watches/_lib/steps/`, one file per kind), typed over the
contract's kinds, so a new kind can't ship without saying how it reads; a
plugin's step shows its kind and the server's summary. The whole step row
opens its own page: the label's link stretches over the row, so it is one
link per step for a screen reader (named "Step N: Label") and one large tap
target. The cost is that a step's text (its criteria, a URL) can't be
selected on this page; its own page shows the same text, selectable, in
Details. Anything else clickable on the row sits above the stretched link.

Under each step, what its runs came to, in its kind's own words: "18 passed
| 394 filtered out | 0 failed | 3 waiting" (a bold count, a lowercase word,
`|` between). Words, not the icons of a section's state counts: each kind
names its outcomes differently (passed, extracted, delivered), which an icon set
can't carry. Every outcome the kind produces shows, zeros included; one it
doesn't produce today (a skipped run) shows only when it happened. Finished
outcomes cover the page's time range (the header's range picker, below);
"waiting" is the queue as the page loaded
(runs not finished yet), whatever the range: it doesn't refresh on its own
until a later change gives it a reload or polling. Each count is a link to
that outcome's tab on the step's page, so a number and the runs behind it
are one tap apart.

**Time range.** A page whose numbers cover a range (a watch's Steps tab, a
step, Activity) has one range picker in its header, before the actions: a button naming the
range ("Last 7 days", "Last 36 hours", "Dec 1 to 7"; a calendar icon, cut
short with an ellipsis), opening one popover. Its left column holds the
presets (Today, Yesterday, This week, Last 24 hours, Last 7 days, Last 30
days), each applied as it's clicked, and a "Last [N] [minutes | hours |
days]" row; its right a month calendar (react-day-picker in `RangeCalendar`,
on the theme's roles: a range is a band with filled ends, today is outlined,
days after today can't be picked) with optional start and end times; its
footer the exact range about to apply, Cancel and Apply. A day range runs
from its first day's start to its last day's end; one reaching today runs up
to now. Days are worked out in the reader's own time zone. The range lives in
the URL (`?since=` / `?until=`, none the last 7 days), so every link the
page builds (counts, tabs, a run, the next step, back to the watch) keeps
it, and a reload or a copied link shows the same range; the page reads its
numbers for that range on the server, so they're right from the first paint.
A range reaches back a year at most (the calendar stops there, and the server
refuses an older start), and a link the picker couldn't have made (a
hand-edited one) reads as the last 7 days. A "Last N" range is measured from
when each page loads. When the button's label drops detail (a
time of day), the exact range is the line under the title ("Dec 7, 9:00 AM
to 5:30 PM"). An empty tab ends with the range as a phrase ("No runs passed
from Dec 1 to 7"). Resyncing a feed is a different job (one point in time)
and keeps its drawer form, one step: choose the time and press Resync, with
no preview, and the toast says where the sources went ("2 sources collect
posts again | 1 source is already there"); it shares the same time-zone
math. On a running feed Resync from… is in the "⋯" menu; on a paused feed
it's "Resume and resync from…" in Resume's menu: the same drawer, whose
"Resume and resync" resumes the feed and resyncs it in one step, with no
toast: Resume turning into Pause is the confirmation (see Toasts). Either is off on a feed with no sources ("Add a source first"),
the reason its second line, the label dimmed and the reason not. On the
Sources tab it's among the selection's actions while the feed runs; on a
paused feed the selection offers Remove only.

**Editing a watch's steps** happens on the watch page (and a step's own page
offers Edit and Remove step; see "A step's activity"), not in a separate edit
view. "+ Add a step" sits on the line where the step would go: above the
first step and between any two (shown on hover or keyboard focus; not on a
phone, which has no hover, where a step's menu has "Add step above" and "Add
step below", opening the same kinds in a dialog), and quietly after the
last; a watch with no steps shows it as the empty state's button. It opens a menu of the step kinds, each
with a line saying what it does; a kind without a form yet is listed greyed
with "Not available yet". Picking one opens that kind's drawer, empty, and
saving adds the step at that place. A link can ask for one at the end of
the chain (`?add=`, from Activity): `step` opens the menu as a click would,
`filter` the filter's drawer, `delivery` the kinds that deliver in a dialog;
the address then drops the ask. Edit on a step opens the same drawer,
filled, and saving keeps the step's id, so its runs and counts carry on; a
step whose kind has no form shows no Edit (never a disabled one without a
reason). A saved step the form can't show in full (a setting newer than the
app, or settings that didn't come) opens to a line saying so, naming what
it can't show, with no Save: a guess would change or drop them on save. Each kind's drawer comes from one form registry, keyed by kind like
the read registry, so a new kind fails the type check until it's listed.
A step's menu reads Add step above, Add step below, Move step up, Move step
down, Remove step: each item names the step, the same shape throughout. A
move it can't make (up at the top, down at the bottom) isn't offered: its
place in the list is the reason, in sight ("Acting on rows"). A move
shows and saves as it's made, with no toast (the new order is the
confirmation, and a screen reader hears where it went: "Step 2: Log is now
step 3"), and the focus stays on the moved step's ⋯; one made while
another saves counts from the order on screen and waits its turn, and the
page reads again once the last is answered. A move from a list that's out
of date (another tab moved the step first) is refused rather than sent
somewhere else, and the list reads again. A step is also dragged by
mouse, at any width, from anywhere on its row but its own controls (Edit,
its menu, a count's link, the line that adds a step, which keep their
clicks): the row shows the grab hand rather than a link's pointer, and on
hover its number gives way to a grip (a watch's only step has neither: it
has nowhere to go). A press that moves turns into a drag;
one that doesn't still opens the step, and one with a modifier key is the
browser's (a new tab, the link's own menu). A copy follows the pointer just
below and right of it while its own place dims, the rows don't move, and
the teal line the add points use marks where it would land, the one
nearest the pointer; letting go saves (and never opens the step), letting go
well off the list or pressing Escape puts it back. A touch screen doesn't
drag (it scrolls and taps): it and a keyboard move a step from its menu,
and the grip is hidden from a screen reader. A step takes values only from
steps above it, so a move that breaks that is refused: the step goes back
(with any move made after it), the error toast names which step takes
values from which and says changing what it sends comes first, and the
steps in the way are tinted red until the toast closes. A step's own page
offers no move: the order shows on the watch page, so that's where it
changes.
Remove step is in each step's menu, and its confirm says what goes with it
("Its 4 waiting posts won't be processed. The steps after it move up.").
A watch holds at most 128 steps; at the cap the add points give way to a
muted "At most 128 steps".

**A list inside a step** (an Extract's fields) is one bordered list read
like a table: the column names in its first row, a row per item with its
parts side by side and a hairline between them, the boxes frameless inside
it (the focus ring drawn in the cell, a red one when wrong), a long part
growing from one line as it's written. Parts run in the order they're
thought of, left to right: an Extract field's description (what to look for)
first and wide, then its name (what to call it), in a narrow column. On a
phone each row stacks its parts with no line between (the rows' lines mark
the items) and has no header row. At every width an empty box says what goes
in it, as a short phrase, never a sample value ("What to call it", "What to
look for in the post"): a field's name labels what's found, not something in
the post, and the header alone doesn't say so. A hint under the list's
heading says once what a row's parts mean (above the list, not under it,
where a long list would put it far away), so it stays there once the boxes
are filled; the list's own error takes its place. An action on the whole
list (a signal's Refresh columns) sits at the right of the heading and its
hint, centred on the two (`ListGroup`'s `action`), never wedged between the
hint and the list; what it found takes the hint's place. A × on each row (on Extract's,
but the only one: an Extract needs a field), always visible (faint until hovered), as
Batches has it, and "+ Add a field" as the list's last row, full width,
which focuses
the new row; at the cap it gives way to "At most 64 fields". A name that
becomes a key (a field's result key, letters, digits, `_` and `-`) takes
what people type and, when the key differs, says under it what it's saved as
("Saved as company_name", GitHub's pattern): nothing changes as they type.
Every name typed in the app, new or changed, gets one style, lower case with
`_` ("Company" is saved as `company`), so a payload's keys read alike; a
saved name left as it was keeps its key (one the CLI saved as `Company`
too), so what reads it isn't broken by an edit. An error lands on its row.
A list whose rows say where a value comes from (a delivery step's, Log's or
Webhook's: From, then Name) adds a row from "+ Add a field", a menu of what
the step can take (the post's fields under "The post", the outputs of each
step above it under its "Step 2: Extract": a step takes values only from a
step above it), only what isn't in the list yet; a row's name starts as its
field's. A row's From is read out with its name box and its ×, so two
"company" rows are told apart. A new Log or Webhook step starts with the
post's title and url (every post has them), sent in batches every 15
minutes (Log and Webhook share one list, `InputMapField`; every delivery step
shares one cadence, `CadenceFields`; an OpenBower step's list is its signal's
columns, below); anything else, another step's output among them, is added
from the menu; with every row removed the list says what it then sends,
"The whole post", plainly: no aside about what it leaves out (a
parenthetical caveat in the copy reads as confusing), and never "every
field", which would read as including what other steps found. The step's
card and Details say it the same way ("Logs the whole post"). Delivery is
"As each post comes" or "In batches", the read view's words, from one
source.
A saved webhook's drawer (Settings | Webhooks) is a Webhook step's target
with a Name above it, and "Send test" on the left of the buttons: what
came back is a notification (Toasts), never a line in the footer.
A Webhook step starts with **Send to**: the account's saved webhooks (each
with its host), then "New webhook" and "A URL for this step only", each with
a line under it. A saved one shows its host and "Edit in Settings" under the
choice, and the step's own URL, Authentication and Advanced go away. Making a saved thing
from inside a step never stacks a drawer over the step's: "New webhook"
opens Settings | Webhooks in a new tab with its New drawer open, the step
staying as typed; saving there picks it in the step (the tabs tell each
other), and coming back to the step's tab reads the list again. A Webhook
step's drawer has "Send test" too, adding or editing: it sends what the
step would send, and what came back is the same notification.
A new OpenBower step starts with no signal and sends in batches every 15 minutes, like every new delivery step.
Its **Send to** lists the account's saved signals (each
with its column count), then "New signal", then "Import signal", which opens Settings |
OpenBower in a new tab with Import open and picks the signal saved there,
as New webhook does. There's no URL of its own: a step sends to a saved
signal (New signal saves the one it makes). **New signal** is the one exception to making a
saved thing in Settings: a signal's columns come from the step, which knows
what it sends. Picked, "Made in OpenBower when you add the step" sits under
Send to ("save" on a saved step: the drawer's own button), and its starting
columns are the server's (the outputs of the steps before it, then the
post's title and url), read from the connect's dry run with the name it
would be saved as (the watch's, numbered when taken). Then Signal name, and
Columns as From | Column | x: what fills each column fixed (remove it and
add another to change it), its name editable, its type beside it, read-only
(the server derives it from the source); "+ Add a column" lists the rest of
what the step can send, grouped as a From picker is, Add all in each group.
The name, the columns and Delivery show together once the starting columns
are read; until then, or when OpenBower isn't connected ("OpenBower isn't
connected | Connect", Connect opening Settings | OpenBower in a new tab; a
key OpenBower stopped taking: the server's words and Manage) or the read
failed (with Retry), that one line stands alone, and Add step stays on,
moving the focus to it (a save answered "not connected" moves it there
too). Not connected, the line has Check again, and checks
on its own when its tab is shown again or another tab changes the
connection; once connected, the name and columns come back as they were
typed. Saving makes the signal in OpenBower, saves it in Settings, then the
step pointing at it. A save that went out and failed (no answer, or
OpenBower's error) may have made the signal: the line above the buttons
says so and to check before trying again, since a retry could make a
second one. A signal made and saved
whose step wasn't (another change won the race) leaves Send to on that saved
signal, its columns filled, and the line above the buttons says so in the
drawer's words ("Hiring watch was made in OpenBower and saved, but the step
wasn't. Add step to save it."), muted, not an error: saving again saves only
the step. Send test is off until the signal is made: `aria-disabled`, with
a `Tooltip` ("Send a test once the signal is made") on hover and focus, and
tied with `aria-describedby` to the line under Send to, the reason everyone
sees, a phone included. Once a saved signal is picked, "N columns | Edit in
Settings"
sits under it and **Columns** follows: a row per column the step fills,
From | Column | x, the column (its label, its type under it) fixed and its
From picked on the row ("Choose a field" until then). "+ Add a column"
lists only the signal's columns no row fills, searched by their names, with
"Add all N columns" last (it adds what the search shows, up to the step's
128); an added Text column's From is preset when a field, or an earlier
step's output, matches its label or key by name. A column of any other type
starts on "Choose a field" for the person to pick: a guess OpenBower refuses
fails the whole push, and Magpie leaves checking a value's type to
OpenBower. "Refresh columns" sits
at the list's heading, what it found in the hint's place ("Columns are up
to date.", "2 columns changed."), a failure there in red. A row whose
column the signal no longer has shows the key struck through and "Not in
<signal> anymore" on its row, muted (not an error), and still saves (OpenBower skips a column it
doesn't have). Picking another signal keeps the rows for columns it
shares by key. Its drawer has "Send test" too: one row, the post through
the step's columns, pushed to the signal (a real row each time); the
notification says how many rows OpenBower took ("Test sent: 1 row added"),
or that it refused them, in the step's words ("OpenBower refused the
rows.", never OpenBower's own text for a refused row, which echoes the
whole value), and names a column that went out empty because it comes from
another step.
A Webhook step's own URL comes first under Send to, then Authentication: a select (No auth,
Bearer token, Basic auth, API key, the words Postman and the webhook
gateways use) and, indented under it, only the picked kind's boxes: Token;
Username and Password side by side; Header name and Key side by side.
Nobody types a scheme or encodes anything: the server builds the header.
Switching kinds keeps what was typed in each. The method and any other
headers sit under Advanced, a Name | Value list like the rows above; on a
phone, where its column heads are hidden, each box has its own caption. A
saved secret never comes back: the URL shows masked
(`https://hooks.example.com/***`), a token, password, key or header value
as "Saved", each with "Replace", which empties the box to type a new one
and moves into it ("Keep the saved one" puts it back), so nothing saved is
half-edited. A renamed saved header asks for its value again. A header the
picked auth also sends (an Authorization header saved before Authentication
existed) says "Remove this" on its row, rather than the server refusing the
save with nothing pointing at it; with No auth it's still sent as saved.
A saved header left as it was isn't held to the form's name rules (the CLI
may have saved one with a space, or two names differing only in case): the
server took it, so it goes back as it came; renamed, the rules apply.
Settings that apply to the whole list (Extract's Instructions) are a main
field when they shape the job, with a hint saying what goes there rather
than in a row; only settings with a good default sit under Advanced.

A new watch is a short form (a name and its feeds,
added from a search box) that creates it paused and opens its page, so its
steps are added before it runs. Its name is renamed in place: clicking the
title, or the pencil beside it, turns it into a field (Enter or leaving it
saves, Escape keeps the old name), so a header keeps its buttons for actions.
Its feeds are changed from its Feeds tab (the same search box adds one, each row
has a remove, confirmed: new posts from it stop, and adding it back starts
from then). A watch reads at most 100 feeds; at the cap "+ Add a feed" gives
way to a muted "At most 100 feeds". A change made while another saves waits
its turn rather than switching the controls off (a control switched off under
the keyboard drops its focus).

**A step's activity** is its own page, not a tab: "Step N: Label" under the
watch (the parent link), its runs newest first and paged on a tab per outcome,
and Details with the step's settings and links to the previous and next step.
Its header carries the step's own actions, as a feed's page does: Edit (where
its kind has a form; the same drawer as the watch page, and the page re-reads
on save) and Remove step (the same confirm, then back to the watch, the page
being gone). Adding a step stays on the watch page, which shows the chain.
When the watch is paused, its status leads the header's range picker ("●
Paused | Last 7 days"), said once for the page rather than on each waiting run, and
what was waiting reads as held: the Waiting tab is "Paused" (the same runs
and count) and each unfinished run's status is "● Paused", a running one
included (it's finishing or stale, and the watch holds it either way). The
watch page's counts say the same: "3 paused" in place of "3 waiting" under
each step. One rule decides it everywhere: the chain is bound with the
watch's state, and a run's status comes from its bound step (`status`); the
count, tab and empty-tab words from `shownOutcome`.
Each run reads as a post: its title (linking out, so it underlines on hover;
"Untitled post" when the post has no title, "Post no longer stored" when it
was pruned), a meta line (feed | source | the run's time, named: "Processed
Dec 7, 10:08 PM", the exact minute in the reader's time zone, since the page's
range filters on it and the rows must line up with "Dec 1 to 7"; the year
only when it isn't this one; or "Queued 3m ago" for a run still waiting,
which no range bounds; the time one unbroken piece that wraps whole), one
line from the step kind
(a filter's score and reason, extract's values, a delivery's HTTP status, or
what a waiting run's status doesn't already say: "Running now"; on a step that
sends in batches, when the batch goes out, "Sending in 24m", since every
queued run goes out together; a retry, when it comes, "Retrying in 4m:
<error>"; once due, "Sending now" / "Retrying now"; on a paused watch, no send
or retry time, since none is true then: only a failure's cause), and its outcome as a dot
and a word in the kind's own words (Passed, Filtered out, Failed, Waiting),
the same outcomes as the watch page's counts. Waiting is neutral, not a
warning: a queue is normal. Internal words stay out of the copy: no "digest",
"backoff" or "window" on a run, and a delivery's cadence reads "As each post
comes" or "Every 1 h". The tabs are Processed, then the kind's outcomes in its
own words with their counts (the watch summary's, so they match the watch
page): Processed is every run finished in the page's range (named for what it
holds: not "All", since the queue isn't in it, and a backlog there would bury
the finished runs) (the queue is Waiting's, a tab away), so its count is the
sum of the finished tabs; a finished outcome's tab covers the range, Waiting
the queue; an outcome the kind doesn't produce today gets a tab only when
above 0. A tab is a query on the outcome's stable key (`?outcome=gated`), not
its word, which varies by kind. An empty tab says what it covers ("No runs
processed in the last 7 days", "No runs filtered out in the last 7 days", "No
runs waiting", or "No runs paused" on a paused watch's held tab). The rest of a run's row opens its drawer (a row that is the
link, like a step's row: it tints while hovered, the title doesn't).

**Many of a thing in a small space** (extract's fields, up to 64; what a
delivery sent): show the first few where they are, say how many more, and open
the rest in place ("Show all 8", "+4 more", "Show fewer"). Never a scroll box
inside the page: nothing shows it holds more, and on a phone it fights the
page's own scroll. The one exception is a selector the page reads from, kept a
fixed height so it never pushes what it narrows down the page: Activity's By
watch, whose half row shows it scrolls and whose count says how many it holds
(see "Activity"). A list the server pages (a saved webhook's or signal's
Used by, in its drawer's tab and its in-use delete) names the first few, and "Show all N" reads
the rest there, never a link to somewhere else. Used by is a row per watch,
with how many of its steps when more than one ("Hiring watch | 2 steps"): the
watch is what you open to change them. Long text in a drawer (the line a log step wrote) is the
same: four lines, then "Show more" / "Show less" in place (`ClampedText`), the
toggle only when it's cut. On a page's Details (a step's prompt) "Show more"
opens the whole text in a dialog titled by the setting, so Details stays
bounded; on the watch page a step's text is cut at two lines, the whole of it
on the step's page. The words on screen stay the standard ones; for a
screen reader each toggle is named by what it opens, with the rest unseen
(`sr-only`): "Show more of body", "Show all 12 of What it delivered" (pointing at
its list), "+4 more of <the post's title>". Several in one place would
otherwise read as the same button, and the visible words come first, so voice
control still finds "Show more". In a run's drawer, named values (extract's fields,
what a delivery sent) show five, then "Show all N" (as Details' lists do),
each value four lines, then "Show more". In Details a step's fields read as
the chips the watch page shows them as, each with its description under it and
a hairline between. Under a run, extract's values read `project pq-seal |
license not found | language Rust`: the name muted, the value in full color (a
long one cut short; the run's drawer shows more), one not found said faintly,
the fields that run looked for in the step's order (a field added to the step
later isn't on an older run, one since removed comes last); past four, the
line starts with how many were found ("6 of 8 found") and ends with "+N more".

**A run's drawer** answers why it went the way it did, in this order: a line
over the title with its outcome (dot and word) and its step ("Step 1:
Filter"), the post's title (two lines at most), linking out to the post, icon
first, as its row's does (no separate "Open post"), and its feed | source |
when it was published (the post's time). The body is one level of small labels
with no section headings (the status line already says how it went): a run
still waiting first says what its status doesn't (running now, when it sends
or retries; on a paused watch only a failure's cause, since no time is true
then), and nothing for a plain wait; a failure's error reads as its
"Reason", the same as a filtered-out post's. Then one grid: the step's short
facts, each as the run had it, not the step's settings today (a filter's
confidence against the bar it was judged by, stored on the run, "0.91 (passes
at 0.80)"; a run from before the bar was stored shows the score alone,
"0.91", never today's bar beside it; whether it read the linked article, and
the model that judged or read it; how many rows OpenBower accepted), then the
run's one time ("Processed" once it's done, "Queued" while it waits, never
both, so they can't disagree), then where a delivery's latest attempt went as
hit ("Delivered to POST hooks.example.com", "Tried" when that attempt failed; an
attempt is recorded once it's answered, so none reads as under way), how it
was answered
("Result HTTP 200", from the attempt for every kind alike, unless it never
was), and "In a batch of 12 posts". The
delivery comes with the full read after the drawer opens, so it adds a row
below rather than moving the time. Then a fact too long for the grid on its
own line (the line a log step wrote, four lines then "Show more"); extract's
every field it looked for, "not found" faint, and what a delivery sent for
this post ("What it delivered": OpenBower's columns, a webhook's fields, read from
the body it sent; "What it tried to send" when that attempt failed; a webhook
field sent with nothing reads "empty", faint, while OpenBower leaves a blank
column out; in the step's listed fields' order, then by name), each five then
"Show all N"; the reason; and the post's own text ("The post", its start).

Last, its "Journey" (`WatchRunJourney`): every step of the watch in order,
numbered as the watch page numbers them, each with what that step did with
the post (its outcome as a dot and a word, its note on one line, extract's
values too). A step's run is a link row to that run on its own step's page;
the run being read is the selected row instead (its number filled with the
brand teal, the row tinted, not a link). A step with no run for the post reads
"Not yet" while an earlier step still holds it, and "Didn't process"
otherwise (whatever the reason: an earlier step stopped it, or the step
came after it went by). While the watch is paused, the step where the post
waits reads "Paused" (the watch's own dot and word) in place of "Waiting",
as its row and drawer do. The drawer is in the URL (`?run=<id>`): opened in
place, Back closes it, and a copied link opens the step's page with it
open.

**Copy describes data, not the page.** No muted line explaining what a page
or list is ("Each new post runs through these in order", "Newest first"):
the layout, labels and counts carry that. Detail a compact control has to
drop (the exact times of a range shown as "Dec 1 to 7") is data, and does
get a line. No CLI commands standing in for an action the page doesn't
have yet.

**Activity** (the home) is what happened to posts across every watch, read as
analytics (after Octolens, Resend and Plausible): one hairline card over the
list. The card holds, between hairlines, the figures, the picked
figure over time, and each watch's share. The figures are the tabs
(`FigureStrip`), each the range's count big (20px semibold) over its
word in small muted lowercase (entered, filtered out, delivered, failed),
linking to its list and switching in place as tabs do; the open one tinted
with the wash and underlined in the brand teal, a failed count above 0 in red.
Four across from `sm` (five while Waiting has a cell), two by two on a phone. Under them, the picked
figure over the range ("Delivered per day", per hour for a range of two
days or less, in the reader's own days) as one series of bars in that
figure's color (see "Charts"); waiting, the queue now, has no chart. Then
"By watch", the page's watch selector (shown when there's more than one
watch, or when narrowed to one): a row per watch with something in the
range, most of the picked figure first (then most entered), its name (the
eye) and how many posts entered it, a bar of how its finished runs split
(filtered out, delivered, failed; folded away on a phone, where the counts
take a second line under the name), then "8
filtered out | 6 delivered | 0 failed" (counts, never a percent: the posts
that entered and the runs that finished in a range aren't the same posts). A row narrows the page to its
watch. "All watches" is always the top row; the one the page shows is
tinted (`wash` at 70%, a step past the hover's 60%, so it still reads as
the current one under the pointer; All watches until a watch is picked), and a picked watch is kept
just under it. The box
holds All watches and 5½ watches (the sixth cut in half says it scrolls) and
scrolls past them, so it never grows the card; with more than 5 watches, a
search at its top ("Search watches") narrows the rows ("No watches match"
when none does). It lists 50 watches at most, then "Search to find the other
262" ("Narrow the search to find the other 12" while one is typed): the
search covers every watch. Beside "By watch", how many it lists ("By watch
| 12 watches", "3 of 12 watches" when a search or the cap leaves some out),
so it's clear when there's more.
Under the card, the list's name as a small heading ("Delivered"), then its rows.
Waiting, the queue now and empty most of the time, gets a cell only while
it holds runs (an odd last cell takes the row on a phone). It opens on
Delivered. Entered counts posts, each once, when it came into the watch
(filtered out, delivered and failed count runs when they finished; waiting
is the queue now). A post enters a watch once, at its run there with no
prior run; a backfill that replaces a watch's first step enters its posts
again when it runs, and moves the replaced runs' finished counts to that
day too. The list's footer counts against its figure ("5
of 25 runs"; Entered's "posts"); Waiting's, the queue that moves on, counts
what's shown. The range picker
sits with the title; a new range or watch keeps the tab and closes an open
run. A row reads as a step's run row does, its meta line naming the watch
first (watch | feed | the run's time, named; on Entered, when the post came
in: "Entered Dec 1, 9:00 AM"), the watch and the feed each
after its nav icon (the eye, the feed's) and linking to its page (the
watch's keeps the range), as a watch's step counts link: above the row's
own link, underlined on hover, and its dot and word say
what that run was: an Entered row says what the post's entry run did
(Passed, Filtered out, Delivered, Failed, Waiting or Skipped; an extract
step that ran reads Passed, a log step Delivered), the others carry the list's own word, and a
paused watch's waiting run reads Paused (narrowed to a paused watch, so do
its Waiting cell, heading and empty line, as on a step's page). The rest of the row opens the same run drawer a step's page opens
(`?run=<id>`); a run whose step was removed since has no link, and a link
to one opens a drawer saying so. Until a run's drawer can open (its watch
read), a drawer of its own shows a skeleton past the slow-read delay, says
"This run is no longer here." for one that's gone, or Couldn't load with
Retry, never closing on its own. Every
list but Entered counts runs, not posts: a post sent to two receivers is two
deliveries. An empty Delivered when no watch delivers anywhere says "No watch
delivers anywhere yet" with Add a delivery, and an empty Filtered out when no
watch has a filter "No watch has a filter yet" with Add a filter (the plain
fact otherwise): with one watch the button goes to it, ready to add one
(`?add=`, see "Editing a watch's steps"), as it does to the watch the page
is narrowed to; with several it's a menu of them to pick from. With no
watch to offer, the fact stands alone.

Until the account's first activity, Activity is the first-run guide instead
of the card and the list (no range: there's nothing in one yet): one
hairline card, "Get started" with how far along ("1 of 3 done" and three
bars), the steps down the left as numbered circles on a line, and on the
right (under them on a phone, on the wash) a picture of what the current
step makes, drawn the way the app draws it. Each step is its name over what
it gets you; the first not done is current (its circle ringed in the brand
teal, the page's one button), done ones are a check filled in the brand teal
(`signal`, a primary button's fill, the same in both themes) and their name alone
(never naming a feed or watch: there may be several), later ones muted.
1 Add a feed, "Collect posts from the communities you follow." (New feed:
Feeds with its New feed drawer open, `?new=1`), pictured as the kinds of
source a feed follows; 2 Build a watch, "Find the posts worth your time and
send them where you work." (New watch, likewise; done once a watch has a
step, so with a stepless watch it's Add a step, to that watch with its Add a
step menu open, or with several a menu of them to pick which, as an empty
list's Add a filter does), pictured as your feeds into a
filter and a delivery, out to where you work; 3 Start it, "Start catching
posts as they're published." (Open watch, to the paused watch with its Start
button marked as the page's main action and focused, `?start=1`, until it's
clicked; Open watches when it can't tell which), pictured as the list the page
becomes, its posts drawn as placeholder bars (never made-up posts). All
done, the same picture faded under "Waiting for the first posts", pulsing
slowly (held still when the reader asks for reduced motion). It shows while
the account has no run at all, so the first run ends it (deleting every watch
that ran, and with them their runs, brings it back).

**Charts** come from `@magpie/ui/charts` (Recharts, behind its own entry so
nothing else loads it): one series at a time, the figure picked, in that
figure's color from the theme's tokens (delivered and failed in their status
colors, filtered out muted, entered in the brand teal, `signal`, as a primary
button's fill, never the text accent), so dark mode needs nothing of its
own. A light horizontal grid, muted 12px ticks, no animation. A bar's
tooltip says its point in words ("Dec 7: 17 entered") in a hairline box, 6px
radius, no shadow, and a screen reader gets the same words as a table. A
chart reads in the reader's own time zone.

## Forms and drawers

- **Forms open in a `Drawer`**, a panel from the right with a pinned header
  and footer over a scrolling body. A feed is one drawer for create and edit
  alike: its settings over its sources ("New feed" on the list, "Edit" on the
  feed; its sources list doesn't get its own add button). A watch is
  different: its drawer creates it (a name and feeds), and its parts are
  edited in place on its page (see "Editing a watch's steps"), each step in
  its own drawer. Editing starts from what the record has and saving replaces it,
  so the drawer shows what will change ("3 to add | 2 to remove"). Wide
  (`4xl`) when the body has two columns, `md` for a short form (resyncing
  sources from a time); full width on a phone.
- **A drawer with something to show beside its form** (a saved webhook's or
  signal's Used by) has tabs under its title (`PanelTabs`): the form's tab first,
  named for what it holds ("Settings", never "Edit", which the drawer already
  is), and the other with its count ("Used by 3", the watches it lists). The title is the record's
  name. Save and Send test show only on the form's tab; what was typed is
  kept across a switch. A drawer that creates the record has no tabs:
  nothing uses it yet.
- **Actions end a form** in `FormActions` (the drawer's footer). Its words
  (`note`) sit on their own line above the buttons, never beside one: a
  refusal of the whole record (a conflict among them), why the main action
  is off, or a status the form is in, never a result (a test's or a check's
  is a notification). The button row holds only buttons: a secondary action
  (`secondary`: "Send test", "Check key") on the left, then Cancel and the
  one primary action on the right, named for what it does ("Create feed",
  "Save changes"). Its label stays put while the form changes (no live
  counts in it). On a phone the row stacks full width: the secondary
  action, the main action, then Cancel. Words that point at a button use
  its own verb ("when you add the step" in a drawer whose button is Add
  step, "save" with Save step).
- **A new record's drawer opens with the focus in its first box**, so typing
  starts there; an edit's opens on the drawer, as nothing needs filling in.
  The step drawers do; the feed and watch drawers move to it when they're
  next reworked.
- **Modals are for a yes or no**, `ConfirmDialog`. Deleting one named record
  (a feed, a watch) uses `DeleteDialog` (the Stripe model): the title names
  the kind of record ("Delete feed"), the body names which one and that it's
  permanent ("Are you sure you want to delete **Quickstart feed**? This
  can't be undone."). A record that's a copy of something kept elsewhere
  says what stays instead (`outcome`: "The signal stays in OpenBower; only
  the copy saved here is deleted."), since importing it again brings it back.
  Deleting a record takes its parts with it, so the body doesn't list them; a destructive action is the red button and keeps its
  verb ("Delete", busy: "Deleting…"). Taking one part out of a record (a
  step, a feed from a watch) uses `RemoveDialog`, worded the same way: "Remove
  step", then "Remove **Step 3: Filter**?" and what goes with it. A confirm
  keeps its words while it fades out, never going blank on the way out. A delete that finds the record already gone (another tab deleted it) is what was asked: it says "Deleted" and the list reads again, never an error. When the server refuses, it says why
  and what to do instead of a toast: a refusal the user can act on stays in
  `ConfirmDialog`'s body; one that leaves nothing to confirm (a feed in use)
  says how many are in the way, with Close and a link to them where they
  have a page ("See its watches"), else the list in place (a webhook's
  Used by), never a red button that can't succeed. A dialog whose answer
  needs a read (is the feed still in use?) reads when it opens: an answer
  within 200ms ("Loading") opens straight on it, a slower one opens on a
  skeleton with only Cancel, and the answer replaces it in place (one
  `Dialog` throughout, built around `DeleteQuestion`, so nothing reopens).
- **Fields** are `md` controls with their label above (`FormField`),
  `Select` for a short fixed list (a Headless UI Listbox, so its menu floats
  over dialogs and tables; never a native `<select>`; `variant="inline"` for
  a choice inside a row), `SearchMenu` to add one of many ("+ Add a feed":
  a button opening a menu with a focused search over the choices, as Linear's
  and GitHub's pickers do; never a standing search box, which reads as
  filtering what's already listed; the feed drawer's standing "Add a
  source" box is the one left to move); a picker's button and a menu's
  options show the pointer, like every button, and a disabled one keeps
  the arrow; choices from several places (a step's: the post's fields,
  each earlier step's outputs) are listed under a heading each, and words
  that match a heading show its whole group ("step 1", "extract"), the
  matched words in bold (`searchGroups`); each heading names its group for
  a screen reader too, and may carry one action at its right that takes
  the whole group ("Add all", an OpenBower step's columns). A pick among
  two kinds of thing is one menu with a group per kind, never a switch for
  the kind above a picker (a Slack step's Post to: Channels, then People,
  so typing finds either). A pick with only one choice starts on it (a new
  Slack step's Connection, when the account has one Slack connection),
  still shown so it can be changed once there are more. The same menu,
  showing what a row holds on its button ("title" over "The post"), picks
  a row's value from many (an OpenBower column's From); `Combobox` where
  typing is the field itself, `Textarea` for pastes. A pick from many
  choices grouped by what they
  belong to (a step's Model: "Default (<model>)" first, the default
  connection's name beside it, then each LLM connection's models under its
  name, the default first) is the same grouped search menu, the pick on its
  button with its group ("gpt-5.4-mini (OpenAI)") and its menu as wide as
  the field (a search menu is never under 22rem, nor over 40rem); a heading may say one
  word at its right ("Can't reach" in the warning color, its choices off;
  "Not checked yet"). A field whose choices are managed elsewhere carries
  its links on its label's line, at the right, `|` between them ("Edit in
  Settings | Add a connection"), wrapping under the label when narrow; a
  fix for the pick sits under the field only while it applies ("Can't
  reach Local Llama | Check again").
  Errors sit under the field they belong to (the form
  checks what it can; the server's refusal is mapped back by `fieldErrors`);
  only an error that belongs to no field goes above the buttons.
- **Ask for the job; put defaults under Advanced.** A form shows the fields its
  job needs and the choices people make often (a filter: what it looks for,
  how strict, which model). A setting with a good default that people change
  only when they already know they want to (reading linked pages, later a
  request's method or headers) goes in a collapsed `AdvancedSettings` at the
  end. The section itself has no line explaining it (its checkboxes keep
  their own descriptions, as Choices says). Its heading names each setting off its
  default ("Advanced | Skips linked articles"), so a change is never hidden,
  and it opens on its own when one of its fields has an error; nothing
  closes or redraws it from outside, so a check that comes and goes as
  someone types in it leaves their box alone. A record's one-line summary (a step's facts) likewise names only
  what's off its default ("Skips linked articles", never "Reads linked
  articles" on every step); its full settings list (Details) shows them all.
  A feed's "First poll starts from" lives there: Now by default, or
  "Earlier…" up to 24 hours back as an amount and minutes or hours
  ("Advanced | First poll from 2 hours ago"). Editing a feed that keeps
  items for 1 day caps it at 23 hours, saying why ("Up to 23 hours back:
  this feed keeps items for 1 day."): a day back, worked out in the
  browser, would arrive just past what the feed keeps. On an edit it's
  about the sources being added, and on
  a paused feed it's off with "Resume the feed to change the first poll."
- **Choices.** One of a few: `Select`. Several on or off: checkboxes, each
  with a short description of what it gives ("Show HN: projects people are
  showing off"); never toggle chips, which read as tabs. One of many by
  typing: `SearchMenu` (see Fields). An amount: a number box and a unit `Select` side by
  side ("5 | minutes", "24 | hours ago"), never a format to type ("6h"). A
  URL: `UrlInput`, its scheme built into the box's left end (`https://` by
  default, `http://` a pick away), so nobody types one; a pasted or typed
  scheme moves into it, and a saved URL shows its scheme fixed with the rest
  masked.
- **Times people choose** are in their own time zone: presets first ("Now",
  "The start of today", "As far back as the feed keeps items (30 days)"),
  then the two custom kinds, named for what you pick: "Hours or days ago…"
  (an amount and a unit) and "A date and time…" (a picker). A field whose
  one other choice is a custom amount names it for when instead
  ("Earlier…", beside "Now", for a feed's first poll). Never "UTC" in
  a label; send day starts as exact times worked out in the browser. Bounds
  the server enforces (a feed's retention) are offered, not discovered:
  presets past them are hidden and a custom time past them says so before
  sending.
- **One shape for related options.** When a kind has several places to
  collect from (Hacker News: New stories, Show HN, Ask HN, Comments), each
  is a row of the same shape: a checkbox to collect from it, its words to
  match, and "+ Another search". A row whose words are required says so in
  its box ("Required") instead of getting a different control.
- **Say how words combine** wherever people type a search, in the
  platform's real terms, once under the boxes: within a box ("Every word in
  a box must appear", and any phrase or leave-out syntax the platform
  takes), and across boxes, with an "or" between them (the "or" says it;
  no sentence repeating it). Don't add an all/any switch when another box
  already gives "or". Link out to the platform's own syntax docs ("How
  HN search works", opening in a new tab) rather than explaining all of it.
- **Placeholders show a format or what empty means**, never a sample value:
  "ABCD-EFGH" for a code, the accepted line shapes in a paste box, "Any
  post" for an optional filter, "Search feeds" in a search. A box with no
  label of its own (a list's row) also says what goes in it, as a short
  phrase ("What to call it"). A made-up name or
  criteria ("Hiring signals") reads like a filled-in value, so a field that
  needs no format hint is just empty.
- **Mark the optional, not the required:** a box that can be left empty
  gets a muted "Optional" after its label (`FormField`'s `optional`).
  Required fields aren't marked (they say "Required" when Save finds them
  empty), nor are fields with a default (a model, a checkbox), which always
  have a value. A box with no label of its own (a row of one shape) says
  it in its placeholder instead ("Any post", "Required").
- **A required field left empty** says "Required" under it when Save is
  pressed, and focus moves to it; the button stays on (an empty field at the
  top of the form needs no sentence beside a greyed button). The footer
  note holds only what "Actions end a form" lists. Never a line narrating the form ("It starts paused, so you can
  add its steps.").
- **A record needs its parts:** like a required field, a missing part is
  said where the part goes when Save is pressed, with focus moved there, and
  the button stays on: Create watch with no feed says "Add at least one
  feed." under Feeds and focuses "+ Add a feed" (the server takes a watch
  with none, as the CLI may create one, and its Feeds tab can remove the
  last). The feed drawer still turns its button off with "Add at least one
  source." above the buttons; it moves to this
  when it's next reworked, with its "Add a source" box (Fields). Removing from a list is different: the Sources tab can remove
  every source, and its empty state then offers "Add sources".
- **Batches** (sources) go a kind at a time: a section per kind in use, each
  with its own box (typed or pasted, read as that kind) beside what it
  becomes, stacked on a phone. Sections start open, so editing shows a
  feed's sources without a click; folding one is the user's choice. "Add a
  source" (a `Combobox`) brings in the rest: opened, its list is the kinds
  not on the page yet, each with what it covers, so the list is the catalog;
  typed text that reads as a source offers to add it to its kind. A kind the
  server hasn't set up (no token, no sign-in cookies) shows "Needs setup"
  and says what's missing instead of a box. A section's heading carries its
  status as icons with counts (needs you, ready, duplicate; the words on
  hover), so a folded section still says how it's doing, and a spinner only
  while something new in it is being checked. Inside, the results never
  repeat the box's text as is: lines that need you first, with their fix on
  the row when there is one ("Use https://…"), then duplicates, then the
  ready ones under an "N ready" line that can hide them; editing marks the
  new ones "New". Every row has its remove × beside the name, always visible
  (faint until hovered): nobody should have to hover to find how to remove
  something. Box and results share a height up to a cap. Each section's text
  is the truth: removing a row takes its line out. A section's × sits in its
  heading, beside its counts (where people look for it, open or folded);
  removing one can be undone. Nothing is saved while anything needs you: the
  button is off, with the reason above the buttons.

## Words

- **The user's words, not the system's.** "Resync from…", not "move the
  polling position"; "collected items", not "the item log". When a term is
  hard to name, borrow the one people know from tools like this (Make's
  "Choose where to start", Fivetran's "Re-sync", Kibana's "hours ago").
- **A hint is a sentence.** The line under a box starts with a capital and
  ends with a period ("The address this server uses to reach your
  OpenBower."), never a fragment or a label ("Your OpenBower's address, as
  this server reaches it").
- **Short and plain.** A problem is two words where two words do ("Invalid
  name", "Invalid address"), with its fix on the row when there is one. A
  note says why, not what to do next ("2 sources need your attention"). A
  confirm says what goes and that it can't be undone, nothing more: "Its
  sources and collected items are deleted too. This can't be undone." No
  counts the title already gives, no restating the title.
- **An error says what's wrong and what to do, never how the feature
  works.** "Remove "Bearer" from the token.", not "Bearer is added when it's
  sent"; "Use a value other than ***.", not "there's no saved one to keep";
  "The URL's host changed: enter the token again.", not how saved secrets
  are kept. A server message shows as its own words (no "Value error, "
  prefix), under the field it's about whenever it names one, so the footer
  note stays for what no field can show.
- **Never tell someone to update the server.** When an answer shows the
  server didn't do part of what was asked, say what didn't happen and how
  to get it done from here ("Its sources weren't moved. Resync the feed to
  collect the posts it missed."), never "Update the server": the person
  reading may have no server to update. The CLI follows the same rule.
- **A button names its action without an article:** a verb alone where
  the page already names the thing ("Pause", "Start", "Edit", "Retry"),
  else a verb and its noun ("Send test", "Check key", "Refresh columns",
  "Create webhook"). A header button that opens a create drawer is "New"
  and the thing ("New webhook", then "Create webhook" in its drawer). A
  list's adder keeps its article ("Add a step", "Add a field"), and a
  control inside a field reads as the choice it makes ("Keep the saved
  one"). A test's confirmation keeps its button's verb ("Send test", then
  "Test sent").
- **A step that sends to a receiver (Webhook, OpenBower, Slack) reads
  "delivered"** once the receiver answered with a success; while it's
  queued or retrying it reads Waiting. Log reads "logged" on its step's
  page, in its run's drawer and in a journey; an Activity row and its counts
  read Delivered.
- **Say once.** A number appears in one place per view (a section's icons,
  or the footer note), not in a heading, a tally and a button at once.

## Toasts

`useNotification` for a confirmation the page can't show ("Resyncing", a
delete that leaves the page), what something the user ran found ("Send
test", "Check key"), or an error with nowhere better to go. When the
change is visible where it was made (a step appearing in the list, a feed's
row, a new name in the title, Resume or Start turning into Pause, from the
button or from a drawer or dialog), that is the confirmation: no toast. A delete
says "<name> was deleted" (`deletedTitle`), whether the person deleted it
or a drawer found it deleted elsewhere: one outcome, one sentence. A confirmation stays 4
seconds, an error 8; hover, focus and an unfocused window pause the
countdown. What's wrong with what was typed (a field, or a save the server
refused) stays in the form (under the field, or on the line above the buttons), never
only in a toast. What a test or a check found ("Send
test", "Check key") is a notification: a title saying how it went ("Test
sent", "Test sent: 1 row added", "Test failed", "Key works"), a line per
reason (the step's words, the receiver's, a column that went out empty),
then the facts small ("HTTP 400 | 94 ms"); a failure is an error (8
seconds). A test's refusal before it's sent (a box to fill) stays in the
form, as a save's does.

## Empty states

- **Inside a section or list:** `EmptyState`, a dashed 1px outline with one
  line saying what's missing and, when there is one, the action that adds it
  (a button; never a CLI command standing in for one). When the list's own
  add control sits directly above it (a watch's "+ Add a feed"), the empty
  state is just the line: one place to add, not two. A page header's action
  ("New watch") is the page's, so an empty list may still offer it.
- **A whole page:** `PageState` (icon, title, one sentence, one action).
- **A new account's first page:** Activity's first-run guide (see "Activity"),
  steps that each link to where they're done, opening what does it there (a
  New drawer, the Add a step menu) or marking it (Start).

## Deleted elsewhere

A drawer whose record (or the record it belongs to: a step's watch) is
deleted in another tab or by the CLI, found by its save, its test or a read
it makes, closes and says so in a toast ("Hiring leads was deleted", "Step 3
was deleted"), never a "Something went wrong" with a save that can't work. A
list behind it reads again; a record's own page goes to its parent (a feed's
page to Feeds, a step's page to its watch). The one test for it is the
API's own coded 404 (`isGone`), never any 404 (an older API's missing route
is one too).

## A read that fails

What couldn't be read is said where its answer would be, in red ("Couldn't
load the fields.", "Couldn't load your saved webhooks."), with an outline
Retry beside it (`ReadFailed`): in a form, a menu, a list's footer and a
dialog alike, never grey, never an underlined "Try again", never a "close
and try again". A refusal of the read says what the server refused instead,
in its words. A read whose failure changes nothing on screen (the source
kinds: every kind stays offered, and the batch check refuses one that isn't
set up) says nothing.

## Loading

A read shows a loading state only when it's slow: one that lands within
200ms (`SLOW_READ_MS`) goes straight to its answer, so a fast read never
flashes a skeleton. What's on screen stays until the answer replaces it: a
dialog opens straight on its answer, and a list switching tabs keeps the
current rows until the next tab's are in, dimmed only past 200ms. A list's
very first page (nothing on screen yet) shows its skeleton.

## Times

`RelativeTime` ("3m ago", refreshed each minute, the exact time on hover) for
recency in rows and details; `LocalTime` for dates. Both render UTC on the
server and the reader's zone after hydration; never hand-format a time. A
moment expected ahead passes `pastLabel`: "Next poll" reads "in 2m", then
"Due now" once it is under a minute off or past, never "just now" or
"1m ago". In a row that is itself a link, the link covers the row, so
nothing in it promises a hover (no exact time, no whole value on hover):
what the row cuts short, the page it opens shows in full.

A time in a meta line says what happened then, as a word before it:
"Published 2h ago" (a post's own time), "Processed Dec 7, 10:08 PM" (a
finished run's, exact where a range filters on it) or "Queued 3m ago" (a
waiting run's), "Polled 5m ago". A bare "2h ago" leaves the reader to
guess, and two bare times for one post (published, processed) read as a
disagreement. Under a label (a Details row, a column head) the label says
it.
