<p align="center">
  <img src="assets/magpie-logo-on-transparent.png" alt="OpenMagpie" width="220">
</p>

<p align="center">
  Open-source social listening
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache%202.0-blue.svg" alt="License"></a>
  <a href="https://github.com/obris-dev/openmagpie/releases"><img src="https://badgen.net/github/release/obris-dev/openmagpie" alt="Latest release"></a>
  <a href="https://github.com/obris-dev/openmagpie/actions/workflows/test.yml"><img src="https://github.com/obris-dev/openmagpie/actions/workflows/test.yml/badge.svg?branch=main" alt="Tests"></a>
</p>

<p align="center">
  <b><a href="https://www.openmagpie.ai/">openmagpie.ai</a></b> |
  <a href="#install">Install</a> |
  <a href="apps/cli/README.md">CLI reference</a> |
  <a href="CHANGELOG.md">Changelog</a>
</p>

---

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/activity-dark.png">
    <img src="assets/activity-light.png" alt="The Activity page: posts entered, filtered out and delivered over the last 7 days, with the delivered posts listed below" width="900">
  </picture>
</p>

## What it does

You scan social platforms and community sites looking for someone talking about your product, hitting a problem it solves, or asking a question you can answer well. Getting there while the conversation is happening is how you build a brand and a community around what you know: a mention answered the day it's posted beats one found in next month's report. OpenMagpie watches the threads for you so you spend your time on engagement instead of searching.

You curate sources into a feed, write a natural-language description of what's relevant (for example, "someone frustrated with manual social monitoring and asking for alternatives"), and an LLM you choose, local (Ollama, vLLM, LM Studio) or a hosted OpenAI-compatible API, scores each new post against it. Matches go to a webhook, a Slack channel, an [OpenBower](https://github.com/obris-dev/openbower) signal, or your logs (more integrations coming); everything else is dropped. You read the hits instead of the firehose.

## Why self-host it

Social listening tools are almost all closed SaaS, behind a paid plan, a trial, or a sales demo. OpenMagpie is open and self-hostable: run it on your own box with your own model for the cost of the hardware.

- **Open source.** Apache 2.0, the whole stack. Read it, fork it, and extend the connectors and engines yourself.
- **Bring your own LLM.** Relevance is judged by an LLM you run (via any OpenAI-compatible backend like Ollama, vLLM, llama.cpp, LM Studio etc), so your criteria and your matches stay on your infrastructure when you self-host the model.
- **Natural-language matching.** You describe what's relevant in natural language and the model scores each new post on meaning.
- **Auditable.** Every step a watch runs on a post is recorded with its result. Look through them on the web app's Activity page or with `magpie activity`.

## Where it listens

OpenMagpie listens wherever communities are having those conversations.

| Source | Needs | Status |
|---|---|---|
| Reddit | nothing | available |
| Hacker News | nothing | available |
| RSS and Atom (news, blogs, Substack, forums with feeds) | nothing | available |
| X/Twitter | your x.com sign-in cookies (`auth_token` and `ct0`): `magpie-admin set TWITTER_COOKIE_AUTH_TOKEN=... TWITTER_COOKIE_CT0=...` on an install (a cookie export file needs a dev checkout) | available |
| YouTube | nothing (a cookie file only for age-restricted videos, in a dev checkout) | available |
| Product Hunt | your developer token: `magpie-admin set PRODUCT_HUNT_TOKEN=...` on an install (`apps/core/.env` in a dev checkout) | available |
| Facebook, TikTok, Instagram | | next |
| Slack workspaces and LinkedIn groups you're in (no admin or app install) | | planned |

X/Twitter and YouTube ride an unofficial route; [apps/core/credentials/README.md](apps/core/credentials/README.md) covers the cookie setup and the terms-of-service caveat. Product Hunt is read through its official API; please read Product Hunt's API terms of service and use the connector within them.

## Install

One command on the machine that will run it: a Linux server, or Docker Desktop on a Mac or Windows (needs Docker with Compose v2, on amd64 or arm64):

```bash
curl -fsSL https://openmagpie.ai | sh
```

It makes an `openmagpie-server` folder in your home directory, writes its settings (with secrets of its own), asks where your LLM is (your account starts with it as its LLM connection), pulls the published images for the newest release and starts them. Then open the address it prints, `http://<this machine's address>`, from any browser that can reach the machine, and create your account. The first visitor to a fresh install lands on sign-up.

Prefer not to pipe a script into `sh`? Read it first, then run it:

```bash
curl -fsSLO https://openmagpie.ai/install.sh
less install.sh
sh install.sh
```

`magpie-admin` runs it from there: start, stop, upgrade, backup. [DEPLOY.md](DEPLOY.md) has every command and setting, HTTPS with a domain, installing a chosen release, and moving an older install in.

### Upgrading

```bash
magpie-admin upgrade          # the newest release, or one you name: magpie-admin upgrade vX.Y.Z
```

It fetches that release's install files, backs up the database, pulls its images and restarts; migrations run before anything else starts, and your data and `.env` stay.

