# Running OpenMagpie yourself

The self-hosted install: what it runs, how to operate it, and every setting it reads. The [README](README.md#install) has the one-line install. Developing OpenMagpie runs a different stack (a git checkout, `make`): see [CONTRIBUTING.md](CONTRIBUTING.md#development-setup).

## What it is

An install is one folder (`~/openmagpie-server` by default) holding:

| File | What it is |
|------|------------|
| `compose.yaml` | the services, at the images of one release |
| `Caddyfile` | the address: `/v1` to the API, everything else to the web app |
| `env.example` | the settings `install` starts `.env` from, each with what it does |
| `.env` | this install's settings and secrets (keep it with your backups) |
| `magpie-admin.sh`, `lib/` | the operator command and its parts |
| `files.txt` | the list of the files above that come with a release |
| `backups/` | database dumps `magpie-admin backup` writes |

It runs the published images (`ghcr.io/obris-dev/openmagpie-core`, `openmagpie-web`) at `OPENMAGPIE_VERSION`, for amd64 and arm64. A new release's images follow it by a few minutes, so an install or upgrade to it right after it's published can find none yet: run it again shortly.

## Installing a chosen release

The one-line install takes the newest release. To install one from v0.20.0 on (see [the releases](https://github.com/obris-dev/openmagpie/releases)), name it to the installer:

```bash
curl -fsSLO https://openmagpie.ai/install.sh
OPENMAGPIE_VERSION=vX.Y.Z sh install.sh
```

Run where there's already an install, it upgrades that install to the release instead; an install never goes back to an older one. A release before v0.20.0 installs as that release's quickstart, a git checkout.

## The services

| Service | What it runs |
|---------|--------------|
| `caddy` | the one address, on ports 80 and 443 (see [Ports](#ports)): `/v1/*` and `/healthz` to `core`, everything else to `web` |
| `db` | Postgres 16; its data lives in the `openmagpie-selfhost_pgdata` volume (not published to the host) |
| `setup` | once per start, before the rest: the migrations, the cache table, the CLI's sign-in app |
| `core` | the API (gunicorn) |
| `cron` | the background passes (polling feeds, running watches, sending, checking LLM and Slack connections, the cleanups), on the schedule in the image's `apps/core/crontab` |
| `web` | the web app |
| `address` | prints the address the install is opened at (`OpenMagpie is running at http://…`) in the logs each time it starts: the one service on the host's network, so the only one that sees this machine's address |
| `flaresolverr` | optional: fetches pages behind anti-bot challenges. Turn it on with `magpie-admin set COMPOSE_PROFILES=challenge SOURCE_CHALLENGE_BYPASS_URL=http://flaresolverr:8191/v1`; off with `magpie-admin unset COMPOSE_PROFILES SOURCE_CHALLENGE_BYPASS_URL` |

## magpie-admin

Running the install is `magpie-admin` (on your PATH once installed, or `sh magpie-admin.sh` in the folder). It runs Docker Compose in the install's folder underneath, so the compose commands still work for anyone who wants them. Core and cron refuse to start after an unfinished key change however they're started. What compose alone doesn't do is check the ports first, ask running passes to finish before a stop, or stop a service whose profile was turned off.

| Command | Does |
|---------|------|
| `status` | each service and how it is (running, healthy, stopped), the version and the address |
| `versions` | the current version, and the newest release if it's not up to date (stable releases only; the releases page lists every one) |
| `start` / `stop` / `restart` | start it, applying any change to `.env`; stop it (the data stays); or both |
| `logs [service...]` | follow the logs, the last 100 lines first: every service, or the ones named (`setup` for a start that fails, `core` for the API, `cron` for the background passes, `web`, `caddy`, `db`, `address`). `--no-follow` prints and stops; `docker compose logs` options pass through (`--since 10m`) |
| `settings` | the settings in `.env`, secrets hidden |
| `set KEY=VALUE...` | change settings and apply them (core, cron and setup restart for any change, their running passes asked to finish first; Caddy and the address line for the address and ports) |
| `unset KEY...` | go back to a setting's default, and apply it |
| `install [vX.Y.Z]` | write `.env` with fresh secrets, ask where the LLM is, pull and start; puts `magpie-admin` on your PATH |
| `upgrade [vX.Y.Z]` | the newest release, or the one named: its images and install files, a backup, a restart (migrations run first); never to an older release |
| `backup [file]` | a database dump in `backups/`, named for the version it's from |
| `restore <file>` | replace the database with a dump (asks first, backs up first) |
| `import <checkout>` | move a git-checkout install in (below) |
| `password <email>` | change an account's password (asks for it on the terminal) |
| `rotate-key` | change the encryption key (below) |

## Settings (.env)

| Setting | Default | What it does |
|---------|---------|--------------|
| `OPENMAGPIE_VERSION` | the release installed | the images to run |
| `OPENMAGPIE_ADDRESS` | `:80` | `:80` serves plain HTTP at any address; a domain serves HTTPS (below) |
| `OPENMAGPIE_HTTP_PORT`, `OPENMAGPIE_HTTPS_PORT` | `80`, `443` | the host ports |
| `DJANGO_SECRET_KEY`, `SECRETS_ENCRYPTION_KEY`, `POSTGRES_PASSWORD` | written by install | secrets; the encryption key opens saved secrets (connections' keys, saved webhooks) and changes only as below; the database keeps the Postgres password it was made with, so leave that one as it is |
| `ENGINE_BASE_URL`, `ENGINE_MODEL`, `ENGINE_API_KEY` | Ollama on this machine | the LLM the first account starts with, read once: any OpenAI-compatible `/v1` endpoint; one on this machine is `localhost`. On an upgrade, every account there gets it. After that an account's LLMs are its LLM connections (that one is its default, named for its host), and changing these changes no account |
| `ENGINE_REASONING_EFFORT` | unset | the reasoning that first connection starts with: how much a thinking model (Qwen3.5, DeepSeek-R1) reasons before it answers; `none` turns its thinking off. Read once, like the three above |
| `ACCOUNTS_SIGNUP` | `open` | `first`: only the server's first account, then sign-up closes |
| `ALLOWED_HOSTS` | any | serve only these names (its internal ones, `core`, `localhost` and `127.0.0.1`, are always kept) |
| `WEBHOOK_BLOCK_PRIVATE_IPS`, `SOURCE_BLOCK_PRIVATE_IPS`, `WEBHOOK_REQUIRE_HTTPS` | `false` | keep webhooks and sources off private and plain-HTTP addresses |
| `LLM_BLOCK_PRIVATE_IPS` | `false` | keep accounts' LLM connections off private addresses; apart from the above, so a local LLM keeps working when webhooks are kept off your network |
| `LLM_LOCALHOST_ALIAS` | `host.docker.internal` | the name core reaches this machine by: an LLM connection's address on `localhost`, `127.0.0.1`, `[::1]` or `0.0.0.0` is reached there, and shown as typed (other addresses, and webhooks, sources and OpenBower, as typed). On Linux an LLM there has to listen beyond 127.0.0.1 (Ollama: `OLLAMA_HOST=0.0.0.0`). An `https://` one has its certificate checked against this name. Empty: `localhost` is core's own container |
| `PRODUCT_HUNT_TOKEN` | unset | your Product Hunt developer token; Product Hunt sources need it |
| `TWITTER_COOKIE_AUTH_TOKEN`, `TWITTER_COOKIE_CT0` | unset | your x.com sign-in cookies (`auth_token`, `ct0`); X/Twitter sources need them |
| `DO_NOT_TRACK` | unset | `1` turns off the anonymous usage telemetry |

`magpie-admin set KEY=VALUE` changes one and applies it (`magpie-admin settings` lists them). Editing `.env` by hand works too: `magpie-admin start` applies it. `set` and `unset` refuse a few: `OPENMAGPIE_VERSION` (`upgrade` changes it), `SECRETS_ENCRYPTION_KEY` and `SECRETS_NEW_ENCRYPTION_KEY` (`rotate-key`), `POSTGRES_PASSWORD` (the database keeps the one it was made with), and `COMPOSE_PROJECT_NAME` and `COMPOSE_FILE` (the install's data lives under its own). A value is written as given, so `set` refuses one compose would read differently: with a line break, a `$`, a ` #`, or quotes or spaces at either end.

**Who can reach the install is yours to decide.** By default it answers at any address, anyone who reaches it can make an account, and webhooks and sources may reach your own network. That suits a machine on a home or office network. If it's reachable from the internet, close it down with the settings above (`ACCOUNTS_SIGNUP=first` once you've made your account, `ALLOWED_HOSTS`, the private-address blocks).

## Ports

Caddy publishes port 80 (HTTP) and 443 (HTTPS), and every `magpie-admin` command that starts it checks the ports it doesn't hold yet are free, before Caddy starts. If another program has one, it stops and names it, with two ways on: use another port (it suggests free ones), or stop what's using it.

- **On an install that has started before,** another port is `magpie-admin set OPENMAGPIE_HTTP_PORT=8080` (or `OPENMAGPIE_HTTPS_PORT=8443`). During an import, the message adds the `magpie-admin import` to run after.
- **On a first install,** run its install again with the port named, and it's kept. The message gives the exact line, for example `OPENMAGPIE_HTTPS_PORT=8443 sh ~/openmagpie-server/magpie-admin.sh install vX.Y.Z`.
- **With a domain,** 80 and 443 themselves are needed (certificates, HTTPS): stop what's using them. A domain with other ports set is refused.

With plain HTTP (the `:80` default) the HTTPS port carries nothing, so moving it changes nothing you'd notice. Moving HTTP changes the address to `http://<address>:<port>`. `magpie-admin set` refuses a port that's in use.

## A domain and HTTPS

Point a domain at the machine (an A record), open ports 80 and 443 to it, then:

```bash
magpie-admin set OPENMAGPIE_ADDRESS=magpie.example.com
```

Caddy gets a certificate from Let's Encrypt, renews it, and redirects HTTP to HTTPS; session cookies become Secure. The certificate needs the domain reachable from the internet; on a LAN- or VPN-only name, keep `:80`.

## Backups

```bash
magpie-admin backup                         # backups/openmagpie-<version>-<date>-<time>.dump
magpie-admin restore backups/<file>.dump    # replaces the database with it
```

A restore loads the dump beside the database and swaps it in only once it loaded whole, so a bad file leaves the database as it was. A dump from a newer version than the install runs is refused, naming the migrations it has that the install doesn't: upgrade first. When the quickstart's example account (`local@openmagpie.local`) still has its default password, the restore asks you to change it before the web app starts, or doesn't start the web app if no one is at a terminal. `upgrade` and `restore` each leave a backup of what was there in `backups/`.

Keep `.env` with the dumps: without its `SECRETS_ENCRYPTION_KEY`, saved secrets in a restored database can't be read.

## Changing the encryption key

If `.env` may have leaked:

```bash
magpie-admin rotate-key
```

It makes a new key, stops core and cron, re-encrypts every saved secret with it a batch at a time, writes it to `.env` in place of the old one, and starts them again. If it's cut off, run it again: it finishes with the key it started, and core and cron won't start until it has. Never change the key by hand: a new key can't open what the old one sealed. A new key doesn't undo a leak of the database along with the old key: then replace the credentials themselves where they were issued.

## Moving a git install in

Before 0.20.0 the only install was the quickstart's git checkout running the dev stack. To move one into a self-hosted install, install fresh, then import it (here the checkout is at `~/openmagpie`, the quickstart's default):

```bash
curl -fsSL https://openmagpie.ai | OPENMAGPIE_IMPORT_FROM=~/openmagpie sh
# or, into an existing fresh install:
magpie-admin import ~/openmagpie
```

`make upgrade` in the checkout offers the same once it's on a release that has the self-hosted install: run it once more after the upgrade that gets it there (an upgrade finishes with the version of the script it started with). The new install never goes into the checkout's own folder. The import:

1. stops the checkout's background passes and its API and web app;
2. dumps its database, then stops it;
3. loads the dump here (refused if the checkout is on a newer version than this install), and migrates it to this release;
4. copies its encryption key, LLM settings and any tuning into this `.env` (not what this install sets itself: its environment, secret key, database, addresses and cookies);
5. asks you to change the quickstart's example account password (`local@openmagpie.local`) if it's still the default, before the web app starts.

It refuses, before stopping anything, an install that already has accounts and a checkout still on the example encryption key (`make rotate-secrets-key` in it first). The checkout is left stopped, not changed: `make up` and `make up-jobs` in it bring it back as it was. Signed-in browsers sign in again at the new address; the CLI signs in once against it with `magpie --server http://<address> auth login`.
