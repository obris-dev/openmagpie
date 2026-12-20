"""`magpie watch connect-bower --new`'s name and columns: given with `-f`,
or edited in $EDITOR on a terminal, seeded with the server's starting
columns (a dry run's); `--yes` takes those as they start. Stdlib
`unittest`; run with:
  uv run --package openmagpie python -m unittest discover -s apps/cli/tests
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

import typer
from test_watch_bower import _created

from openmagpie.commands.watch import _bower
from openmagpie.commands.watch._bower_columns import MORE_LISTED, columns_seed, parse_columns
from openmagpie_schema.watch import (
    BowerConnectColumn,
    BowerConnectNew,
    BowerConnectResponse,
    FieldOption,
    ItemFieldOption,
    StepInputsResponse,
    StepOutputsOption,
)
from openmagpie_schema.watch_actions import StepOutput
from openmagpie_schema.watch_enums import BowerColumnType

STARTING = BowerConnectResponse(
    dry_run=True,
    signal_name="Quickstart listener",
    columns=[
        BowerConnectColumn(
            label="Company", type="text", field="company", source=StepOutput(step="01EXT", field="company")
        ),
        BowerConnectColumn(label="Title", type="text", field="title", source="title"),
    ],
    left_out_fields=["author", "subreddit"],
)
# The Extract's outputs, each with its label and type as the server gives them.
OUTPUTS = [
    FieldOption(field="company", label="Company", column_type=BowerColumnType.TEXT),
    FieldOption(field="company_size", label="Company size", column_type=BowerColumnType.TEXT),
]
# What the action could send: the Extract's outputs and the post's fields.
FIELDS = StepInputsResponse(
    item=[
        ItemFieldOption(field="title", label="Title", column_type=BowerColumnType.TEXT),
        ItemFieldOption(field="author", label="Author", column_type=BowerColumnType.TEXT),
        ItemFieldOption(field="occurred_at", label="Occurred at", column_type=BowerColumnType.DATETIME),
    ],
    steps=[
        StepOutputsOption(step="01EXT", rank=1, kind="extract", fields=["company", "company_size"], outputs=OUTPUTS)
    ],
)
MORE = "magpie watch action fields --watch w1 --kind bower"
EDITED = """
name: Hiring leads
columns:
  - label: Company name
    source: {step: 01EXT, field: company}
  - label: Role
    source: title
