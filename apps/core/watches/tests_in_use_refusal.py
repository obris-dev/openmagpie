"""A resource's delete refused while steps use it (`ResourceInUseResponse`):
each resource kind keeps the code installed clients match, the code is always
its kind's, and a kind a newer server adds still reads."""

from django.test import SimpleTestCase
from pydantic import ValidationError

from openmagpie_schema.resource_refusals import ResourceInUseCode, ResourceInUseResponse, in_use_code
from openmagpie_schema.watch_enums import ActionResourceKind

USED = {"watch_count": 1, "watches": [], "detail": "Point the steps at another first."}


class InUseRefusalTests(SimpleTestCase):
    def test_every_resource_kind_keeps_the_code_clients_know(self) -> None:
        # FAILS (an installed CLI shows a refused delete as an unknown error) if a kind's code changes.
        self.assertEqual(
            {kind: in_use_code(kind) for kind in ActionResourceKind},
            {
                ActionResourceKind.WEBHOOK: "webhook_in_use",
                ActionResourceKind.OPENBOWER_SIGNAL: "openbower_signal_in_use",
                ActionResourceKind.LLM_CONNECTION: "llm_connection_in_use",
                ActionResourceKind.SLACK_CONNECTION: "slack_connection_in_use",
            },
        )

    def test_no_code_reads_as_a_connection_problem(self) -> None:
        # FAILS (the CLI reads a refused delete as a connection it can't use) if a code starts
        # with the prefix a `ConnectionNeededResponse`'s does.
        for code in ResourceInUseCode:
            with self.subTest(code=code):
                self.assertFalse(code.startswith("connection_"))

    def test_the_code_is_filled_in_from_the_kind(self) -> None:
        refusal = ResourceInUseResponse.model_validate({**USED, "resource_kind": "slack_connection"})
        self.assertEqual(refusal.error, ResourceInUseCode.SLACK_CONNECTION)

    def test_a_refusal_with_another_kinds_code_is_refused(self) -> None:
        # FAILS (a client shown another kind's refusal) if a kind and its code can disagree.
        with self.assertRaises(ValidationError):
            ResourceInUseResponse.model_validate({**USED, "resource_kind": "llm_connection", "error": "webhook_in_use"})

    def test_a_newer_servers_kind_reads_as_its_plain_name(self) -> None:
        body = {**USED, "resource_kind": "discord_connection", "error": "discord_connection_in_use"}
        refusal = ResourceInUseResponse.model_validate(body)
        self.assertEqual((refusal.resource_kind, refusal.error), ("discord_connection", "discord_connection_in_use"))
