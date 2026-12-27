"""The self-hosted install's completion event."""

import io
from unittest import mock

from django.core.management import call_command
from django.test import TestCase

from telemetry.constants import Surface
from telemetry.models import TelemetryMode
from telemetry.service import TelemetryService


class InstallCompletedTests(TestCase):
    @mock.patch("telemetry.client.get_client")
    def test_sends_install_completed_from_the_system(self, get_client):
        call_command("emit_install_completed", stdout=io.StringIO())
        fake = get_client.return_value
        fake.capture.assert_called_once()
        args, kwargs = fake.capture.call_args
        self.assertEqual(args[0], "install_completed")
        self.assertEqual(kwargs["properties"]["surface"], Surface.SYSTEM.value)
        # The command exits right away: what it queued is sent before it does.
        fake.flush.assert_called_once()

    @mock.patch("telemetry.client.get_client")
    def test_sends_nothing_when_telemetry_is_off(self, get_client):
        TelemetryService.Global.set_mode(TelemetryMode.OFF.value)
        get_client.return_value.capture.reset_mock()
        call_command("emit_install_completed", stdout=io.StringIO())
        get_client.return_value.capture.assert_not_called()
