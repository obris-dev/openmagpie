# Examples: starter feeds and watches

A starter is a ready-to-apply `feed.yaml` + `watch.yaml` pair under
`examples/starters/<name>/`. Each one wires a curated feed (a few
sources) to a watch that runs a semantic filter, then logs the matches.
Apply one by hand, or copy it as a starting point for your own.

Available starters:

- `selfhosted-opensource`: r/selfhosted + r/opensource, listening for people
  asking for an open-source or self-hostable alternative to a paid tool.
- `devtools`: r/devops + r/programming, listening for people hitting a problem
  a developer tool could solve, or asking for a tool recommendation.
- `hackernews`: HN new stories (`hn_feed`), listening for open-source project
  launches. Low-volume (~1k stories/day), safe to apply as-is.
- `hackernews-comments`: a keyword-filtered slice of HN's comment stream
  (`hn_comment`), for monitoring mentions of a project or product. Kept separate
  from `hackernews` on purpose: comments are high-volume, so **read the local-
  processing warning at the top of its `feed.yaml`** and keep the keyword tight
  before applying: a broad keyword can outrun a local engine.
- `twitter`: an X/Twitter search (`twitter_search`), for catching people talking
  about your product or asking for a tool like it. Needs an x.com session cookie
  (see [apps/core/credentials/README.md](../apps/core/credentials/README.md)).
- `youtube`: a YouTube search (`youtube_search`) filtered to the last week's
  uploads, for videos reviewing or recommending tools in your space. No
  credentials needed for public search.
- `producthunt`: new Product Hunt launches (`producthunt_launches`), for finding
  newly launched companies in your market. Needs your own Product Hunt developer
  token (`PRODUCT_HUNT_TOKEN`); please read Product Hunt's API terms of service
  and use it within them.

Both HN starters take a `query` keyword that runs **server-side as a pre-filter**:
it narrows which items the connector pulls into the feed at all, before any watch
takes action on them, so it bounds what gets ingested (and the work that follows)
rather than filtering after the fact. It's optional for stories but required for
comments, to keep a watch on the comment stream focused. It supports operators: AND by default, `match: any` for OR, `-word` to exclude, and
`"phrase"`. The exact syntax is in each starter's `feed.yaml`.

## Applying a starter by hand

The YAML files are `magpie feed/watch create -f` inputs. They are templates, not
copy-paste-ready: the two edits below are required first (the `watch create`
rejects the `REPLACE_WITH_FEED_ID` placeholder as written).

```
magpie feed create -f examples/starters/selfhosted-opensource/feed.yaml
magpie watch create -f examples/starters/selfhosted-opensource/watch.yaml
```

Two edits to make first:

- Set a past `last_event_at` on each source in `feed.yaml`. Without it the feed
  only scores posts going forward, so to test your watch you would have to wait
  for new posts to arrive at the source. Create the watch right after the feed:
  a watch starts from the feed's newest item, so posts the feed polled before
  the watch existed are skipped. `magpie backfill submit --action <action-id>
  --occurred-since 7d` scores them anyway.
- Put the real feed id into `feed_ids` in `watch.yaml`, replacing the
  `REPLACE_WITH_FEED_ID` placeholder. The feed id prints when you create the
  feed.

## Set it up with an AI assistant

Don't want to hand-write YAML? Let an assistant build your config by interviewing
you. This works best with a coding agent that has shell access (Claude Code,
Codex, Gemini CLI): it reads the docs, asks what you want, writes the files, runs
the commands, and fixes any validation error itself. A chat LLM (ChatGPT,
Claude.ai) works too; you just run the commands it gives you. Paste this in:

```
I want to set up OpenMagpie, an open-source social-listening tool, to watch for
something. Read its docs at https://openmagpie.ai/llms-full.txt (or the README,
config/README.md, and examples/ in this repo, if you have it cloned) for the
config schema, the source kinds (Reddit, Hacker News, RSS, X/Twitter, YouTube, Product Hunt), and worked examples.

Interview me first: ask what I want to catch, which sources fit, how strict to be,
and where matches should go (the logs, a webhook, or a Slack channel). Then, from my answers, write
a feed.yaml and a watch.yaml, using a semantic_filter with a clear plain-language
instruction and keeping any source query tight.

If you can run shell commands, create the files and run the `magpie feed create -f`
and `magpie watch create -f` commands yourself, then fix any validation error
`create` reports and retry. Otherwise, give me the files and the commands to run.
```

If your assistant can't browse the web, paste the contents of
[openmagpie.ai/llms-full.txt](https://openmagpie.ai/llms-full.txt) into the chat
first (or run `magpie feed template` and `magpie watch template` and paste those).
`create` validates everything, so the assistant just iterates against any error.

## Where matches show up

- In the web app: the Activity page.
- In the CLI: `magpie activity summary --action <action_id>` and `magpie
  activity list --action <action_id>`.
- In the server log: the `log` step writes one line per match, tagged with the
  watch's prefix (e.g. `[oss starter]`, `[devtools starter]`); `magpie-admin
  logs cron` on an install.

## Upgrading to a push

Each starter watch ends with a commented `webhook` action. Uncomment it and
point `url` at your notifier (ntfy, or a relay like a Slack/Discord webhook or
openclaw-style instance) to get pushed instead of (or alongside) the log line. A
webhook also records a delivery audit you can inspect with
`magpie delivery list --action <action_id>`.

To post matches to a Slack channel or a person as cards, add a `slack` step
instead, through a Slack connection ([To Slack](../apps/cli/README.md#to-slack)).
