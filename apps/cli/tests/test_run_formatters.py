"""RunFormatter.detail_fields per kind: the `magpie activity get` detail view.
The interactive detail must surface a kind's result blob, not a state-only row.
Stdlib unittest; run:
  uv run --package openmagpie python -m unittest discover -s apps/cli/tests
"""

from __future__ import annotations

import unittest

from openmagpie.commands.activity_detail import _ATTEMPT_WORDS, ExtractRunFormatter, FilterRunFormatter, _delivery_lines
from openmagpie_schema.watch import WatchActionRunView, WatchActionRunWire, build_watch_action_run_wire
from openmagpie_schema.watch_actions import ExternalContentStatus
from openmagpie_schema.watch_enums import WatchActionDeliveryState


def _run(result: dict, kind: str = "extract") -> WatchActionRunWire:
    # `kind` selects the union member (ExtractRunWire), which validates the raw
    # result dict into a typed ExtractResult, mirroring the server builder.
    return build_watch_action_run_wire(
        kind=kind, id="01R", watch_id="01W", action_id="01A", feed_item_id="01F", state="succeeded", result=result
    )


class ExtractRunFormatterTests(unittest.TestCase):
    def test_surfaces_extracted_fields_status_and_enrichment(self) -> None:
        run = _run(
            {
                "extracted": {"company": "Acme", "event": "launch"},
                "status": "complete",
                "enrichment_status": ExternalContentStatus.INCLUDED.value,
            }
        )
        fields = dict(ExtractRunFormatter().detail_fields(run))
        self.assertEqual(fields["company"], "Acme")  # the hydrated fields, not just state
        self.assertEqual(fields["event"], "launch")
        self.assertEqual(fields["status"], "complete")  # completeness signal
        self.assertEqual(fields["enrichment"], ExternalContentStatus.INCLUDED.value)

    def test_not_applicable_enrichment_is_omitted(self) -> None:
        run = _run(
            {"extracted": {}, "status": "empty", "enrichment_status": ExternalContentStatus.NOT_APPLICABLE.value}
        )
        fields = dict(ExtractRunFormatter().detail_fields(run))
        self.assertNotIn("enrichment", fields)  # nothing to say -> omitted, like the filter formatter

    def test_an_unfilled_field_reads_not_found(self) -> None:
        run = _run({"extracted": {"company": "Acme", "event": ""}, "status": "partial"})
        self.assertEqual(dict(ExtractRunFormatter().detail_fields(run))["event"], "-")  # console.EMPTY


class FilterRunFormatterTests(unittest.TestCase):
    def test_shows_the_bar_and_model_the_run_was_judged_by(self) -> None:
        run = _run({"passed": True, "score": 0.91, "threshold": 0.8, "model": "gpt-x"}, kind="semantic_filter")
        fields = dict(FilterRunFormatter().detail_fields(run))
        self.assertEqual((fields["passes at"], fields["engine model"]), ("0.80", "gpt-x"))

    def test_an_older_run_has_no_bar(self) -> None:
        run = _run({"passed": True, "score": 0.91}, kind="semantic_filter")
        self.assertNotIn("passes at", dict(FilterRunFormatter().detail_fields(run)))


class DeliveryLinesTests(unittest.TestCase):
    def _view(self, *, state: str, sent: dict | None) -> WatchActionRunView:
        return WatchActionRunView.model_validate(
            {
                "run": _run({"http_status": 200}, kind="webhook").model_dump(),
                "delivery": {
                    "id": "01D",
                    "watch_id": "01W",
                    "action_id": "01A",
                    "delivery": "digest",
                    "method": "POST",
                    "state": state,
                    "target_host": "hooks.example.com",
                    "http_status": 200 if state == "succeeded" else None,
                    "item_count": 12,
                    "item": sent,
                },
            }
        )

    def test_where_it_went_its_batch_and_what_it_delivered(self) -> None:
        lines = _delivery_lines(self._view(state="succeeded", sent={"title": "Coach hired", "note": None}))
        self.assertEqual(
            lines,
            [
                ("delivered to", "POST hooks.example.com"),
                ("result", "HTTP 200"),
                ("batch", "12 posts"),
                ("delivered: title", "Coach hired"),
                ("delivered: note", "-"),
            ],
        )

    def test_a_failed_attempt_reads_as_tried(self) -> None:
        lines = dict(_delivery_lines(self._view(state="failed", sent={"title": "x"})))
        self.assertEqual(lines["tried"], "POST hooks.example.com")
        self.assertNotIn("result", lines)  # it never got an answer
        self.assertIn("tried: title", lines)

    def test_a_multi_line_value_prints_on_one_line(self) -> None:
        lines = dict(_delivery_lines(self._view(state="succeeded", sent={"body": "First line.\n\n  Second\tline."})))
        self.assertEqual(lines["delivered: body"], "First line. Second line.")

    def test_every_attempt_state_has_words(self) -> None:
        # Every state the contract has, so a new one fails here, not in `get`.
        for state in WatchActionDeliveryState:
            with self.subTest(state=state.value):
                self.assertIn(state, _ATTEMPT_WORDS)
                lines = dict(_delivery_lines(self._view(state=state.value, sent=None)))
                self.assertIn(_ATTEMPT_WORDS[state][0], lines)

    def test_an_attempt_reads_by_how_it_went(self) -> None:
        for state, went in (
            ("succeeded", "delivered to"),
            ("failed", "tried"),
            ("errored", "tried"),
            ("pending", "sending to"),
        ):
            with self.subTest(state=state):
                self.assertIn(went, dict(_delivery_lines(self._view(state=state, sent=None))))

    def test_an_attempt_with_nothing_read_shows_only_where_it_went(self) -> None:
        # A kind with no reader, or an attempt with no key for the post: no "delivered:" lines.
        labels = [label for label, _ in _delivery_lines(self._view(state="succeeded", sent=None))]
        self.assertEqual(labels, ["delivered to", "result", "batch"])

    def test_a_run_from_a_server_without_deliveries_has_no_delivery_lines(self) -> None:
        # An older server sends neither `delivery` nor `sent`.
        view = WatchActionRunView.model_validate({"run": _run({"http_status": 200}, kind="webhook").model_dump()})
        self.assertEqual(_delivery_lines(view), [])


class ExtractModelLabelTests(unittest.TestCase):
    def test_the_engine_model_doesnt_read_as_a_field_named_model(self) -> None:
        run = _run({"extracted": {"model": "Corolla"}, "status": "complete", "model": "gpt-x"})
        fields = ExtractRunFormatter().detail_fields(run)
        self.assertIn(("model", "Corolla"), fields)  # the user's own field
        self.assertIn(("engine model", "gpt-x"), fields)
