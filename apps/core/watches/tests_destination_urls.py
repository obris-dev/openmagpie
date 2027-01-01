"""Every address a step sends to (a `DestinationUrl` field, on any kind) is
checked against where the server may connect as it's saved."""

from typing import ClassVar

from django.test import SimpleTestCase
from pydantic import BaseModel

from openmagpie_schema.urls import DestinationUrl
from openmagpie_schema.watch_actions import BowerConfig, WatchActionConfigBase, WebhookConfig
from watches.policy import PolicyError, enforce_action_policy
from watches.registry import check_config_class

BLOCKED = "https://10.0.0.5/v1/ingest/t"
COLUMNS = {"title": "title"}


class _Plugin(WatchActionConfigBase):
    """A plugin that sends only to an address of its own: no saved resource."""

    CONFIG_KIND: ClassVar[str] = "test_url_sink"
    url: DestinationUrl


class _Nested(BaseModel):
    endpoint: DestinationUrl


class _NestedPlugin(WatchActionConfigBase):
    CONFIG_KIND: ClassVar[str] = "test_nested_sink"
    targets: list[_Nested]
    link: str = ""  # a URL it shows, not one it sends to: never checked


class DestinationUrlPolicyTests(SimpleTestCase):
    def _refused(self, config: WatchActionConfigBase) -> None:
        with self.settings(WEBHOOK_BLOCK_PRIVATE_IPS=True), self.assertRaises(PolicyError) as caught:
            enforce_action_policy(config)
        self.assertIn("blocked address", str(caught.exception))

    def test_each_built_in_address_is_checked(self) -> None:
        for config in (
            WebhookConfig.model_validate({"url": BLOCKED}),
            BowerConfig.model_validate({"delivery": "instant", "columns": COLUMNS, "url": BLOCKED}),
        ):
            with self.subTest(kind=config.CONFIG_KIND):
                self._refused(config)

    def test_a_saved_resource_has_no_address_of_its_own(self) -> None:
        saved = BowerConfig.model_validate({"delivery": "instant", "columns": COLUMNS, "signal_id": "0" * 26})
        self.assertEqual(saved.destination_urls(), [])
        with self.settings(WEBHOOK_BLOCK_PRIVATE_IPS=True):
            self.assertIs(enforce_action_policy(saved), saved)

    def test_a_plugin_with_only_its_own_address_registers_and_is_checked(self) -> None:
        check_config_class(_Plugin)
        self._refused(_Plugin(url=BLOCKED))

    def test_an_address_in_a_held_model_is_found(self) -> None:
        check_config_class(_NestedPlugin)
        config = _NestedPlugin(
            targets=[_Nested(endpoint="https://h.example.com/a"), _Nested(endpoint=BLOCKED)], link=BLOCKED
        )
        self.assertEqual(config.destination_urls(), ["https://h.example.com/a", BLOCKED])
        self._refused(config)
