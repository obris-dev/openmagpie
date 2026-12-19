"""`magpie openbower signal create`: a signal made in OpenBower from a YAML
config (a file, stdin, or the template in $EDITOR), the starter template
refused by what it says, previewed (only what will be made), confirmed,
then made; and the signal's detail view. Stdlib `unittest`."""

from __future__ import annotations

import json
import unittest
from unittest import mock

import typer
import yaml
from test_openbower_signal import SignalCommandCase, _mutation, _stdin, _wire

from openmagpie.commands.openbower import _render, _signal
from openmagpie.commands.openbower._apps import SIGNAL_TEMPLATE_YAML
from openmagpie_schema.openbower import OpenBowerSignalCreate, OpenBowerSignalMutationResponse

FILLED = """name: Hiring leads
columns:
  - label: Company
    type: text
  - label: Link
    type: url
"""


class SignalCreateTests(SignalCommandCase):
    def _create(self, text: str, *, file: str = "signal.yaml", yes: bool = True, tty: bool = True) -> None:
        with (
            mock.patch.object(_signal.sys, "stdin", _stdin(tty=tty)),
            mock.patch.object(_signal, "_read_file_or_abort", return_value=text),
        ):
            _signal.create.__wrapped__(file=file, dry_run=False, yes=yes)

    def test_a_create_sends_the_file_s_name_and_columns_previewed_then_made(self) -> None:
        self._create(FILLED)
        self.assertEqual([c.kwargs["dry_run"] for c in self.api.create.call_args_list], [True, False])
        self.assertEqual(
            self.api.create.call_args.args[0],
            {
                "name": "Hiring leads",
                "columns": [{"label": "Company", "type": "text"}, {"label": "Link", "type": "url"}],
            },
        )
        self.api.import_signal.assert_not_called()

    def test_a_name_taken_meanwhile_is_said_with_the_name_it_was_saved_as(self) -> None:
        self.api.create.side_effect = lambda body, dry_run=False: _mutation(
            {**body, "name": body["name"] if dry_run else "Hiring leads 2"}, dry_run, signal_id=None
        )
        self._create(FILLED)
        # FAILS (only "Created signal Hiring leads 2", no reason) without the note.
        self.console.warn.assert_called_with("Saved as Hiring leads 2: another signal took Hiring leads meanwhile.")

    def test_the_unmodified_template_is_refused_before_any_call(self) -> None:
        uncommented = "\n".join(line for line in SIGNAL_TEMPLATE_YAML.splitlines() if not line.lstrip().startswith("#"))
        as_json = json.dumps(yaml.safe_load(SIGNAL_TEMPLATE_YAML))
        # FAILS for the JSON and the uncommented copies (each would make "my-signal") if compared as text.
        for case, text in (("yaml", SIGNAL_TEMPLATE_YAML), ("json", as_json), ("uncommented", uncommented)):
            with self.subTest(case), self.assertRaises(typer.Exit):
                self._create(text)
        self.api.create.assert_not_called()

    def test_what_the_server_would_refuse_is_said_before_any_call(self) -> None:
        cases = {
            "an unknown type": "name: X\ncolumns:\n  - label: Score\n    type: rating\n",
            "no column": "name: X\ncolumns: []\n",
            "a blank name": "name: ' '\ncolumns:\n  - label: A\n    type: text\n",
        }
        for case, text in cases.items():
            with self.subTest(case), self.assertRaises(typer.Exit):
                self._create(text)
        self.api.create.assert_not_called()

    def test_piped_without_yes_is_refused_before_the_file_is_read(self) -> None:
        with (
            mock.patch.object(_signal.sys, "stdin", _stdin(tty=False)),
            mock.patch.object(_signal, "_read_file_or_abort") as read,
            self.assertRaises(typer.Exit),
        ):
            _signal.create.__wrapped__(file="signal.yaml", dry_run=False, yes=False)
        read.assert_not_called()
        self.api.create.assert_not_called()

    def test_the_template_is_a_valid_create_once_filled_in(self) -> None:
        # FAILS if the template drifts from what the server takes.
        body = OpenBowerSignalCreate.model_validate(yaml.safe_load(SIGNAL_TEMPLATE_YAML))
        self.assertTrue(body.columns)


class SignalRenderTests(unittest.TestCase):
    def test_a_create_preview_shows_only_what_it_would_make(self) -> None:
        preview = OpenBowerSignalMutationResponse.model_validate(
            {
                "id": None,
                "name": "Hiring leads",
                "external_id": None,
                "webhook_url": None,
                "columns": [{"key": "", "label": "Company", "type": "text"}],
                "user_id": "u1",
                "dry_run": True,
            }
        )
        with mock.patch.object(_render, "_print_detail") as detail:
            _render._print_signal(preview, "Would create this signal in OpenBower:")
        # FAILS (external_id and webhook_url shown as "-") if the rows that don't exist yet stay.
        self.assertEqual(detail.call_args.args[1], [("name", "Hiring leads"), ("columns", "Company (text)")])
        with mock.patch.object(_render, "_print_detail") as detail:
            _render._print_signal(_wire(), "Signal s1")
        self.assertEqual(
            [field for field, _ in detail.call_args.args[1]], ["name", "external_id", "webhook_url", "columns"]
        )
        # Each column's key, what a step's `columns` map names.
        self.assertEqual(detail.call_args.args[1][-1], ("columns", "Company [c_company] (text)"))

    def test_every_columns_key_shows_in_full(self) -> None:
        # A detail view's VALUE is uncapped: past 64 characters nothing is cut.
        columns = [{"key": f"c_column_{n}", "label": f"Column {n}", "type": "text"} for n in range(6)]
        with mock.patch.object(_render.console, "table") as table, mock.patch.object(_render.console, "header"):
            _render._print_signal(_wire(columns=columns), "Signal s1")
        rows, value_column = table.call_args.args[0], table.call_args.args[1][1]
        self.assertEqual(value_column.width, 0)
        self.assertIn("Column 5 [c_column_5] (text)", rows[-1][1])
