"""The Slack app OpenMagpie posts as (`manifest.yaml`, the one copy of it)
as a link to Slack's Create New App page with it filled in: Slack's
`?new_app=1&manifest_json=` link (its "Sharing manifests" guide). The
person picks the workspace and creates it there. Also the name its bot
goes by there (`bot_name`), for inviting it to a channel."""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any
from urllib.parse import quote

import yaml

MANIFEST_PATH = Path(__file__).parent / "manifest.yaml"
CREATE_APP_URL = "https://api.slack.com/apps?new_app=1&manifest_json="


@cache
def _manifest() -> dict[str, Any]:
    return yaml.safe_load(MANIFEST_PATH.read_text())


def create_app_url() -> str:
    """Slack's Create New App page with the manifest filled in, as compact
    JSON (YAML's comments and spacing would only lengthen the link)."""
    return CREATE_APP_URL + quote(json.dumps(_manifest(), separators=(",", ":")), safe="")


def bot_name() -> str:
    """The bot's display name in the workspace (`/invite @<it>`)."""
    return str(_manifest()["features"]["bot_user"]["display_name"])
