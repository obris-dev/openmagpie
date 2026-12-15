"""Unit tests for `watch action inputs`: a list view of what a step's input
map can take, one row per value, as every list prints.

Stdlib unittest. Run with:
  uv run --package openmagpie python -m unittest discover -s apps/cli/tests
"""

from __future__ import annotations

import json
import unittest
from unittest import mock

import yaml
from typer.testing import CliRunner

from openmagpie_schema.watch import ItemFieldOption, StepInputsResponse, StepOutputsOption

MODULE = "openmagpie.commands.watch._action_inputs"

INPUTS = StepInputsResponse(
    item=[ItemFieldOption(field="title", label="Title")],
    steps=[StepOutputsOption(step="01EXT", rank=1, kind="extract", fields=["company", "true"])],
)


class InputRecordsTests(unittest.TestCase):
    def test_one_row_per_value_with_what_to_write_for_it(self) -> None:
        from openmagpie.commands.watch._action_inputs import input_records

        rows = input_records(INPUTS)
        self.assertEqual([row.source for row in rows], ["item", "rank 1 (extract)", "rank 1 (extract)"])
        self.assertEqual(rows[0].write_as, "title")
        self.assertEqual((rows[1].step, rows[1].rank, rows[1].field), ("01EXT", 1, "company"))
        self.assertEqual(rows[2].write_as, {"step": "01EXT", "field": "true"})

    def test_the_table_prints_an_output_as_json_to_paste(self) -> None:
        from openmagpie.commands.watch._action_inputs import _pasteable

        # Pasted into YAML as is, a field named `true` stays a string.
        self.assertEqual(
            yaml.safe_load(_pasteable({"step": "01EXT", "field": "true"})), {"step": "01EXT", "field": "true"}
        )
        self.assertEqual(_pasteable("title"), "title")


class InputsCommandTests(unittest.TestCase):
    def _run(self, inputs: StepInputsResponse, *args: str) -> str:
        from openmagpie.commands.watch import watch_app

        with mock.patch(f"{MODULE}.app_ctx") as app_ctx:
            app_ctx.return_value.api.watch.get_action_inputs.return_value = inputs
            result = CliRunner().invoke(watch_app, ["action", "inputs", "01HOOK", *args])
        self.assertEqual(result.exit_code, 0, result.output)
        return result.output

    def test_jsonl_is_one_object_per_row(self) -> None:
        lines = [json.loads(line) for line in self._run(INPUTS, "--jsonl").splitlines() if line]
        self.assertEqual([line["field"] for line in lines], ["title", "company", "true"])
        self.assertEqual(lines[1]["write_as"], {"step": "01EXT", "field": "company"})  # the object, not text

    def test_the_table_has_the_list_columns(self) -> None:
        out = self._run(INPUTS)
        for header in ("FROM", "FIELD", "WRITE AS"):
            self.assertIn(header, out)
        self.assertIn('{"step": "01EXT", "field": "company"}', out)

    def test_says_so_when_there_is_nothing_to_take(self) -> None:
        self.assertIn("Nothing to take yet", self._run(StepInputsResponse()))


if __name__ == "__main__":
    unittest.main()
