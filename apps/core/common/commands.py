"""SingleFlightCommand: a management command that won't run twice at once.

Scheduled jobs (poll / trigger / drain) are launched on a cadence, and a
pass can outlast its interval (a deep drain backlog judges items
synchronously). Subclassing this makes a second launch of the SAME command
log and skip while one is in flight, instead of piling up behind it. The
lock key defaults to the command's own file name (its invocation name), so
each command single-flights against itself, never against the others.

Built on `job_lock` (cache/DB-backed via `named_lock`), so it serializes
across processes AND machines, and releases via the lock's finally on a
normal exit or exception. `execute` also installs a handler that turns
SIGTERM into a SystemExit so the finally still runs WHEN the signal
reaches this process (a k8s pod stop, a direct `kill` of the run).
`make down-jobs` now delivers that SIGTERM to the in-container runs (via
the `stop_due_jobs` command, since killing the host-side ticker wrapper
alone never reaches them), so the handler fires and each lock releases
cleanly. Only a hard SIGKILL / OOM / power loss skips it; there the lock
LAPSES on its own: the job lock is a short liveness lease
(`JOB_LOCK_LEASE_SECONDS`, minutes) that `execute` renews from a
background thread for as long as the pass runs, so a dead holder's lock
expires within one window however the pass was launched or killed
(`clear_job_locks` remains the immediate manual release). The renewer gives
up after `JOB_LOCK_MAX_HOLD_SECONDS` (a day, well past the longest measured
pass) so a hung-but-alive pass cannot hold the job forever. Single-flight is a
convenience (don't stack passes on one box), not a correctness bound: the
drain is a SingleFlightCommand but its CAS claim makes concurrent execution
safe, so it fans out N-wide WITHIN a pass (process_due_runs --concurrency)
and could fan out across machines by dropping to plain BaseCommand.
"""

import logging
import signal
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, ClassVar

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.management import get_commands, load_command_class
from django.core.management.base import BaseCommand

from common.lease_renewer import LeaseRenewer
from common.locks import job_lock

logger = logging.getLogger(__name__)

# A check command's answer to the script that runs it (magpie-admin): exits
# with this when what it checks for holds, 0 when it doesn't; anything else
# means it couldn't tell.
CHECK_HOLDS_EXIT_CODE = 3


class CheckCommand(BaseCommand):
    """A command that answers a question for a script, by its exit code
    (CHECK_HOLDS_EXIT_CODE or 0), with any detail on stdout's last lines (the
    app's logs share stdout). It skips Django's system checks, which would
    print their warnings into every answer; the install's setup runs them."""

    requires_system_checks = []


# The marker every management-command module path contains. The default
# lock name is the segment AFTER it (the file = the invocation name).
_COMMANDS_MARKER = ".management.commands."


@contextmanager
def _sigterm_as_systemexit() -> Iterator[None]:
    """While active, translate SIGTERM into a SystemExit so `with` finally
    blocks run on a graceful stop.

    Python's default SIGTERM action terminates the process WITHOUT unwinding
    the stack, so `finally` (and thus the job_lock release) never runs and
    the lock orphans until its TTL. Raising SystemExit instead lets the
    stack unwind normally. Only installs in the main thread (signal.signal
    requires it); restores the prior handler on exit. SIGKILL / power loss
    stay uncatchable, so the TTL remains the failsafe for those."""
    if threading.current_thread() is not threading.main_thread():
        yield
        return

    def _raise(signum: int, _frame: Any) -> None:
        raise SystemExit(128 + signum)

    previous = signal.signal(signal.SIGTERM, _raise)
    try:
        yield
    finally:
        signal.signal(signal.SIGTERM, previous)


class SingleFlightCommand(BaseCommand):
    """BaseCommand that holds `job_lock(<job name>)` for the duration of a run.

    The job name defaults to the command's APP-QUALIFIED name,
    `<app>.<command>`, both pulled from the
    `<app>.management.commands.<command>` module path, so each command
    single-flights against itself, and two apps that happen to ship a
    same-named command don't collide on one lock. Set the `job_name` class
    attribute to override it (e.g. to share one lock across commands)."""

    # None -> derive `<app>.<command>` from the module (see resolve_job_name).
    job_name: ClassVar[str | None] = None

    def resolve_job_name(self) -> str:
        """The lock key for this command: the explicit `job_name` override,
        else the app-qualified `<app>.<command>` derived from the module.

        Validates the derived case: the default only makes sense for a real
        `management/commands/<name>.py` module, so if this class lives
        anywhere else (and gave no `job_name`) we'd be locking on a
        misleading key ; fail loud and point at the fix instead."""
        if self.job_name:
            return self.job_name
        module = type(self).__module__
        app, sep, command = module.partition(_COMMANDS_MARKER)
        if not sep:
            raise ImproperlyConfigured(
                f"{type(self).__name__}.__module__={module!r} is not a management-command module; "
                "set a `job_name` class attribute to name its single-flight lock explicitly."
            )
        return f"{app}.{command}"

    def execute(self, *args: Any, **options: Any) -> Any:
        name = self.resolve_job_name()
        # SIGTERM handler OUTSIDE the lock: on a graceful stop the SystemExit
        # unwinds through job_lock's finally (release) first, then restores
        # the prior handler.
        with _sigterm_as_systemexit(), job_lock(name) as lease:
            if not lease:
                logger.info("job %s already running; skipping this pass", name)
                self.stdout.write(f"{name} already running; skipping")
                return None
            # Renew for the whole pass (inside the lock, outside the body) so
            # the short TTL is a liveness window, not a cap on pass length.
            renewer = LeaseRenewer(
                lease,
                label=name,
                lease_seconds=settings.JOB_LOCK_LEASE_SECONDS,
                max_hold=settings.JOB_LOCK_MAX_HOLD_SECONDS,
            )
            with renewer:
                return super().execute(*args, **options)


def iter_single_flight_commands() -> Iterator[tuple[str, SingleFlightCommand]]:
    """Yield (command_name, instance) for every registered SingleFlightCommand.

    Walks the command registry so callers need no hardcoded job list and can't
    drift as jobs are added or renamed. Skips (with a log) any command that fails
    to import or resolve, so one bad command never strands the sweep. Shared by
    `clear_job_locks` (which wants each job's lock name via resolve_job_name) and
    `stop_due_jobs` (which matches command names against the running processes)."""
    for command_name, app in get_commands().items():
        try:
            command = load_command_class(app, command_name)
        except Exception as exc:
            logger.warning("iter_single_flight_commands: skipping %r; could not load: %s", command_name, exc)
            continue
        if isinstance(command, SingleFlightCommand):
            yield command_name, command
