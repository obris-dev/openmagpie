.PHONY: install-local-cli upgrade up build down restart reload-core-env restart-web logs logs-core logs-web local-exec local-manage local-test local-makemigrations local-dbshell local-migrate local-tick up-jobs down-jobs _job-up _jobs-running local-lint local-lint-fix local-types local-cli-test local-selfhost-test local-cli-check local-check rotate-secrets-key local-web local-web-reinstall local-web-shell local-cli-sync local-cli hooks

# Getting started is the curl|sh installer (scripts/quickstart/bootstrap.sh) or,
# in a clone, ./scripts/quickstart/run.sh. That orchestration lives in POSIX sh,
# make-free, so make stays the dev-loop interface.
#
# These targets call scripts via `./scripts/...` (make runs in a git checkout
# where the 100755 bit is intact). The quickstart scripts instead invoke each
# other via `sh ./script`, which doesn't depend on +x surviving a fresh clone
# or a tarball download.

install-local-cli: ## Install the local magpie CLI on your PATH (snapshot of this checkout)
	# Logic lives in scripts/install-local-cli.sh (POSIX sh) so the quickstart
	# can install the CLI without make ; this target is the dev-loop alias. The
	# script needs uv (and prints how to get it if missing).
	@./scripts/install-local-cli.sh --force

upgrade: ## Upgrade this install to the latest release (stop in-flight job passes, advance tag, rebuild, migrate, refresh CLI); data preserved
	@sh ./scripts/upgrade.sh

up: ## Start local Docker dev environment
	@sh -c '. ./scripts/quickstart/_lib.sh && refuse_while_rotating && ensure_env'
	docker compose up -d

build: ## Rebuild Docker images and start
	@sh -c '. ./scripts/quickstart/_lib.sh && refuse_while_rotating'
	@./scripts/check-docker.sh
	@sh -c '. ./scripts/quickstart/_lib.sh && ensure_env'
	docker compose up --build -d

down: ## Stop local Docker dev environment
	docker compose down

restart: ## Restart all services in place, keeping the old environment (after editing apps/core/.env, use `make reload-core-env`)
	@sh -c '. ./scripts/quickstart/_lib.sh && refuse_while_rotating'
	docker compose restart

rotate-secrets-key: ## Change the key that encrypts stored secrets (generates it, re-encrypts, updates apps/core/.env; core restarts)
	@# The job tickers run passes inside core; stop them around core's stop, as
	@# reload-core-env does (the script itself asks any other pass to stop), and
	@# start them again only if core came back up.
	@tickers=0; \
	if $(MAKE) --no-print-directory -s _jobs-running 2>/dev/null; then \
		$(MAKE) --no-print-directory down-jobs; tickers=1; \
	fi; \
	status=0; sh ./scripts/rotate-secrets-key.sh || status=$$?; \
	if [ $$tickers = 1 ]; then \
		if [ $$status = 0 ]; then $(MAKE) --no-print-directory up-jobs; \
		else echo "job tickers left stopped: run make up-jobs once core is up again"; fi; \
	fi; \
	exit $$status

reload-core-env: ## Load apps/core/.env changes into the backend (recreates core; stops and restarts the job tickers around it)
	@sh -c '. ./scripts/quickstart/_lib.sh && refuse_while_rotating'
	@# Stopping the tickers first means no pass is cut off mid-run holding its lock.
	@# With them down, down-jobs' lock clear is safe: nothing can start a new pass,
	@# and the recreate removes any that is still finishing. Without them (passes
	@# from local-tick or cron), only signal the passes: a scheduler outside our
	@# control may be mid-pass, and a blanket clear would free its live lock.
	@if $(MAKE) --no-print-directory -s _jobs-running 2>/dev/null; then \
		echo "job tickers are running: stopping them for the reload, restarting after"; \
		$(MAKE) --no-print-directory down-jobs; \
		tickers=1; \
	else \
		echo "signaling any in-container job passes to stop gracefully..."; \
		$(MAKE) --no-print-directory local-manage CMD="stop_due_jobs" || true; \
	fi; \
	docker compose up -d --wait --force-recreate core || { \
		echo "core did not come up healthy; job tickers left stopped (run make up-jobs once it is)"; exit 1; }; \
	if [ -n "$$tickers" ]; then $(MAKE) --no-print-directory up-jobs; fi

