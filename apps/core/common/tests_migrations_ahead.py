"""migrations_ahead: a database with migrations past this version's exits 3 and
names them; one with none, or only old squashed ones, exits 0; one with no
migration history is an error."""

from io import StringIO
from unittest import mock

from django.core.management import CommandError, call_command
from django.db import connection
from django.db.migrations.recorder import MigrationRecorder
from django.test import SimpleTestCase, TestCase

from common.applied_migrations import migrations_ahead
from common.commands import CHECK_HOLDS_EXIT_CODE


class MigrationsAheadRuleTests(SimpleTestCase):
    ON_DISK = {("feeds", "0001_initial"), ("feeds", "0012_x"), ("feeds", "__first__"), ("accounts", "0003_y")}

    def test_none_ahead(self) -> None:
        self.assertEqual(migrations_ahead({("feeds", "0012_x"), ("accounts", "0003_y")}, self.ON_DISK), [])

    def test_past_the_top_counts(self) -> None:
        applied = {("feeds", "0013_newer"), ("accounts", "0004_newer"), ("feeds", "0012_x")}
        self.assertEqual(migrations_ahead(applied, self.ON_DISK), ["accounts.0004_newer", "feeds.0013_newer"])

    def test_squashed_ones_below_the_top_dont(self) -> None:
        self.assertEqual(migrations_ahead({("feeds", "0005_squashed_away")}, self.ON_DISK), [])

    def test_an_app_this_version_doesnt_have_doesnt(self) -> None:
        self.assertEqual(migrations_ahead({("gone", "0099_z")}, self.ON_DISK), [])

    def test_a_squash_at_the_top_knows_what_it_replaces(self) -> None:
        on_disk = {("feeds", "0001_squashed_0012_x")}
        replaced = {("feeds", f"{n:04d}_m") for n in range(1, 13)}
        self.assertEqual(migrations_ahead({("feeds", "0005_m")}, on_disk, replaced), [])
        self.assertEqual(migrations_ahead({("feeds", "0013_newer")}, on_disk, replaced), ["feeds.0013_newer"])

    def test_unnumbered_ones_dont(self) -> None:
        self.assertEqual(migrations_ahead({("feeds", "custom_name")}, self.ON_DISK), [])


class MigrationsAheadCommandTests(TestCase):
    def test_this_database_exits_0(self) -> None:
        call_command("migrations_ahead")

    def test_a_newer_migration_exits_3_and_is_named(self) -> None:
        MigrationRecorder(connection).record_applied("feeds", "9999_future")
        out = StringIO()
        with self.assertRaises(SystemExit) as raised:
            call_command("migrations_ahead", stdout=out)
        self.assertEqual(raised.exception.code, CHECK_HOLDS_EXIT_CODE)
        self.assertEqual(out.getvalue().strip(), "feeds.9999_future")

    def test_no_migration_history_is_an_error(self) -> None:
        with mock.patch.object(MigrationRecorder, "has_table", return_value=False), self.assertRaises(CommandError):
            call_command("migrations_ahead")
