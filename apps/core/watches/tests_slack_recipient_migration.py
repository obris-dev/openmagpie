"""Migration 0024: a Slack step's `channel_id` / `user_id` (and their names)
fold into one `recipient`, and back; a step of another kind, or one already
folded, is left alone."""

import importlib
from unittest import mock

import ulid
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase

from watches.models import WatchAction

_MIGRATION = importlib.import_module("watches.migrations.0024_slack_recipient")


def _apps_before_0024():
    """The models as 0024 sees them (its dependencies applied), not today's."""
    loader = MigrationExecutor(connection).loader
    return loader.project_state(_MIGRATION.Migration.dependencies).apps


class SlackRecipientMigrationTests(TestCase):
    def setUp(self) -> None:
        self.account_id = ulid.ulid()
        self.path_id = ulid.ulid()
        self.rank = 0

    def _step(self, kind: str, config: dict) -> WatchAction:
        self.rank += 1
        return WatchAction.objects.create(
            account_id=self.account_id, path_id=self.path_id, kind=kind, config=config, rank=self.rank
        )

    def test_a_channel_and_a_user_fold_into_one_recipient_and_back(self) -> None:
        channel = self._step(
            "slack", {"connection_id": "c1", "channel_id": "C0123ABCD", "channel_name": "launches", "message": "hi"}
        )
        user = self._step(
            "slack",
            {"connection_id": "c1", "channel_id": "", "channel_name": "", "user_id": "U0123ABCD", "user_name": "Ada"},
        )
        folded = self._step("slack", {"connection_id": "c1", "recipient": {"kind": "channel", "id": "C1", "name": ""}})
        webhook = self._step("webhook", {"url": "https://openmagpie.example.com/hook", "channel_id": "kept"})
        apps = _apps_before_0024()
        with mock.patch.object(_MIGRATION, "_BATCH", 1):  # one row a batch: every page is read
            _MIGRATION.recipient_forward(apps, None)
        for row in (channel, user, folded, webhook):
            row.refresh_from_db()
        self.assertEqual(
            channel.config,
            {
                "connection_id": "c1",
                "message": "hi",
                "recipient": {"kind": "channel", "id": "C0123ABCD", "name": "launches"},
            },
        )
        self.assertEqual(
            user.config, {"connection_id": "c1", "recipient": {"kind": "user", "id": "U0123ABCD", "name": "Ada"}}
        )
        self.assertEqual(folded.config["recipient"], {"kind": "channel", "id": "C1", "name": ""})
        self.assertEqual(webhook.config["channel_id"], "kept")  # another kind's config isn't read

        _MIGRATION.recipient_back(apps, None)
        channel.refresh_from_db()
        user.refresh_from_db()
        self.assertEqual(
            channel.config,
            {"connection_id": "c1", "message": "hi", "channel_id": "C0123ABCD", "channel_name": "launches"},
        )
        self.assertEqual(
            user.config,
            {"connection_id": "c1", "channel_id": "", "channel_name": "", "user_id": "U0123ABCD", "user_name": "Ada"},
        )