"""


class ColumnsFileTests(unittest.TestCase):
    def test_the_seed_reads_back_as_the_columns_it_shows(self) -> None:
        seed = columns_seed(STARTING, FIELDS, more=MORE)
        # The other fields, each a line to uncomment: outputs first, then the post's, none twice.
        self.assertIn(
            "  # - {label: Company size, source: {step: 01EXT, field: company_size}}  # text, from rank 1 (extract)",
            seed,
        )
        self.assertIn("  # - {label: Occurred at, source: occurred_at}  # datetime", seed)
        self.assertNotIn("# - {label: Title", seed)
        edited = parse_columns(seed)
        self.assertEqual(edited.name, "Quickstart listener")
        # FAILS if a step's output is written as a field (its source lost).
        self.assertEqual(
            [(c.label, c.source) for c in edited.columns],
            [("Company", StepOutput(step="01EXT", field="company")), ("Title", "title")],
        )

    def test_an_uncommented_line_adds_its_column(self) -> None:
        seed = columns_seed(STARTING, FIELDS, more=MORE).replace("  # - {label: Author", "  - {label: Author")
        last = parse_columns(seed).columns[-1]
        self.assertEqual((last.label, last.source), ("Author", "author"))

    def test_it_lists_a_few_then_how_to_list_the_rest(self) -> None:
        many = StepInputsResponse(item=[ItemFieldOption(field=f"f{n}", label=f"F{n}") for n in range(25)])
        seed = columns_seed(STARTING, many, more=MORE)
        # FAILS (a file as long as the watch has fields) if the list isn't cut.
        self.assertEqual(seed.count("  # - {label:"), MORE_LISTED)
        self.assertIn(f"  # and {25 - MORE_LISTED} more: {MORE}", seed)

    def test_placed_before_an_action_its_outputs_are_marked_empty_and_listed_last(self) -> None:
        ahead = FIELDS.model_copy(update={"steps": [FIELDS.steps[0].model_copy(update={"runs_after": True})]})
        seed = columns_seed(STARTING, ahead, more=MORE)
        line = "  # - {label: Company size, source: {step: 01EXT, field: company_size}}  # text, from rank 1 (extract), runs after: empty when it sends"
        self.assertIn(line, seed)
        # After the post's fields: what it could actually send comes first.
        self.assertLess(seed.index("label: Author"), seed.index(line))

    def test_an_empty_name_keeps_the_default_and_an_unknown_key_is_refused(self) -> None:
        self.assertIsNone(parse_columns("name:\ncolumns:\n  - {label: Title, source: title}\n").name)
        # FAILS (the typo dropped, its column never made) if unknown keys are let through.
        for text in (
            "columns:\n  - {label: Title, source: title}\ncolums: []\n",
            # A column's type is the server's, from its source: one written in is refused, not dropped.
            "columns:\n  - {label: When, source: occurred_at, type: date}\n",
        ):
            with self.subTest(text=text):
                with mock.patch("openmagpie.commands._shared.authoring.console"), self.assertRaises(typer.Exit):
                    parse_columns(text)

    def test_a_name_with_accents_is_written_as_typed(self) -> None:
        seed = columns_seed(STARTING.model_copy(update={"signal_name": "Café leads"}), FIELDS, more=MORE)
        self.assertIn("name: Café leads", seed)

    def test_a_file_without_columns_is_refused(self) -> None:
        for text in ("name: x", "columns: []", "- a list"):
            with self.subTest(text=text), mock.patch("openmagpie.commands._shared.authoring.console"):
                with self.assertRaises(typer.Exit):
                    parse_columns(text)


class ConnectColumnsFlowTests(unittest.TestCase):
    def _run(
        self, *, tty: bool = False, preview: BowerConnectResponse = STARTING, piped: str = "", **options: Any
    ) -> tuple[mock.Mock, mock.Mock]:
        api = self.api = mock.Mock()
        api.connect_bower.side_effect = lambda w, body, dry_run=False: preview if dry_run else _created()
        api.get_watch_inputs.return_value = FIELDS
        api.get_action_inputs.return_value = FIELDS
        api.get.return_value.name = "Quickstart listener"  # the dry run's name: not numbered
        args: dict[str, Any] = {
            "webhook_url": False,
            "new": True,
            "api_url": "",
            "label": "",
            "fields": "",
            "digest": None,
            "rank": None,
            "file": None,
            "template": False,
            "output": None,
            "action": "",
            "name": "",
            "dry_run": False,
            "yes": False,
        }
        args.update(options)
        stdin = mock.Mock()
        stdin.isatty.return_value = tty
        stdin.read.return_value = piped
        with (
            mock.patch.object(_bower, "app_ctx") as ctx,
            mock.patch.object(_bower.sys, "stdin", stdin),
            mock.patch.object(_bower, "_open_editor_or_abort", return_value=EDITED) as editor,
            mock.patch.object(_bower, "console") as self.console,
            mock.patch.object(_bower, "_emit_doc") as self.emitted,
            mock.patch.object(_bower, "_print_action_detail"),
            mock.patch.object(_bower.typer, "confirm", return_value=True),
        ):
            ctx.return_value.api.watch = api
            _bower.connect_bower.__wrapped__("w1", **args)
        return api, editor

    def _sent(self, api: mock.Mock) -> BowerConnectNew:
        body = api.connect_bower.call_args.args[1]
        assert isinstance(body, BowerConnectNew)
        return body

    def test_on_a_terminal_the_starting_columns_open_in_the_editor_even_with_yes(self) -> None:
        # --yes only skips the confirm, as everywhere.
        api, editor = self._run(tty=True, yes=True)
        # The seed is the server's starting columns, from a dry run before anything is made.
        seed = editor.call_args.args[0]
        self.assertIn("  - {label: Company, source: {step: 01EXT, field: company}}", seed)
        self.assertNotIn("more:", seed)
        api.get_watch_inputs.assert_called_once_with("w1", "bower", rank=None)
        body = self._sent(api)
        self.assertEqual(body.name, "Hiring leads")
        self.assertEqual(
            [(c.label, c.source) for c in body.columns],
            [("Company name", StepOutput(step="01EXT", field="company")), ("Role", "title")],
        )

    def test_a_file_gives_them_and_no_editor_opens(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "signal.yaml")
            path.write_text(EDITED)
            api, editor = self._run(tty=True, file=str(path))
        editor.assert_not_called()
        self.assertEqual([c.label for c in self._sent(api).columns], ["Company name", "Role"])

    def test_with_no_terminal_it_takes_the_starting_columns_as_they_are(self) -> None:
        api, editor = self._run(tty=False, yes=True)
        editor.assert_not_called()
        # No columns named: the server starts it.
        self.assertEqual(self._sent(api).columns, [])

    def test_a_file_with_fields_or_an_existing_signal_is_refused(self) -> None:
        cases: list[dict[str, Any]] = [{"fields": "title"}, {"webhook_url": True, "new": False}]
        for options in cases:
            with self.subTest(options=options), self.assertRaises(typer.BadParameter):
                self._run(file="signal.yaml", yes=True, **options)

    def test_with_action_the_editor_lists_that_actions_own_fields(self) -> None:
        _api, editor = self._run(tty=True, action="act9")
        api = self.api
        # The action's own fields (its place known to the server), never a new action's.
        api.get_action_inputs.assert_called_once_with("act9")
        api.get_watch_inputs.assert_not_called()
        self.assertNotIn("more:", editor.call_args.args[0])
        body = api.connect_bower.call_args.args[1]
        self.assertEqual(body.step_id, "act9")

    def test_an_older_server_is_told_to_upgrade_before_anything_is_made(self) -> None:
        # An older server doesn't know `source`: its dry run answers columns without one.
        older = STARTING.model_copy(
            update={"columns": [column.model_copy(update={"source": None}) for column in STARTING.columns]}
        )
        # Every route: named columns, --action, and the plain ones (--fields, no terminal),
        # which an older server would carry out, then answer in a shape this CLI can't read.
        cases: list[dict[str, Any]] = [
            {"tty": True},
            {"action": "act9", "yes": True},
            {"fields": "title", "yes": True},
            {"yes": True},
        ]
        for options in cases:
            with self.subTest(options=options):
                with self.assertRaises(typer.Exit):
                    self._run(preview=older, **options)
                # FAILS (the signal made and an action added, then "unexpected") if it goes on.
                self.assertTrue(all(call.kwargs.get("dry_run") for call in self.api.connect_bower.call_args_list))
        # This server's dry run says what fills each column: it goes on.
        api, _editor = self._run(yes=True)
        self.assertEqual(
            [call.kwargs.get("dry_run", False) for call in api.connect_bower.call_args_list], [True, False]
        )

    def test_template_prints_the_starting_file_and_makes_nothing(self) -> None:
        api, editor = self._run(template=True)
        printed = self.emitted.call_args.args[0]
        # The file the editor would open, ready for -f.
        self.assertEqual(parse_columns(printed).name, "Quickstart listener")
        editor.assert_not_called()
        self.assertTrue(all(call.kwargs.get("dry_run") for call in api.connect_bower.call_args_list))
        cases: list[dict[str, Any]] = [{"file": "signal.yaml"}, {"fields": "title"}]
        for options in cases:
            with self.subTest(options=options), self.assertRaises(typer.BadParameter):
                self._run(template=True, **options)

    def test_piped_columns_without_f_dash_are_refused_not_ignored(self) -> None:
        with mock.patch.object(_bower, "_stdin_is_piped", return_value=True), self.assertRaises(typer.BadParameter):
            self._run(yes=True)
        # FAILS (a signal made from the server's columns, the pipe dropped) if it goes on.
        self.api.connect_bower.assert_not_called()

    def test_a_name_in_the_file_and_another_with_name_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "signal.yaml"
            path.write_text(EDITED)
            with self.assertRaises(typer.BadParameter):
                self._run(file=str(path), name="Other", yes=True)
            # The same name both ways, or only one of them, goes on.
            self._run(file=str(path), name="Hiring leads", yes=True)
            self.assertEqual(self._sent(self.api).name, "Hiring leads")

    def test_a_default_name_another_signal_has_is_said_numbered(self) -> None:
        numbered = STARTING.model_copy(update={"signal_name": "Quickstart listener 2"})
        self._run(preview=numbered, yes=True)
        self.assertIn("so this one is Quickstart listener 2", self.console.warn.call_args.args[0])
        # Named with --name, nothing to say.
        self._run(preview=numbered, yes=True, name="Quickstart listener 2")
        self.console.warn.assert_not_called()

    def test_f_dash_reads_the_file_from_stdin(self) -> None:
        self._run(file="-", yes=True, piped=EDITED)
        body = self._sent(self.api)
        self.assertEqual((body.name, [c.label for c in body.columns]), ("Hiring leads", ["Company name", "Role"]))

    def test_template_writes_its_file_with_o_and_o_needs_template(self) -> None:
        self._run(template=True, output="signal.yaml")
        self.assertEqual(self.emitted.call_args.kwargs["output"], "signal.yaml")
        with self.assertRaises(typer.BadParameter):
            self._run(output="signal.yaml", yes=True)

    def test_a_name_with_a_trailing_space_is_the_same_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "signal.yaml"
            path.write_text(EDITED)
            # FAILS (refused as two names) if the names are compared untrimmed.
            self._run(file=str(path), name="Hiring leads ", yes=True)
        self.assertEqual(self._sent(self.api).name, "Hiring leads")


if __name__ == "__main__":
    unittest.main()
