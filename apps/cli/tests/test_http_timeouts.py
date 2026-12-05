"""The API client's timeouts: a short connect limit, a longer read limit.

A host that silently drops packets is tried once per resolved address, each
with the full connect timeout, so the connect limit is what bounds that hang.

Stdlib `unittest`, like the rest of the CLI tests. Run with:
  uv run --package openmagpie python -m unittest discover -s apps/cli/tests
"""

from __future__ import annotations

import unittest

from openmagpie.config import Config
from openmagpie.http import MagpieClient


class ClientTimeoutTests(unittest.TestCase):
    def test_connect_is_bounded_separately_from_read(self) -> None:
        client = MagpieClient(Config(server_url="http://127.0.0.1:8000"))
        self.addCleanup(client.close)

        timeout = client._client.timeout

        self.assertEqual(timeout.connect, 5.0)
        self.assertEqual(timeout.read, 30.0)


if __name__ == "__main__":
    unittest.main()
