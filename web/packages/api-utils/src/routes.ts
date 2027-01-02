// Centralized route registry for the magpie web app.
//
// Two namespaces:
//   - `apiRoutes`, Django HTTP endpoints under settings.API_VERSION_PREFIX
//     that the BROWSER actually calls.
//   - `webRoutes`, Next.js frontend paths the browser programmatically
//     navigates to.
//
// Endpoints that exist on the server but only the CLI calls (token
// refresh / revoke, device-session create / poll) intentionally are
// NOT registered here, the CLI maintains its own routes registry in
// `cli/src/openmagpie/routes.py`.
//
// The API version prefix is read from NEXT_PUBLIC_API_VERSION at build /
// runtime, so a future `/v2` bump only needs the env change.

import type { ConnectionKind } from "@magpie/schema";

import type { ActivityList, StepRunsFilter } from "./types";

/** A time range as a page's URL and the watch summary take it: `since` /
 * `until`, each relative (`7d`, `36h`) or an ISO time; none is the last 7 days. */
export type RangeView = { since?: string; until?: string };

/** What a step's page shows: an outcome's tab, a range, and an open run's
 * drawer, each optional. */
export type StepView = RangeView & { outcome?: string; run?: string };

/** What Activity reads over: a range (when runs finished; for the entered
 * list, when its posts came in; the waiting list ignores it) and one watch,
 * each optional. */
export type ActivityView = RangeView & { watch?: string };

/** What the Activity page shows: a list's tab, a range, one watch, and an
 * open run's drawer, each optional. */
export type ActivityPageView = ActivityView & { stage?: string; run?: string };

/** The set values of a view, as query params. */
function viewParams(view: Record<string, string | undefined>): Record<string, string> {
  return Object.fromEntries(Object.entries(view).filter((entry): entry is [string, string] => Boolean(entry[1])));
}

/** A page path with a view's set values as its query. */
function withView(path: string, view: Record<string, string | undefined>): string {
  const query = new URLSearchParams(viewParams(view)).toString();
  return query ? `${path}?${query}` : path;
}

const VERSION = process.env.NEXT_PUBLIC_API_VERSION ?? "v1";