restart-web: ## Restart just the web container (app + marketing + blog); use when host-side edits have confused its dev server
	docker compose restart web

logs: ## Tail all Docker container logs
	docker compose logs -f

logs-core: ## Tail Django logs
	docker compose logs -f core

logs-web: ## Tail Next.js web logs (app + marketing + blog)
	docker compose logs -f web

local-exec: ## Run a command in a container (e.g. make local-exec SVC=core CMD="uv run ruff check .")
	docker compose exec $(SVC) $(CMD)

local-manage: ## Run Django manage.py command (e.g. make local-manage CMD=shell)
	$(MAKE) local-exec SVC=core CMD="uv run --package openmagpie-core python apps/core/manage.py $(CMD)"

local-test: ## Run Django tests: every app, or ARGS (e.g. make local-test ARGS="--keepdb integrations.openbower.tests_signals")
	# Run from apps/core: the apps are importable as top-level there, so Django's
	# test discovery finds them all, and a label (`integrations.openbower`)
	# resolves. From the repo-root cwd it finds zero.
	docker compose exec core sh -c 'cd apps/core && uv run --package openmagpie-core python manage.py test --noinput $(ARGS)'

local-makemigrations: ## Generate Django migration files (e.g. make local-makemigrations ARGS="myapp")
	$(MAKE) local-manage CMD="makemigrations $(ARGS)"

local-dbshell: ## Open a psql shell on the Postgres db service
	docker compose exec db psql -U openmagpie -d openmagpie

local-migrate: ## Run Django database migrations + ensure cache table exists + bootstrap OAuth Application
	# The full manual DB setup / re-run (e.g. after `makemigrations`), the same
	# command the quickstart and a self-hosted install's setup run.
	$(MAKE) local-manage CMD=prepare_database

local-tick: ## Run one pipeline pass: poll feeds -> trigger watches -> run backfills -> drain runs -> flush digests -> send email -> clean deleted feeds -> check due LLM connections
	$(MAKE) local-manage CMD="poll_due_feeds"
	$(MAKE) local-manage CMD="process_due_watches"
	$(MAKE) local-manage CMD="process_due_backfills"
	$(MAKE) local-manage CMD="process_due_runs"
	$(MAKE) local-manage CMD="process_due_digests"
	$(MAKE) local-manage CMD="send_outbound_emails"
	$(MAKE) local-manage CMD="emit_telemetry_heartbeat"
	$(MAKE) local-manage CMD="clean_deleted_feeds"
	$(MAKE) local-manage CMD="check_due_connections"

# Background tickers: each stage on its OWN cadence (they're decoupled ;
# poll writes items, trigger enqueues runs, drain executes them). Every
# command but the heartbeat (which self-throttles on its own row) is a
# SingleFlightCommand, so a pass that outlasts its interval just self-skips
# the next tick; loops never stack. pid+log per stage live
# under .jobs/ (gitignored). Override any cadence: make up-jobs DRAIN_INTERVAL=30
# (Prod scheduling = plain cron per command on these cadences; no flock /
# singleton infra needed, since the command self-skips overlaps.)
JOBS_DIR := .jobs
JOB_NAMES := poll trigger backfill drain digest email heartbeat tokens cleanup secrets connections
POLL_INTERVAL ?= 300
TRIGGER_INTERVAL ?= 300
BACKFILL_INTERVAL ?= 60
DRAIN_INTERVAL ?= 60
DIGEST_INTERVAL ?= 60
EMAIL_INTERVAL ?= 60
# The heartbeat command self-throttles to ~once/day; this is just how often it's
# given a chance to fire, so a coarse hourly poke is plenty.
HEARTBEAT_INTERVAL ?= 3600
# Deletes expired and long-revoked OAuth tokens (every session refresh mints a
# new pair), so the token tables stay small. Daily is plenty.
TOKENS_INTERVAL ?= 86400
# Deletes deleted feeds' items in batches (a feed delete queues them).
CLEANUP_INTERVAL ?= 60
# Deletes secrets nothing points at any more (left by a save or delete that
# failed partway; only ones over an hour old). Rare, so daily is plenty.
SECRETS_INTERVAL ?= 86400
# Checks the LLM connections whose turn has come (a new one at once, then 15 minutes after each check).
CONNECTIONS_INTERVAL ?= 60

