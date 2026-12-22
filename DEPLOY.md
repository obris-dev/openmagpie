# Running OpenMagpie yourself

The self-hosted install: what it runs, how to operate it, and every setting it reads. The [README](README.md#install) has the one-line install. Developing OpenMagpie runs a different stack (a git checkout, `make`): see the README's quickstart.

## What it is

An install is one folder (`~/openmagpie-server` by default) holding:

| File | What it is |
|------|------------|
| `compose.yaml` | the services, at the images of one release |
| `Caddyfile` | the address: `/v1` to the API, everything else to the web app |
| `.env` | this install's settings and secrets (keep it with your backups) |
| `magpie-admin.sh`, `lib/` | the operator command and its helpers |
| `backups/` | database dumps `magpie-admin backup` writes |

It runs the published images (`ghcr.io/obris-dev/openmagpie-core`, `openmagpie-web`) at `OPENMAGPIE_VERSION`. Nothing is built on the machine.

## The services

| Service | What it runs |
|---------|--------------|
| `caddy` | the one address, on ports 80 and 443: `/v1/*` and `/healthz` to `core`, everything else to `web` |
| `db` | Postgres 16; its data lives in the `openmagpie-selfhost_pgdata` volume (not published to the host) |
| `setup` | once per start, before the rest: the migrations, the cache table, the CLI's sign-in app |
| `core` | the API (gunicorn) |
| `cron` | the background passes (polling feeds, running watches, sending, the cleanups), on the schedule in the image's `apps/core/crontab` |
| `web` | the web app |
| `address` | prints the address the install is opened at (`OpenMagpie is running at http://…`) in the logs each time it starts: the one service on the host's network, so the only one that sees this machine's address |
| `flaresolverr` | optional: fetches pages behind anti-bot challenges. Turn it on with `COMPOSE_PROFILES=challenge` and `SOURCE_CHALLENGE_BYPASS_URL=http://flaresolverr:8191/v1` in `.env`, then `docker compose up -d` |

Day to day it's plain compose, from the install's folder: `docker compose ps`, `docker compose up -d` (after editing `.env`), `docker compose down` (stops it; the data stays in its volumes). `magpie-admin logs` follows what it's doing.

## magpie-admin

For what compose can't do on its own (`magpie-admin` once installed, or `sh magpie-admin.sh` in the folder):

| Command | Does |
|---------|------|
| `install [vX.Y.Z]` | write `.env` with fresh secrets, ask where the LLM is, pull and start; puts `magpie-admin` on your PATH |
| `upgrade [vX.Y.Z]` | the newest release, or the one named: its images and install files, a backup, a restart (migrations run first); never to an older release |
| `backup [file]` | a database dump in `backups/`, named for the version it's from |
| `restore <file>` | replace the database with a dump (asks first, backs up first) |
| `logs [service...]` | follow the logs, the last 100 lines first: every service, or the ones named (`setup` for a start that fails, `core` for the API, `cron` for the background passes, `web`, `caddy`, `db`). `docker compose logs` options pass through (`--since 10m`, `--no-follow`) |
| `import <checkout>` | move a git-checkout install in (below) |

## Settings (.env)

| Setting | Default | What it does |
|---------|---------|--------------|
| `OPENMAGPIE_VERSION` | the release installed | the images to run |
| `OPENMAGPIE_ADDRESS` | `:80` | `:80` serves plain HTTP at any address; a domain serves HTTPS (below) |
| `OPENMAGPIE_HTTP_PORT`, `OPENMAGPIE_HTTPS_PORT` | `80`, `443` | the host ports |
| `DJANGO_SECRET_KEY`, `SECRETS_ENCRYPTION_KEY`, `POSTGRES_PASSWORD` | written by install | secrets; the encryption key opens saved secrets (connections' keys, saved webhooks) and changes only as below; the database keeps the Postgres password it was made with, so leave that one as it is |
| `ENGINE_BASE_URL`, `ENGINE_MODEL`, `ENGINE_API_KEY` | Ollama on this machine | the LLM that judges posts: any OpenAI-compatible `/v1` endpoint; one on this machine is `host.docker.internal` |
| `ACCOUNTS_SIGNUP` | `open` | `first`: only the server's first account, then sign-up closes |
| `ALLOWED_HOSTS` | any | serve only these names (its internal ones, `core` and `localhost`, are always kept) |
| `WEBHOOK_BLOCK_PRIVATE_IPS`, `SOURCE_BLOCK_PRIVATE_IPS`, `WEBHOOK_REQUIRE_HTTPS` | `false` | keep webhooks and sources off private and plain-HTTP addresses |
| `DO_NOT_TRACK` | unset | `1` turns off the anonymous usage telemetry |

After editing `.env`, `docker compose up -d` applies it.

**Who can reach the install is yours to decide.** By default it answers at any address, anyone who reaches it can make an account, and webhooks and sources may reach your own network. That suits a machine on a home or office network. If it's reachable from the internet, close it down with the settings above (`ACCOUNTS_SIGNUP=first` once you've made your account, `ALLOWED_HOSTS`, the private-address blocks).

## A domain and HTTPS

Point a domain at the machine (an A record), open ports 80 and 443 to it, then in `.env`:

```bash
OPENMAGPIE_ADDRESS=magpie.example.com
```

`docker compose up -d`, and Caddy gets a certificate from Let's Encrypt, renews it, and redirects HTTP to HTTPS; session cookies become Secure. The certificate needs the domain reachable from the internet; on a LAN- or Tailscale-only name, keep `:80`.

## Backups

```bash
magpie-admin backup                         # backups/openmagpie-<date>.dump
magpie-admin restore backups/<file>.dump    # replaces the database with it
```

A restore loads the dump beside the database and swaps it in only once it loaded whole, so a bad file leaves the database as it was. A dump from a newer version than the install runs is refused: upgrade first. `upgrade` and `restore` each leave a backup of what was there in `backups/`.

Keep `.env` with the dumps: without its `SECRETS_ENCRYPTION_KEY`, saved secrets in a restored database can't be read.

## Changing the encryption key

Never by hand: a new key can't open what the old one encrypted. Make a new key (`openssl rand -base64 32 | tr '+/' '-_'`), add it as `SECRETS_NEW_ENCRYPTION_KEY` in `.env`, then:

```bash
docker compose stop core cron
docker compose run --rm core uv run --no-sync --package openmagpie-core python apps/core/manage.py rotate_secrets
```

It re-encrypts every saved secret a batch at a time (run it again with the same new key if it stops). Then make the new key `SECRETS_ENCRYPTION_KEY`, remove `SECRETS_NEW_ENCRYPTION_KEY`, and `docker compose up -d`.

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

It refuses, before stopping anything, an install that already has accounts and a checkout still on the example encryption key (`make rotate-secrets-key` in it first). The checkout is left stopped, not changed: `docker compose up -d` and `make up-jobs` in it bring it back as it was. Signed-in browsers sign in again at the new address; the CLI signs in once against it with `magpie --server http://<address> auth login`.
