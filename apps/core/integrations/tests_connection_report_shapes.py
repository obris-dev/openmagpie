"""A connection's report as the schema builds and shows it: a check's answer
as a report (`of_check`), a run's mark over it (`marked`), and what a client
is shown of it (`ConnectionStatusResponse.of`). No database."""

from datetime import UTC, datetime

from django.test import SimpleTestCase

from openmagpie_schema.connection_checks import ConnectionCheckResponse, LLMCheckResponse, SlackCheckResponse
from openmagpie_schema.connection_reports import ConnectionReport, LLMReport, SlackReport
from openmagpie_schema.connection_status import ConnectionStatusResponse

NOW = datetime(2026, 1, 1, 12, tzinfo=UTC)


class OfCheckTests(SimpleTestCase):
    def test_an_ok_check_is_available_with_its_models(self) -> None:
        report = LLMReport.of_check(LLMCheckResponse(ok=True, models=["m1", "m2"]), at=NOW)
        self.assertEqual(
            (report.available, report.problem, report.unreachable_reason, report.models, report.reported_at),
            (True, None, None, ["m1", "m2"], NOW),
        )

    def test_a_refusal_from_a_service_that_answered_is_a_problem_not_a_reason(self) -> None:
        refused = ConnectionCheckResponse(ok=False, answered=True, error="bad key", field="api_key")
        report = ConnectionReport.of_check(refused, at=NOW)
        # FAILS (unreachable) if a service that answered reads as down.
        self.assertEqual(
            (report.available, report.problem, report.field, report.unreachable_reason, report.unreachable_field),
            (True, "bad key", "api_key", None, None),
        )

    def test_a_service_never_reached_is_unreachable_with_its_reason(self) -> None:
        down = ConnectionCheckResponse(ok=False, error="can't reach it", field="base_url")
        report = ConnectionReport.of_check(down, at=NOW)
        self.assertEqual(
            (report.available, report.unreachable_reason, report.unreachable_field, report.problem, report.field),
            (False, "can't reach it", "base_url", None, None),
        )


class MarkedTests(SimpleTestCase):
    def setUp(self) -> None:
        self.checked = LLMReport.of_check(LLMCheckResponse(ok=True, models=["m1"]), at=NOW)

    def test_a_mark_down_keeps_what_the_check_found(self) -> None:
        down = self.checked.marked(available=False, reason="timed out", field="base_url")
        # FAILS if one failed run empties the list or moves the check's time.
        self.assertEqual(
            (down.available, down.unreachable_reason, down.models, down.reported_at),
            (False, "timed out", ["m1"], NOW),
        )

    def test_a_mark_up_clears_the_reason(self) -> None:
        down = self.checked.marked(available=False, reason="timed out", field="base_url")
        back = down.marked(available=True, reason="ignored", field="ignored")
        self.assertEqual((back.available, back.unreachable_reason, back.unreachable_field), (True, None, None))

    def test_a_mark_leaves_the_report_it_was_made_from_as_it_was(self) -> None:
        self.checked.marked(available=False, reason="timed out", field="base_url")
        self.assertTrue(self.checked.available)


class ShownTests(SimpleTestCase):
    def test_not_checked_yet_is_unavailable_with_no_reason_or_time(self) -> None:
        shown = ConnectionStatusResponse.of(None, checking=True)
        self.assertEqual(
            (shown.available, shown.unreachable_reason, shown.checked_at, shown.checking), (False, None, None, True)
        )

    def test_one_that_cant_be_reached_shows_no_models_and_its_reasons_field(self) -> None:
        down = LLMReport.of_check(LLMCheckResponse(ok=True, models=["m1"]), at=NOW).marked(
            available=False, reason="timed out", field="base_url"
        )
        shown = ConnectionStatusResponse.of(down, checking=False)
        # FAILS if models of an LLM that can't be reached are offered.
        self.assertEqual(
            (shown.available, shown.available_models, shown.unreachable_reason, shown.field, shown.checked_at),
            (False, [], "timed out", "base_url", NOW),
        )

    def test_one_that_answers_with_a_problem_shows_it_under_its_setting(self) -> None:
        refused = LLMCheckResponse(ok=False, answered=True, error="no m1", field="default_model", models=["m2"])
        shown = ConnectionStatusResponse.of(LLMReport.of_check(refused, at=NOW), checking=False)
        self.assertEqual(
            (shown.available, shown.available_models, shown.problem, shown.field),
            (True, ["m2"], "no m1", "default_model"),
        )


class SlackReportTests(SimpleTestCase):
    reached = SlackReport.of_check(
        SlackCheckResponse(ok=True, answered=True, workspace="Acme", workspace_id="T1"), at=NOW
    )

    def test_a_check_that_didnt_reach_slack_keeps_the_workspace_last_reached(self) -> None:
        down = ConnectionCheckResponse(ok=False, answered=False, error="Slack didn't answer.")
        report = SlackReport.of_check(down, at=NOW, prior=self.reached)
        # FAILS (the Workspace column blanks, and an edit's workspace guard lapses) if a blip wipes it.
        self.assertEqual((report.available, report.workspace, report.service_id()), (False, "Acme", "T1"))

    def test_a_check_that_reached_another_workspace_replaces_it(self) -> None:
        other = SlackCheckResponse(ok=True, answered=True, workspace="Beta", workspace_id="T2")
        report = SlackReport.of_check(other, at=NOW, prior=self.reached)
        self.assertEqual((report.workspace, report.workspace_id), ("Beta", "T2"))

    def test_with_nothing_kept_there_is_no_workspace(self) -> None:
        down = ConnectionCheckResponse(ok=False, answered=False, error="Slack didn't answer.")
        self.assertEqual(SlackReport.of_check(down, at=NOW).workspace, None)