up-jobs: ## Start poll/trigger/backfill/drain/digest/email/heartbeat/tokens/cleanup/secrets/connections as independent background tickers
	@mkdir -p $(JOBS_DIR)
	@# Pre-flight: a lock held BEFORE we start anything is suspicious (a prior
	@# run's orphan or another machine), and the new tickers would skip every
	@# pass until it clears or its lease lapses (JOB_LOCK_LEASE_SECONDS). Warn,
	@# don't block (|| true), but DON'T hide stderr:
	@# a failed check (container down, cache unreachable) should be visible.
	@$(MAKE) --no-print-directory local-manage CMD="clear_job_locks --all --dry-run" || true
	@$(MAKE) --no-print-directory _job-up NAME=poll    CMD=poll_due_feeds      INTERVAL=$(POLL_INTERVAL)
	@$(MAKE) --no-print-directory _job-up NAME=trigger CMD=process_due_watches INTERVAL=$(TRIGGER_INTERVAL)
	@$(MAKE) --no-print-directory _job-up NAME=backfill CMD=process_due_backfills INTERVAL=$(BACKFILL_INTERVAL)
	@$(MAKE) --no-print-directory _job-up NAME=drain   CMD=process_due_runs    INTERVAL=$(DRAIN_INTERVAL)
	@$(MAKE) --no-print-directory _job-up NAME=digest  CMD=process_due_digests INTERVAL=$(DIGEST_INTERVAL)
	@$(MAKE) --no-print-directory _job-up NAME=email   CMD=send_outbound_emails INTERVAL=$(EMAIL_INTERVAL)
	@$(MAKE) --no-print-directory _job-up NAME=heartbeat CMD=emit_telemetry_heartbeat INTERVAL=$(HEARTBEAT_INTERVAL)
	@$(MAKE) --no-print-directory _job-up NAME=tokens  CMD=clear_expired_tokens INTERVAL=$(TOKENS_INTERVAL)
	@$(MAKE) --no-print-directory _job-up NAME=cleanup CMD=clean_deleted_feeds INTERVAL=$(CLEANUP_INTERVAL)
	@$(MAKE) --no-print-directory _job-up NAME=secrets CMD=clean_orphaned_secrets INTERVAL=$(SECRETS_INTERVAL)
	@$(MAKE) --no-print-directory _job-up NAME=connections CMD=check_due_connections INTERVAL=$(CONNECTIONS_INTERVAL)

_job-up:
	@# Print the command name (CMD) alongside the ticker name so the start
	@# output maps to the job-lock names from `clear_job_locks` (e.g. the
	@# `poll` ticker runs `poll_due_feeds`, whose lock is `feeds.poll_due_feeds`).
	@if [ -f $(JOBS_DIR)/$(NAME).pid ] && kill -0 $$(cat $(JOBS_DIR)/$(NAME).pid) 2>/dev/null; then \
		echo "$(NAME) ($(CMD)) already running (pid $$(cat $(JOBS_DIR)/$(NAME).pid))"; \
	else \
		nohup sh -c 'while true; do $(MAKE) local-manage CMD=$(CMD); sleep $(INTERVAL); done' \
			>> $(JOBS_DIR)/$(NAME).log 2>&1 & echo $$! > $(JOBS_DIR)/$(NAME).pid; \
		echo "$(NAME) ($(CMD)) started (pid $$(cat $(JOBS_DIR)/$(NAME).pid)) every $(INTERVAL)s -> $(JOBS_DIR)/$(NAME).log"; \
	fi

_jobs-running:
	@# Succeeds if any up-jobs ticker is alive, fails if none is.
	@for n in $(JOB_NAMES); do \
		if [ -f $(JOBS_DIR)/$$n.pid ] && kill -0 $$(cat $(JOBS_DIR)/$$n.pid) 2>/dev/null; then exit 0; fi; \
	done; exit 1

