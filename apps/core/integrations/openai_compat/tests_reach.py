"""Where an LLM connection's address is reached: on localhost, at the name
this server reaches its own machine by when it has one; else as typed."""

from django.test import SimpleTestCase

from integrations.openai_compat.reach import is_loopback, reached_url

ALIAS = "host.docker.internal"


class ReachedUrlTests(SimpleTestCase):
    def test_an_address_on_localhost_is_reached_at_the_alias_with_its_port_and_path(self) -> None:
        # FAILS (a local LLM unreachable from the container) if localhost is called as typed.
        cases = {
            "http://localhost:11434/v1": f"http://{ALIAS}:11434/v1",
            "http://LOCALHOST:11434/v1": f"http://{ALIAS}:11434/v1",
            "http://127.0.0.1:1234/v1": f"http://{ALIAS}:1234/v1",
            "http://[::1]:8000/v1": f"http://{ALIAS}:8000/v1",
            "https://localhost/v1": f"https://{ALIAS}/v1",
            "http://0.0.0.0:11434/v1": f"http://{ALIAS}:11434/v1",
        }
        for typed, reached in cases.items():
            with self.subTest(typed):
                self.assertEqual(reached_url(typed, ALIAS), reached)

    def test_any_other_address_is_reached_as_typed(self) -> None:
        # FAILS (a LAN or hosted LLM called at this machine) if more than localhost is swapped.
        for typed in (
            "http://localhost.example.com:11434/v1",
            "http://192.168.0.10:11434/v1",
            "https://api.openai.com/v1",
            "http://127.0.0.2:11434/v1",
        ):
            with self.subTest(typed):
                self.assertEqual(reached_url(typed, ALIAS), typed)
                self.assertFalse(is_loopback(typed))

    def test_with_no_alias_localhost_is_reached_as_typed(self) -> None:
        # FAILS (core run bare can't reach its own machine) if an empty alias still swaps.
        self.assertEqual(reached_url("http://localhost:11434/v1", ""), "http://localhost:11434/v1")
