"""The env helpers' parsing: a value that can't be what it names stops boot."""

import os
from unittest import mock

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase

from common.env import env_host


class EnvHostTests(SimpleTestCase):
    def _read(self, value: str) -> str:
        with mock.patch.dict(os.environ, {"X_HOST": value}):
            return env_host("X_HOST")

    def test_a_host_name_or_ip_is_kept(self) -> None:
        # FAILS (a usable alias stops boot) if a name, an IP, or a compose service name is refused.
        for value in ("host.docker.internal", "ollama", "proj_ollama_1", "192.168.0.10", "[fd00::1]", "[::1]"):
            with self.subTest(value):
                self.assertEqual(self._read(f" {value} "), value)

    def test_unset_or_empty_is_empty(self) -> None:
        self.assertEqual(self._read(""), "")
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(env_host("X_HOST"), "")

    def test_anything_else_stops_boot(self) -> None:
        # FAILS (a broken value shows up later as the user's bad address) if one of these is let through.
        for value in (
            "http://host.docker.internal",
            "host.docker.internal:11434",
            "host/v1",
            ".",
            "-host",
            "a..b",
            "fd00::1",
            "[:]",
            "[1.2.3.4]",
        ):
            with self.subTest(value), self.assertRaises(ImproperlyConfigured):
                self._read(value)
