"""One-shot data cleanup for the cause-only retry messages.

A run still due a retry used to store an error that also said what happens
next ("...; it will be retried.", "...and was reset to retry."). The web now
says that itself, from the run's retry time ("Retrying in 4m: <cause>"), so
those rows would read the next step twice. Rewrite them to the cause alone,
as `run_messages.TRANSIENT` / `TIMED_OUT` now store it.

Only unfinished FAILED rows (a retry still coming) carrying exactly the old
text are touched; finished runs keep what they recorded. The strings are
frozen here, not imported, so later wording changes don't rewrite history.
"""

from django.db import migrations

_REWORDED = {
    "A temporary problem occurred while running this action; it will be retried.": (
        "A temporary problem occurred while running this action."
    ),
    "The run exceeded its time limit and was reset to retry.": "The run exceeded its time limit.",
}


def _cause_only(apps, schema_editor):
    run = apps.get_model("watches", "WatchActionRun")
    for old, new in _REWORDED.items():
        run.objects.filter(state="failed", completed_at__isnull=True, error=old).update(error=new)


class Migration(migrations.Migration):
    dependencies = [
        ("watches", "0015_watchrun_watch_due_idx"),
    ]

    # Reverse is a no-op: the cause-only text reads correctly under either code.
    operations = [
        migrations.RunPython(_cause_only, migrations.RunPython.noop),
    ]