export const apiRoutes = {
  auth: {
    signup: `/${VERSION}/auth/signup`,
    login: `/${VERSION}/auth/login`,
    // The cookie session's routes: the only ones the refresh cookie is sent to.
    logout: `/${VERSION}/auth/session/logout`,
    refresh: `/${VERSION}/auth/session/refresh`,
    me: `/${VERSION}/auth/me`,
    deviceSessionInfo: (sessionId: string) =>
      `/${VERSION}/auth/device-sessions/${sessionId}/info`,
    deviceSessionComplete: (sessionId: string) =>
      `/${VERSION}/auth/device-sessions/${sessionId}/complete`,
    deviceSessionDeny: (sessionId: string) =>
      `/${VERSION}/auth/device-sessions/${sessionId}/deny`,
  },
  connections: {
    index: `/${VERSION}/connections`,
    detail: (id: string) => `/${VERSION}/connections/${encodeURIComponent(id)}`,
    check: `/${VERSION}/connections/check`,
    /** Check now: ask a saved connection's service now and keep its answer. */
    checkNow: (id: string) => `/${VERSION}/connections/${encodeURIComponent(id)}/check`,
    /** The watches with a step that runs on an LLM connection (its Used by). */
    usedBy: (id: string) => `/${VERSION}/connections/${encodeURIComponent(id)}/used-by`,
    /** Each connection of a kind that keeps a report, with its status as last checked. */
    statuses: (kind: string) => withView(`/${VERSION}/connections/statuses`, { kind }),
    /** A Slack connection's workspace channels the app can see. */
    slackChannels: (id: string) => `/${VERSION}/connections/${encodeURIComponent(id)}/slack-channels`,
    /** A Slack connection's workspace users (no bots, none deactivated). */
    slackUsers: (id: string) => `/${VERSION}/connections/${encodeURIComponent(id)}/slack-users`,
  },
  slack: {
    /** Slack's Create New App page with OpenMagpie's app manifest filled in. */
    app: `/${VERSION}/slack/app`,
  },
  openbowerSignals: {
    index: `/${VERSION}/openbower/signals`,
    import: `/${VERSION}/openbower/signals/import`,
    detail: (id: string) => `/${VERSION}/openbower/signals/${encodeURIComponent(id)}`,
    refresh: (id: string) => `/${VERSION}/openbower/signals/${encodeURIComponent(id)}/refresh`,
    /** The watches with a step that sends to a saved signal (its Used by). */
    usedBy: (id: string) => `/${VERSION}/openbower/signals/${encodeURIComponent(id)}/used-by`,
  },
  webhooks: {
    index: `/${VERSION}/webhooks`,
    detail: (id: string) => `/${VERSION}/webhooks/${encodeURIComponent(id)}`,
    test: `/${VERSION}/webhooks/test`,
    /** The watches with a step that sends to a saved webhook (its Used by). */
    usedBy: (id: string) => `/${VERSION}/webhooks/${encodeURIComponent(id)}/used-by`,
  },
  feeds: {
    index: `/${VERSION}/feeds`,
    detail: (id: string) => `/${VERSION}/feeds/${encodeURIComponent(id)}`,
    items: (id: string) => `/${VERSION}/feeds/${encodeURIComponent(id)}/items`,
    sources: (id: string) => `/${VERSION}/feeds/${encodeURIComponent(id)}/sources`,
    watches: (id: string) => `/${VERSION}/feeds/${encodeURIComponent(id)}/watches`,
    sourcesSeek: (id: string) => `/${VERSION}/feeds/${encodeURIComponent(id)}/sources/seek`,
  },
  watches: {
    index: `/${VERSION}/watches`,
    detail: (id: string) => `/${VERSION}/watches/${encodeURIComponent(id)}`,
    /** What every step did over a range (`since` / `until`; none is the last 7
     * days), and the live queue. The server names the range by what it
     * bounds: when runs finished. */
    summary: (id: string, range: RangeView = {}) =>
      withView(`/${VERSION}/watches/${encodeURIComponent(id)}/summary`, {
        completed_since: range.since,
        completed_until: range.until,
      }),
    /** The watch's steps: add one (at a rank, or at the end). */
    steps: (id: string) => `/${VERSION}/watches/${encodeURIComponent(id)}/actions`,
    /** Send a test from a webhook step of the watch, added or not. */
    stepTest: (id: string) => `/${VERSION}/watches/${encodeURIComponent(id)}/actions/test`,
    /** What a step of `kind` added to the watch could take: the item's fields
     * and the outputs of the steps above where it goes in (`rank`; left out,
     * it goes last). */
    inputs: (id: string, kind: string, rank: number | null = null) =>
      withView(`/${VERSION}/watches/${encodeURIComponent(id)}/fields`, {
        kind,
        rank: rank === null ? undefined : String(rank),
      }),
    /** Send an OpenBower step to a signal made from its columns (saved in
     * Settings, then the step); a dry run makes nothing. */
    connectBower: (id: string, { dryRun = false }: { dryRun?: boolean } = {}) =>
      withView(`/${VERSION}/watches/${encodeURIComponent(id)}/connect-bower`, {
        dry_run: dryRun ? "true" : undefined,
      }),
  },
  // Activity across the account's watches.
  activity: {
    /** One list's runs, newest first (keyset pages; `activityParams` names
     * which list, its range and watch). */
    list: `/${VERSION}/activity`,
    /** The range's figures across the account's watches (or one), each
     * watch's share, and what the account has set up. */
    summary: (view: ActivityView = {}) =>
      withView(`/${VERSION}/activity/summary`, activityQuery(view)),
    /** The figures over time, a point per hour or day in the reader's time
     * zone `tz` (an IANA name), over the view's range and watch. */
    series: (view: ActivityView, tz: string) =>
      withView(`/${VERSION}/activity/series`, { ...activityQuery(view), tz }),
  },
  // A watch step (an action), addressed by its own id.
  actions: {
    /** One step: edit its settings (PUT), remove it (DELETE). */
    detail: (id: string) => `/${VERSION}/actions/${encodeURIComponent(id)}`,
    /** The step's runs, newest first (keyset pages). */
    runs: (id: string) => `/${VERSION}/actions/${encodeURIComponent(id)}/activity`,
    /** One run in full (`magpie activity get`, a run's drawer). */
    run: (id: string) => `/${VERSION}/action-activity/${encodeURIComponent(id)}`,
    /** What the saved step can take: the item's fields and the outputs of the
     * steps above it (its form's choices when editing). */
    inputs: (id: string) => `/${VERSION}/actions/${encodeURIComponent(id)}/fields`,
    /** Move the step to another place in its chain. */
    move: (id: string) => `/${VERSION}/actions/${encodeURIComponent(id)}/move`,
  },
  // Checking a batch of sources before it is saved.
  feedSources: {
    check: `/${VERSION}/feed-sources/check`,
  },
  // The server's engines, their models and whether each is reachable.
  engines: `/${VERSION}/engines`,
  // The source kinds this server can poll, and which need setup first.
  sourceKinds: `/${VERSION}/source-kinds`,
  // Public instance facts (deployment mode), read by the app middleware before any page.
  instance: `/${VERSION}/instance`,
} as const;

