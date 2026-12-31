"""Each kind's role (`ActionRole`), and which kinds send to a receiver: the
registry's answers (Activity's lists and setup, a step's Send test), and what
`register` holds a plugin's role to. The web lists each kind's role too
(`STEP_KINDS` in `watches/_lib/step-forms`, held by its own test): its filter
and delivery match these, and its other is extract. A kind moving between
them changes both."""

from unittest import mock

from django.test import SimpleTestCase

from openmagpie_schema.watch_actions import WebhookConfig
from openmagpie_schema.watch_enums import BUILTIN_ACTION_KINDS, WatchActionKind
from watches.actions import registry as actions_registry
from watches.actions._delivery_action import HttpDeliveryAction
from watches.actions.protocol import ActionRole, DeliveryAction, role_of
from watches.actions.registry import delivery_action_for, delivery_kinds, filter_kinds


class BuiltinActionRolesTests(SimpleTestCase):
    def test_each_builtin_has_its_role(self) -> None:
        roles = {kind: role_of(actions_registry.get(kind)) for kind in BUILTIN_ACTION_KINDS}
        self.assertEqual(
            roles,
            {
                WatchActionKind.SEMANTIC_FILTER: ActionRole.FILTER,
                WatchActionKind.EXTRACT: ActionRole.EXTRACT,
                WatchActionKind.WEBHOOK: ActionRole.DELIVERY,
                WatchActionKind.BOWER: ActionRole.DELIVERY,
                WatchActionKind.SLACK: ActionRole.DELIVERY,
                WatchActionKind.LOG: ActionRole.DELIVERY,
            },
        )

    def test_the_builtin_filters_and_deliveries(self) -> None:
        self.assertEqual(filter_kinds() & BUILTIN_ACTION_KINDS, {WatchActionKind.SEMANTIC_FILTER})
        self.assertEqual(
            delivery_kinds() & BUILTIN_ACTION_KINDS,
            {WatchActionKind.WEBHOOK, WatchActionKind.BOWER, WatchActionKind.SLACK, WatchActionKind.LOG},
        )

    def test_only_the_receivers_send_a_test(self) -> None:
        # The log delivers but has no receiver: no Send a test.
        testable = {kind for kind in BUILTIN_ACTION_KINDS if delivery_action_for(kind) is not None}
        self.assertEqual(testable, {WatchActionKind.WEBHOOK, WatchActionKind.BOWER, WatchActionKind.SLACK})


class _Plugin:
    kind = "plugin_kind"


class _Sender(HttpDeliveryAction[WebhookConfig]):
    kind = "plugin_sender"
    config_class = WebhookConfig
    log_label = "plugin sender"


class PluginRoleRegistrationTests(SimpleTestCase):
    def _register(self, impl: object) -> None:
        with mock.patch.dict(actions_registry._REGISTRY, clear=False):
            actions_registry.register(impl)  # ty: ignore[invalid-argument-type]

    def test_a_plugin_with_a_role_or_none_registers(self) -> None:
        for role in (None, *ActionRole):
            impl = _Plugin()
            if role is not None:
                impl.role = role  # ty: ignore[unresolved-attribute]
            with self.subTest(role=role):
                self._register(impl)

    def test_a_role_that_isnt_an_action_role_is_refused(self) -> None:
        for bad in ("delivery", True, 1):
            impl = _Plugin()
            impl.role = bad  # ty: ignore[unresolved-attribute]
            with self.subTest(role=bad), self.assertRaises(ValueError):
                self._register(impl)

    def test_a_kind_on_a_delivery_base_must_deliver(self) -> None:
        class _Sink(DeliveryAction):
            kind = "plugin_sink"

        class _FilteringSender(_Sender):
            role = ActionRole.FILTER

        class _FilteringSink(_Sink):
            role = ActionRole.FILTER

        self._register(_Sender())
        self._register(_Sink())
        for impl in (_FilteringSender(), _FilteringSink()):
            with self.subTest(impl=type(impl).__name__), self.assertRaises(ValueError):
                self._register(impl)