down-jobs: ## Stop the background tickers started by up-jobs (signal in-flight passes, then clear locks)
	@for n in $(JOB_NAMES); do \
		if [ -f $(JOBS_DIR)/$$n.pid ]; then \
			kill $$(cat $(JOBS_DIR)/$$n.pid) 2>/dev/null; rm -f $(JOBS_DIR)/$$n.pid; echo "$$n stopped"; \
		else echo "$$n not running"; fi; \
	done
	@# The kill above stops the host ticker loops, but a pass already running INSIDE
	@# the container is an orphaned docker-exec child it never reaches. Signal those so
	@# each releases its lock and exits gracefully (the lock releases at once; the core
	@# process then lingers until its in-flight judges finish). Otherwise stop/start
	@# cycles pile up concurrent long-running passes. clear_job_locks covers a hard kill.
	@echo "signaling any in-container job passes to stop gracefully..."
	@$(MAKE) --no-print-directory local-manage CMD="stop_due_jobs" || true
	@echo "best-effort clearing any locks a hard-killed pass left behind..."
	@$(MAKE) --no-print-directory local-manage CMD="clear_job_locks --all" || true

local-web: ## Start (or restart) the Next.js dev container (app + marketing + blog) and tail its logs
	docker compose up -d web
	docker compose logs -f web

local-web-reinstall: ## Recreate the web container so it re-runs pnpm install (after adding a web dependency), then tail logs
	docker compose up -d --force-recreate web
	docker compose logs -f web

local-web-shell: ## Open a shell in the web container
	docker compose exec web sh

local-cli-sync: ## Sync the uv workspace (one root .venv for all members)
	uv sync
	@echo "Run: make local-cli ARGS=\"auth login\""

local-cli: ## Run the magpie CLI via uv (e.g. make local-cli ARGS="auth login")
	uv run --package openmagpie magpie $(ARGS)

local-lint: ## Run linters (ruff + whitespace/final-newline on tracked text files)
	$(MAKE) local-exec SVC=core CMD="uv run ruff check ."
	$(MAKE) local-exec SVC=core CMD="uv run ruff format --check ."
	./scripts/check-whitespace.sh

local-lint-fix: ## Auto-fix lint issues
	$(MAKE) local-exec SVC=core CMD="uv run ruff check --fix ."
	$(MAKE) local-exec SVC=core CMD="uv run ruff format ."
	./scripts/check-whitespace.sh --fix

local-types: ## Run ty static type checker (core + shared schema pkg + schema_sync tool; the CLI is local-cli-check's)
	$(MAKE) local-exec SVC=core CMD="uv run --package openmagpie-core ty check apps/core packages/openmagpie-schema tools/schema_sync"

local-cli-test: ## Run the CLI's tests on the host: every file, or ARGS (e.g. make local-cli-test ARGS="-p test_connection.py")
	uv run --no-sync python -m unittest discover -s apps/cli/tests $(ARGS)

local-selfhost-test: ## Run magpie-admin's and the CI scripts' tests on the host: every file, or ARGS (e.g. make local-selfhost-test ARGS="-f valid_port"; needs bats: brew install bats-core, or apt install bats)
	bats selfhost/tests scripts/ci/tests $(ARGS)

local-cli-check: ## Type-check and test the CLI on the host (its deps aren't in the core image)
	uv sync --all-packages
	uv run --no-sync ty check apps/cli
	uv run --no-sync python -m unittest discover -s apps/cli/tests

local-schema: ## Regenerate the shared JSON Schema (packages/openmagpie-schema/schema.json) from the models
	$(MAKE) local-exec SVC=core CMD="uv run --package openmagpie-core python -m tools.schema_sync.generate"

local-check: ## Run lint + types + tests (pre-commit habit)
	$(MAKE) local-lint
	$(MAKE) local-types
	$(MAKE) local-cli-check
	$(MAKE) local-test

# Hidden (no ## so it stays out of `make help`): the quickstart installs hooks,
# this is the fallback if it was skipped (e.g. uv wasn't present then).
hooks:
	@./scripts/hooks.sh