/** NEXT_PUBLIC_API_URL's value for an API on the page's own origin (a
 * self-hosted install, one proxy in front of the web and the API): the
 * browser calls `/v1/...` on whatever address served the page, so the image
 * names no host, and the server reaches the API through API_INTERNAL_URL. */
export const SAME_ORIGIN_API = "/";

/**
 * Resolve the API origin (no trailing slash) at CALL time: empty for an API
 * on the page's own origin (`SAME_ORIGIN_API`). Throws in production when
 * NEXT_PUBLIC_API_URL is unset (a misconfigured build), falls back to
 * localhost in dev. Resolving lazily keeps importers of this module
 * side-effect-free, so the marketing site can build a URL without tripping
 * the prod throw at import.
 */
export function resolveApiBase(): string {
  if (process.env.NEXT_PUBLIC_API_URL === SAME_ORIGIN_API) return "";
  const fromEnv = process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "");
  if (fromEnv) return fromEnv;
  if (process.env.NODE_ENV === "production") {
    throw new Error(
      "NEXT_PUBLIC_API_URL is required in production. " +
        "Set it at build time to the API origin (e.g. https://api.example.com), " +
          'or "/" for the API on the page\'s own origin.',
    );
  }
  return "http://localhost:8000";
}

/**
 * Build the URL a browser fetches for a route path (e.g.
 * `apiRoutes.instance`): absolute, or relative to the page for an API on its
 * own origin. Absolute URLs pass through unchanged, matching `apiFetch`. This
 * is the one place base + path are joined for browser fetches.
 */
export function buildApiUrl(path: string): string {
  return path.startsWith("http") ? path : `${resolveApiBase()}${path}`;
}

/** TRANSPORT for fetches this PROCESS makes, a different fact from the
 * identity above: inside a container, localhost is the container itself, so
 * compose supplies API_INTERNAL_URL as the sibling-service route. Server-only
 * and read at runtime; unset, it falls back to the identity, so host runs and
 * hosted deploys configure nothing. Never hand it to a browser: a compose
 * service name resolves nowhere outside the network. An API on the page's
 * own origin has no address a server can use, so there it's required. */
function resolveApiInternalBase(): string {
  if (typeof window === "undefined") {
    const internal = process.env.API_INTERNAL_URL?.replace(/\/$/, "");
    if (internal) return internal;
    if (process.env.NEXT_PUBLIC_API_URL === SAME_ORIGIN_API) {
      throw new Error(
        "API_INTERNAL_URL is required when the API is on the page's own origin (NEXT_PUBLIC_API_URL=/). " +
          "Set it to where this server reaches the API (e.g. http://core:8000).",
      );
    }
  }
  return resolveApiBase();
}

/** Join the TRANSPORT base with an `apiRoutes` path, for the request funnel
 * only (see resolveApiInternalBase). URLs a browser follows use buildApiUrl. */
export function buildApiFetchUrl(path: string): string {
  return path.startsWith("http") ? path : `${resolveApiInternalBase()}${path}`;
}

/** The query that opens a list page's New drawer. */
export const NEW_PARAM = "new";

/** The query that opens a list page's Edit drawer for one record, by id. */
export const EDIT_PARAM = "edit";

/** The query that opens Settings | OpenBower's Import signal drawer. */
export const IMPORT_PARAM = "import";

/** The query that opens a watch's page ready to add a step at the end of its
 * chain (`ADD_ASK`): any kind (`step`, the Add a step menu open), or one
 * role's (`filter`, `delivery`: that kind's drawer, or a choice of its kinds). */
export const ADD_PARAM = "add";

/** What `ADD_PARAM` can ask for. */
export const ADD_ASK = { STEP: "step", FILTER: "filter", DELIVERY: "delivery" } as const;
export type AddAsk = (typeof ADD_ASK)[keyof typeof ADD_ASK];

/** The query that opens a paused watch's page with its Start button marked
 * as the page's main action, focused. */
export const START_PARAM = "start";

