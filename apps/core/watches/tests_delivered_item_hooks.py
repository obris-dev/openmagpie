"""A plugin's `delivered_item` / `delivered_item_order`: refused at registration when it
can't take the run detail's call, and its answer checked when it's read, so a
plugin's mistake never fails a run's drawer."""

from __future__ import annotations

from typing import Any, ClassVar
from unittest import mock

from django.test import SimpleTestCase

from openmagpie_schema.watch_actions import WatchActionConfigBase
from watches import registry as config_registry
from watches.actions import registry as actions_registry
from watches.actions.bower import BowerAction
from watches.actions.webhook import WebhookAction
from watches.delivered_item import check_delivered_item_hooks, delivered_item_order, delivered_item_values
from watches.models import WatchAction

_KIND = "pinger"


class _PingerConfig(WatchActionConfigBase):
    CONFIG_KIND: ClassVar[str] = _KIND


class _Pinger:
    kind = _KIND

    def run(self, action: Any, *, items: Any, context: Any) -> Any:
        raise NotImplementedError


class RegistrationTests(SimpleTestCase):
    def _register(self, action: object) -> None:
        with mock.patch.dict(actions_registry._REGISTRY):
            actions_registry.register(action)  # ty: ignore[invalid-argument-type]

    def test_a_hook_that_cant_take_the_call_is_refused_by_name(self) -> None:
        class _NotAMethod(_Pinger):
            delivered_item_order = ["title", "url"]

        class _NoKey(_Pinger):
            def delivered_item(self, delivery_body: dict[str, Any]) -> dict[str, Any] | None:
                return None

        class _NoConfig(_Pinger):
            def delivered_item_order(self) -> list[str]:
                return []

        for impl, name in (
            (_NotAMethod, "delivered_item_order"),
            (_NoKey, "delivered_item"),
            (_NoConfig, "delivered_item_order"),
        ):
            with self.subTest(impl=impl.__name__), self.assertRaisesRegex(ValueError, f"{impl.__name__}.{name}"):
                self._register(impl())

    def test_hooks_that_take_the_call_register(self) -> None:
        class _Good(_Pinger):
            # `key` as an ordinary parameter still takes the keyword call.
            def delivered_item(self, delivery_body: dict[str, Any], key: str) -> dict[str, Any] | None:
                return None

            def delivered_item_order(self, config: Any, /) -> list[str]:
                return []

        self._register(_Good())
        self._register(_Pinger())  # no hooks at all

    def test_the_built_in_kinds_hooks_take_the_call(self) -> None:
        for impl in (WebhookAction(), BowerAction()):
            with self.subTest(kind=impl.kind):
                check_delivered_item_hooks(impl)


class AnswerTests(SimpleTestCase):
    def _with(self, impl: object):
        return mock.patch.dict(actions_registry._REGISTRY, {_KIND: impl})

    def test_a_reader_that_answers_with_no_fields_reads_as_nothing_sent(self) -> None:
        class _Lists(_Pinger):
            def delivered_item(self, delivery_body: dict[str, Any], /, *, key: str) -> Any:
                return ["not", "fields"]

        with self._with(_Lists()), self.assertLogs("watches", "WARNING"):
            self.assertIsNone(delivered_item_values(_KIND, {}, key="k", delivery_id="d1"))

    def test_an_order_that_isnt_field_names_is_ignored(self) -> None:
        class _Numbers(_Pinger):
            def delivered_item_order(self, config: Any, /) -> Any:
                return [1, 2]

        step = WatchAction(kind=_KIND, config={})
        with (
            self._with(_Numbers()),
            mock.patch.dict(config_registry._REGISTRY, {_KIND: _PingerConfig}),
            self.assertLogs("watches", "WARNING"),
        ):
            self.assertEqual(delivered_item_order(step), [])
