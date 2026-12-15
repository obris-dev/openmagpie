"""What a run records about the inputs it went without, and how a removal a
step's inputs stand in the way of is refused: pure, no database."""

from __future__ import annotations

from typing import get_args

from django.test import SimpleTestCase
from pydantic import ValidationError

from openmagpie_schema.watch import WatchActionRunWire
from openmagpie_schema.watch_actions import (
    MISSING_INPUTS_KEY,
    MissingInput,
    MissingReason,
    StepOutput,
    WatchActionConfigBase,
    WebhookConfig,
)
from openmagpie_schema.watch_enums import WatchActionRunState
from watches.actions.protocol import ActionResult
from watches.operations.result_missing import with_missing
from watches.registry import get_config_class
from watches.services.watches._step_input_checks import (
    STEPS_NAMED_IN_REFUSAL,
    ChainStep,
    StepInUseError,
    refuse_removal,
)

URL = "https://hooks.example.com/in"
MISSING = [MissingInput(key="who", step="01EXT", field="company", reason=MissingReason.NOT_RUN)]


def _taker(step_id: str, takes_from: str) -> ChainStep:
    config = WebhookConfig(url=URL, fields={"who": StepOutput(step=takes_from, field="company")})
    return ChainStep(id=step_id, kind="webhook", config=config)


class MissingOnTheResultTests(SimpleTestCase):
    def test_a_finished_run_records_what_it_went_without(self) -> None:
        result = with_missing(ActionResult(state=WatchActionRunState.SUCCEEDED, result={"status": 200}), MISSING)
        self.assertEqual(result.result["missing"][0]["key"], "who")

    def test_a_failed_run_records_nothing_until_it_finishes(self) -> None:
        # It's retried; the digest flush records nothing on a FAILED batch either.
        failed = ActionResult(state=WatchActionRunState.FAILED, error="timeout")
        self.assertNotIn("missing", with_missing(failed, MISSING).result)

    def test_a_known_reason_reads_back_as_the_enum_and_a_new_one_as_text(self) -> None:
        known = MissingInput.model_validate({**MISSING[0].model_dump(mode="json")})
        self.assertIsInstance(known.reason, MissingReason)
        later = MissingInput.model_validate({**MISSING[0].model_dump(mode="json"), "reason": "skipped_by_rule"})
        self.assertEqual(later.reason, "skipped_by_rule")


class RefuseRemovalTests(SimpleTestCase):
    def test_a_step_taking_its_own_output_can_still_go(self) -> None:
        refuse_removal("01SELF", [_taker("01SELF", "01SELF")])  # saved before that was refused

    def test_names_the_first_steps_in_the_way_and_counts_the_rest(self) -> None:
        chain = [ChainStep(id="01EXT", kind="extract", config=None)]
        chain += [_taker(f"01HOOK{i}", "01EXT") for i in range(STEPS_NAMED_IN_REFUSAL + 2)]
        with self.assertRaises(StepInUseError) as caught:
            refuse_removal("01EXT", chain)
        self.assertEqual(len(caught.exception.takers), STEPS_NAMED_IN_REFUSAL)
        self.assertIn("Step 6 (webhook) and 2 more take values from this step", str(caught.exception))


class InputErrorPathTests(SimpleTestCase):
    def test_a_bad_output_reference_is_keyed_under_a_tag_no_field_shares(self) -> None:
        # The union's tag rides in the error's path: it must not read as StepOutput's `step`.
        with self.assertRaises(ValidationError) as caught:
            WebhookConfig.model_validate({"url": URL, "fields": {"who": {"step": "01EXT", "field": ""}}})
        self.assertEqual(caught.exception.errors()[0]["loc"], ("fields", "who", "step_output", "field"))

    def test_an_entry_with_a_key_a_later_release_adds_still_reads(self) -> None:
        # An older CLI reads stored configs through this model: a new key must not break it.
        stored = {"url": URL, "fields": {"who": {"step": "01EXT", "field": "company", "added_later": 1}}}
        config = WebhookConfig.model_validate(stored)
        self.assertEqual(config.fields["who"], StepOutput(step="01EXT", field="company"))


class MissingInputsKeyTests(SimpleTestCase):
    def test_every_kind_that_takes_inputs_declares_where_missing_goes(self) -> None:
        # The operations layer writes `missing` onto any such kind's result; one
        # whose result model doesn't declare it would hide it from typed reads.
        outer = get_args(get_args(WatchActionRunWire)[0])
        for member in get_args(get_args(outer[0])[0]):
            kind = str(member.model_fields["kind"].default)
            if get_config_class(kind).input_map is WatchActionConfigBase.input_map:
                continue  # takes no inputs
            result_model = get_args(member.model_fields["result"].annotation)[0]
            self.assertIn(MISSING_INPUTS_KEY, result_model.model_fields, kind)