export const webRoutes = {
  home: "/",
  /** The Activity page (the home): a list's tab, a range, one watch, an
   * open run, each when given. */
  activity: (view: ActivityPageView = {}) => withView("/", view),
  signup: "/signup",
  login: "/login",
  logout: "/logout",
  feeds: "/feeds",
  /** Feeds with its New feed drawer open (Activity's first-run guide). */
  feedsNew: `/feeds?${NEW_PARAM}=1`,
  feed: (id: string) => `/feeds/${encodeURIComponent(id)}`,
  feedSources: (id: string) => `/feeds/${encodeURIComponent(id)}/sources`,
  feedWatches: (id: string) => `/feeds/${encodeURIComponent(id)}/watches`,
  watches: "/watches",
  /** Watches with its New watch drawer open (Activity's first-run guide). */
  watchesNew: `/watches?${NEW_PARAM}=1`,
  /** A watch's page (its Steps tab), over a range when given. */
  watch: (id: string, range: RangeView = {}) => withView(`/watches/${encodeURIComponent(id)}`, range),
  /** A watch's page ready to add a step at the end of its chain (`ADD_PARAM`:
   * Activity's "Add a step", "Add a filter", "Add a delivery"). */
  watchAdd: (id: string, ask: AddAsk) =>
    `/watches/${encodeURIComponent(id)}?${new URLSearchParams({ [ADD_PARAM]: ask })}`,
  /** A paused watch's page with Start marked and focused (`START_PARAM`,
   * Activity's first-run guide). */
  watchStart: (id: string) => `/watches/${encodeURIComponent(id)}?${START_PARAM}=1`,
  /** A watch's Feeds tab; a range rides along so going back to Steps keeps it. */
  watchFeeds: (id: string, range: RangeView = {}) => withView(`/watches/${encodeURIComponent(id)}/feeds`, range),
  /** A step's page: on one outcome's tab (`done`, `gated`, ...) when given,
   * over a range when given (the range picker's `since` / `until`), with a
   * run's drawer open when `run` names one. */
  watchStep: (id: string, stepId: string, view: StepView = {}) =>
    withView(`/watches/${encodeURIComponent(id)}/steps/${encodeURIComponent(stepId)}`, view),
  settings: "/settings",
  /** Settings | a connection kind's page (`/settings/llm`, `/settings/slack`):
   * the account's connections of that kind. */
  settingsConnections: (kind: ConnectionKind) => `/settings/${encodeURIComponent(kind)}`,
  /** That page with its New connection drawer open (a step's Add a
   * connection opens it in a new tab). */
  settingsConnectionsNew: (kind: ConnectionKind) => `/settings/${encodeURIComponent(kind)}?${NEW_PARAM}=1`,
  /** That page with one connection's Edit drawer open (a step's "Edit in
   * Settings", in a new tab). */
  settingsConnectionEdit: (kind: ConnectionKind, id: string) =>
    `/settings/${encodeURIComponent(kind)}?${new URLSearchParams({ [EDIT_PARAM]: id })}`,
  /** Settings | Webhooks: the account's saved webhooks. */
  settingsWebhooks: "/settings/webhooks",
  /** Settings | Webhooks with its New webhook drawer open (a step's Send to
   * opens it in a new tab). */
  settingsWebhooksNew: `/settings/webhooks?${NEW_PARAM}=1`,
  /** Settings | Webhooks with one webhook's Edit drawer open (a step's "Edit
   * in Settings", in a new tab). */
  settingsWebhookEdit: (id: string) => `/settings/webhooks?${new URLSearchParams({ [EDIT_PARAM]: id })}`,
  /** Settings | OpenBower: the account's OpenBower connection. */
  settingsOpenBower: "/settings/openbower",
  /** Settings | OpenBower with Import signal open (an OpenBower step's Send
   * to opens it in a new tab). */
  settingsOpenBowerImport: `/settings/openbower?${IMPORT_PARAM}=1`,
  /** Settings | OpenBower with one saved signal's drawer open (a step's "Edit
   * in Settings", in a new tab). */
  settingsOpenBowerSignalEdit: (id: string) => `/settings/openbower?${new URLSearchParams({ [EDIT_PARAM]: id })}`,
  // A hosted deployment's only page (the middleware rewrites every route to it).
  selfHost: "/self-host",
} as const;

/**
 * Append `?next=<path>` to a web route for the post-login redirect, used
 * by `useRequireAuth` and the signup/login forms to bounce users back to
 * where they were headed. Returns the path unchanged if `next` is empty.
 */
