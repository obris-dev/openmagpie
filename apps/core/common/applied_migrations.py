"""Which of a database's applied migrations this version doesn't have: a
database (a dump) from a newer OpenMagpie, which this version can't run.

A migration counts only when it's numbered and above its app's highest
number this version knows, for an app this version has. It knows the
migrations on disk and those a squash on disk replaces (Django's
`replacements`, as `migrate --prune` reads them), so an older database's
rows for squashed migrations don't count, wherever the squash sits.
"""

from django.db import connection
from django.db.migrations.loader import MigrationLoader
from django.db.migrations.recorder import MigrationRecorder


class NoMigrationHistory(Exception):
    """The database has no migration history: not an OpenMagpie database."""


def _number(name: str) -> int | None:
    """A migration's leading number (`0042_x` gives 42), or None if it has none."""
    head = name.split("_", 1)[0]
    return int(head) if head.isdigit() else None


def migrations_ahead(
    applied: set[tuple[str, str]],
    on_disk: set[tuple[str, str]],
    replaced: set[tuple[str, str]] | frozenset[tuple[str, str]] = frozenset(),
) -> list[str]:
    """The applied migrations above each app's highest numbered one this
    version knows (on disk, or replaced by a squash on disk), as `app.name`,
    sorted."""
    top: dict[str, int] = {}
    for app, name in on_disk | replaced:
        number = _number(name)
        if number is not None:
            top[app] = max(top.get(app, number), number)
    ahead = []
    for app, name in applied:
        number = _number(name)
        if number is not None and app in top and number > top[app]:
            ahead.append(f"{app}.{name}")
    return sorted(ahead)


def database_migrations_ahead() -> list[str]:
    """The default database's migrations this version doesn't have. Raises
    NoMigrationHistory when it has none to compare."""
    if not MigrationRecorder(connection).has_table():
        raise NoMigrationHistory("This database has no migration history, so it isn't an OpenMagpie database.")
    loader = MigrationLoader(connection)
    replaced = {key for squash in loader.replacements.values() for key in squash.replaces}
    return migrations_ahead(set(loader.applied_migrations), set(loader.disk_migrations), replaced)
