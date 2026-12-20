"""Unit tests for `watch action fields`: a list view of the fields an action
can send, one row per field, as every list prints; by an action's id, or by
a watch and kind for one not added yet.

Stdlib unittest. Run with:
  uv run --package openmagpie python -m unittest discover -s apps/cli/tests
"""

from __future__ import annotations

import json
import unittest
from unittest import mock

import yaml
from typer.testing import CliRunner

from openmagpie.commands.watch._action_fields import _pasteable, field_rows, from_words
from openmagpie_schema.watch import FieldOption, ItemFieldOption, StepInputsResponse, StepOutputsOption
from openmagpie_schema.watch_enums import BowerColumnType

MODULE = "openmagpie.commands.watch._action_fields"

INPUTS = StepInputsResponse(
    item=[ItemFieldOption(field="title", label="Title")],
    steps=[StepOutputsOption(step="01EXT", rank=1, kind="extract", fields=["company", "true"])],
)


class FieldRowsTests(unittest.TestCase):
    def test_one_row_per_value_with_what_to_write_for_it(self) -> None:

        rows = field_rows(INPUTS)
        self.assertEqual([row.source for row in rows], ["post", "action", "action"])
        self.assertEqual([from_words(row) for row in rows], ["post", "rank 1 (extract)", "rank 1 (extract)"])
        self.assertEqual(rows[0].write_as, "title")
        self.assertEqual((rows[1].step, rows[1].rank, rows[1].field), ("01EXT", 1, "company"))
        self.assertEqual(rows[2].write_as, {"step": "01EXT", "field": "true"})

    def test_the_table_prints_an_output_as_json_to_paste(self) -> None:

        # Pasted into YAML as is, a field named `true` stays a string.
        self.assertEqual(
            yaml.safe_load(_pasteable({"step": "01EXT", "field": "true"})), {"step": "01EXT", "field": "true"}
        )
        self.assertEqual(_pasteable("title"), "title")


class FieldsCommandTests(unittest.TestCase):
    def _run(self, inputs: StepInputsResponse, *args: str, command: str = "fields") -> str:
        from openmagpie.commands.watch import watch_app

        with mock.patch(f"{MODULE}.app_ctx") as app_ctx:
            self.api = app_ctx.return_value.api.watch
            self.api.get_action_inputs.return_value = inputs
            self.api.get_watch_inputs.return_value = inputs
            result = CliRunner().invoke(watch_app, ["action", command, *args])
        self.result = result
        return result.output

    def test_jsonl_is_one_object_per_row(self) -> None:
        lines = [json.loads(line) for line in self._run(INPUTS, "01HOOK", "--jsonl").splitlines() if line]
        self.assertEqual([line["field"] for line in lines], ["title", "company", "true"])
        self.assertEqual(lines[1]["write_as"], {"step": "01EXT", "field": "company"})  # the object, not text

    def test_the_table_has_the_list_columns(self) -> None:
        out = self._run(INPUTS, "01HOOK")
        for header in ("FROM", "FIELD", "WRITE AS"):
            self.assertIn(header, out)
        self.assertIn('{"step": "01EXT", "field": "company"}', out)

    def test_says_so_when_there_is_nothing_to_send(self) -> None:
        self.assertIn("No fields yet", self._run(StepInputsResponse(), "01HOOK"))

    def test_an_action_not_added_yet_by_its_watch_and_kind(self) -> None:
        self._run(INPUTS, "--watch", "w1", "--kind", "bower")
        self.assertEqual(self.result.exit_code, 0, self.result.output)
        self.api.get_watch_inputs.assert_called_once_with("w1", "bower", rank=None)
        self._run(INPUTS, "--watch", "w1", "--kind", "bower", "--rank", "0")
        self.api.get_watch_inputs.assert_called_once_with("w1", "bower", rank=0)
        self.api.get_action_inputs.assert_not_called()

    def test_an_id_or_a_watch_and_kind_never_both_or_neither(self) -> None:
        for args in ((), ("01HOOK", "--watch", "w1", "--kind", "bower"), ("--watch", "w1")):
            with self.subTest(args=args):
                self._run(INPUTS, *args)
                # A usage error, as `feed source seek`'s.
                self.assertEqual(self.result.exit_code, 2, self.result.output)

    def test_an_action_that_runs_after_it_is_marked_as_the_server_says(self) -> None:
        after = StepInputsResponse(
            steps=[
                StepOutputsOption(
                    step="01EXT",
                    rank=1,
                    kind="extract",
                    fields=["company"],
                    outputs=[FieldOption(field="company", label="Company", column_type=BowerColumnType.TEXT)],
                    runs_after=True,
                )
            ]
        )
        (row,) = [json.loads(line) for line in self._run(after, "01HOOK", "--jsonl").splitlines() if line]
        # The label, type and order are the server's; the CLI works none of them out.
        # FAILS (table words in the data) if `source` carries the FROM column's text.
        self.assertEqual(
            (row["source"], row["rank"], row["label"], row["column_type"], row["runs_after"]),
            ("action", 1, "Company", "text", True),
        )
        self.assertNotIn("from", row)
        # An older server's answer, with no outputs: the field's name stands in.
        self.assertEqual(field_rows(INPUTS)[1].label, "company")

    def test_rank_is_only_for_an_action_not_added_yet(self) -> None:
        self._run(INPUTS, "01HOOK", "--rank", "0")
        self.assertEqual(self.result.exit_code, 2, self.result.output)
        self.assertIn("has its own place", self.result.output)

    def test_its_older_name_still_runs(self) -> None:
        self.assertIn("FIELD", self._run(INPUTS, "01HOOK", command="inputs"))


if __name__ == "__main__":
    unittest.main()