export function withNext(path: string, next: string | null | undefined): string {
  if (!next) return path;
  const sep = path.includes("?") ? "&" : "?";
  return `${path}${sep}next=${encodeURIComponent(next)}`;
}

// A placeholder origin to resolve `next` against: what matters is whether
// the result stays on it, not what it is.
const NEXT_BASE = "http://next.invalid";

/**
 * Validate a `?next=` value before navigating to it: a same-origin path only,
 * and never straight into logout. Returns `fallback` otherwise.
 *
 * Resolved the way the browser will resolve it rather than pattern-matched:
 * URL parsing drops tabs and newlines and turns `\` into `/`, so strings like
 * "/\t/evil.com" or "/\\evil.com" pass naive prefix checks and still land on
 * another host. Whatever survives parsing on the placeholder origin is
 * returned in its normalized form, which is exactly where the router will go.
 */
export function safeNext(
  next: string | null | undefined,
  fallback: string = webRoutes.home,
): string {
  if (!next || !next.startsWith("/")) return fallback;
  let url: URL;
  try {
    url = new URL(next, NEXT_BASE);
  } catch {
    return fallback;
  }
  if (url.origin !== NEXT_BASE) return fallback;
  // Redirecting a freshly-signed-in user straight to /logout is at best
  // a denial-of-UX, at worst a flow hijack. Treat as invalid `next`.
  if (url.pathname === webRoutes.logout || url.pathname.startsWith(`${webRoutes.logout}/`)) {
    return fallback;
  }
  return `${url.pathname}${url.search}${url.hash}`;
}

// How many rows a list page shows (feeds, a feed's items, its sources, watches).
export const LIST_PAGE_SIZE = 50;

/** The query every list read sends, the server's first page and the client's
 * next ones alike. (Without a limit the sources endpoint answers every
 * source, which export / set rely on, so the web always asks for a page.) */
export const LIST_PAGE = { limit: String(LIST_PAGE_SIZE) };

/** A page of a resource's Used by past the first: the most the server gives
 * in one (`MAX_WATCHES_PAGE`), for every kind's (a saved webhook, a saved
 * signal, an LLM connection). */
export const USED_BY_PAGE = { limit: "100" };

/** The query that reads an account's connection of a kind: it has at most
 * one, so a page of one. */
export const ONE_PER_KIND = { limit: "1" };

/** A keyset page of `path`: the first page with no cursor, the next with
 * `?after=<cursor>` (the API's `next_cursor`, opaque). `params` adds the
 * list's own query (a page size, an order). */
export function pageAfter(path: string, after?: string | null, params: Record<string, string> = {}): string {
  const query = new URLSearchParams(params);
  if (after) query.set("after", after);
  const text = query.toString();
  return text ? `${path}?${text}` : path;
}

/** A step's run filter as the run list's query params (a page of the list
 * adds `limit` and `after`). Shared by the browser action and the server read
 * so the two can't spell a param differently. */
export function stepRunsParams(filter: StepRunsFilter = {}): Record<string, string> {
  return {
    ...LIST_PAGE,
    ...(filter.state && filter.state.length > 0 ? { state: filter.state.join(",") } : {}),
    ...(filter.finished !== undefined ? { finished: String(filter.finished) } : {}),
    ...(filter.completed_since ? { completed_since: filter.completed_since } : {}),
    ...(filter.completed_until ? { completed_until: filter.completed_until } : {}),
  };
}

/** An Activity view as the server's query params: its range (the server's
 * `completed_since` / `completed_until`) and watch, each left out when unset.
 * The one spelling the summary, the series and a list (`activityParams`) use. */
function activityQuery(view: ActivityView): Record<string, string> {
  return {
    ...(view.since ? { completed_since: view.since } : {}),
    ...(view.until ? { completed_until: view.until } : {}),
    ...(view.watch ? { watch: view.watch } : {}),
  };
}

/** An Activity list's query params: which list, then its view
 * (`activityQuery`). Shared by the browser action and the server read so the
 * two can't spell a param differently. */
export function activityParams(list: ActivityList, view: ActivityView = {}): Record<string, string> {
  return { ...LIST_PAGE, stage: list, ...activityQuery(view) };
}

/** Where a signed-out browser is sent, carrying the page to return to. */
export function loginUrl(next?: string): string {
  return withNext(webRoutes.login, next);
}

/** The current page as a `next` value (path + query), browser-only. */
export function returnPath(): string {
  return `${window.location.pathname}${window.location.search}`;
}