Running a git checkout from before 0.20.0? Run `make upgrade` in it, then [move it in](DEPLOY.md#moving-a-git-install-in).

## Use it

Open the install's address and sign in: in the web app you make feeds and watches and see what they found. Or drive it from a terminal with the [magpie CLI](apps/cli/README.md#install):

```bash
magpie --server http://<address> auth login  # browser device flow; it remembers the server
magpie feed create                           # opens $EDITOR on a feed template (sources + retention)
magpie watch create                          # opens $EDITOR on a watch template (feeds + action chain)
magpie activity summary --action <action_id> # per-state run breakdown for any step
```

A watch's chain usually starts with a `semantic_filter` (your natural-language criteria and a threshold) and ends with a `webhook`, `slack`, `bower` or `log` step. A new watch runs on the posts its feeds collect from then on; [Watches](apps/cli/README.md#watches) covers starting one over posts they already have.

On a box with no browser, `magpie auth login --no-browser` prints a link to open on any device ([Sign in](apps/cli/README.md#sign-in) has tokens for scheduled jobs). Everything else the CLI does: the [magpie CLI reference](apps/cli/README.md). Every feed and watch field is in [config/README.md](config/README.md), and [examples/README.md](examples/README.md) has starter feeds and watches and a prompt for setting one up with an AI assistant.

## How it works

A `Feed` is a reusable, curated stream (a set of sources plus an item log). A `Watch` subscribes to one or more feeds and runs an ordered **action chain** over each new item: a `semantic_filter` gates the chain (a score below threshold stops it), and downstream `webhook` / `slack` / `bower` / `log` actions deliver what passes. One feed can back many watches, so you pay for source polling once.

```mermaid
flowchart TD
    SOURCES["Sources<br/>X/Twitter, YouTube, Reddit,<br/>Hacker News, RSS/Atom, Product Hunt"]
    FEED["Feed<br/>curated sources + item log"]
    WATCH["Watch<br/>subscribes to one or more feeds"]
    FILTER["semantic_filter<br/>scores each item against your description"]
    LLM["Your LLM<br/>any OpenAI-compatible /v1 API<br/>Ollama, vLLM, llama.cpp, LM Studio, OpenAI"]
    DELIVER["webhook / slack / bower / log<br/>instant or digest"]
    DROPPED["dropped"]

    SOURCES -- "poll" --> FEED
    FEED -- "new items" --> WATCH
    WATCH -- "action chain" --> FILTER
    FILTER -. "judged by" .-> LLM
    FILTER -- "at or above threshold" --> DELIVER
    FILTER -- "below threshold" --> DROPPED
```

Delivery is **instant** (per item) or **digest** (a window of items batched into one emission). A `webhook` step sends one self-describing body (instant and digest the same shape), a `slack` step posts a card to a Slack channel, a `bower` step adds a row to an OpenBower signal, and a `log` step writes it to the server log. [Send matches somewhere](apps/cli/README.md#send-matches-somewhere) has the webhook payload and setting up each.

## Features

| Layer | Shipped |
|---|---|
| Interfaces | the web app, the `magpie` CLI, the REST API (`/v1`) |
| Steps | `semantic_filter` (LLM-judged), `extract` (LLM-pulled fields), `webhook`, `slack` (a Slack channel), `bower` (OpenBower), `log` |
| Delivery modes | instant, digest |
| Webhook methods | `POST`, `PUT`, `PATCH` |
| Delivery audit | every webhook call recorded with the exact body sent (`magpie delivery`) |

## Roadmap

- **More connectors**: Facebook, TikTok, and Instagram (soon to be added), then Slack, LinkedIn, GitHub, Bluesky, and Mastodon.
- **More engines**: Anthropic's API, and a keyword engine for exact matches.
- **Learns from feedback**: thumbs up/down on past matches become few-shot examples for the next pass.
- **Run history in the payload**: a match's filter score and the steps it passed, as an opt-in webhook field.
- **Branching chains**: send matches down different paths, or run steps side by side.
- **Retention**: trim old run and delivery history.

## Develop it

To work on OpenMagpie itself, [CONTRIBUTING.md](CONTRIBUTING.md#development-setup) sets up the dev stack from a clone and the quickstart. The design rules are in [ARCHITECTURE.md](ARCHITECTURE.md) and [AGENTS.md](AGENTS.md).

## Support

- **Questions and ideas:** [GitHub Discussions](https://github.com/obris-dev/openmagpie/discussions).
- **Bugs and feature requests:** [an issue](https://github.com/obris-dev/openmagpie/issues/new/choose).
- **Security reports:** privately, as [SECURITY.md](SECURITY.md) describes.

## Documentation

- [DEPLOY.md](DEPLOY.md): the self-hosted install: its services, `magpie-admin`, every setting, backups and upgrades.
- [CONTRIBUTING.md](CONTRIBUTING.md): setting up the dev stack, the project structure, contribution flow, branch naming, running the checks.
- [CHANGELOG.md](CHANGELOG.md): notable changes per release.
- [magpie CLI reference](apps/cli/README.md): installing the CLI, signing in, and every task by command.
- [make/README.md](make/README.md): the important dev `make` commands (`make help` for the full list).
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md): how we work together.
- [ARCHITECTURE.md](ARCHITECTURE.md): the design principles every change follows.
- [AGENTS.md](AGENTS.md): cross-cutting design conventions, plus per-area notes: [apps/core](apps/core/AGENTS.md), [apps/cli](apps/cli/AGENTS.md), [web](web/AGENTS.md).

## Telemetry

OpenMagpie sends **anonymous** usage telemetry, **on by default** and easy to turn off. It helps prioritize what to build (which sources next? is setup too hard?) without ever sending your content. Turn it off with `magpie telemetry disable`, or `DO_NOT_TRACK=1` (`magpie-admin set DO_NOT_TRACK=1` on an install). Exactly what is and isn't collected: [apps/core/TELEMETRY.md](apps/core/TELEMETRY.md).

## License

OpenMagpie is open source under the [Apache License 2.0](LICENSE), with optional enterprise directories (`**/ee/`) reserved for future commercial features.
