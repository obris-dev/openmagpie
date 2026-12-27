"""Saving the CLI's config: the folder is made when it's missing, parents included."""

from __future__ import annotations

import os
import shutil
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from openmagpie.config import Config, config_dir, config_path, load, save


class SaveConfigTests(unittest.TestCase):
    def setUp(self) -> None:
        root = tempfile.mkdtemp(prefix="magpie-test-root.")
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        # A HOME that doesn't exist yet, as on a fresh account or a new HOME=.
        self.home = Path(root) / "new-home"
        home_patch = mock.patch.dict(os.environ, {"HOME": str(self.home)})
        home_patch.start()
        self.addCleanup(home_patch.stop)

    def test_save_makes_the_folder_and_its_parents(self) -> None:
        save(Config(server_url="http://openmagpie.example.com"))
        self.assertTrue(self.home.is_dir())
        self.assertTrue(config_path().is_file())
        self.assertEqual(stat.S_IMODE(config_dir().stat().st_mode), 0o700)
        self.assertEqual(load().server_url, "http://openmagpie.example.com")


if __name__ == "__main__":
    unittest.main()
