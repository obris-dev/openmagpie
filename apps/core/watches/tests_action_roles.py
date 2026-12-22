"""Which built-in kinds filter and which send to a receiver: the registry's
answer (Activity's setup, a step's Send test). The web lists the same roles
per kind (`STEP_KINDS` in `watches/_lib/step-forms`, held by its own test);
a kind moving between them changes both."""

from django.test import SimpleTestCase

from openmagpie_schema.watch_enums import BUILTIN_ACTION_KINDS, WatchActionKind
from watches.actions.registry import delivery_action_kinds, filter_kinds


class BuiltinActionRolesTests(SimpleTestCase):
    def test_the_builtin_filters_and_deliveries(self) -> None:
        self.assertEqual(filter_kinds() & BUILTIN_ACTION_KINDS, {WatchActionKind.SEMANTIC_FILTER})
        self.assertEqual(
            delivery_action_kinds() & BUILTIN_ACTION_KINDS,
            {WatchActionKind.WEBHOOK, WatchActionKind.BOWER},
        )
