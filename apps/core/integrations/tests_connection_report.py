"""Each connection's last status, kept on its row: a save keeps what its
check said and an edit to new settings replaces it, a status write never
makes an edit read as changed and a check never overwrites a newer edit; a
kind that keeps none is answered and not kept; Check now asks now (the coded
409 for one that can't be used), only for the account's own; a run's mark
keeps only what it learned, and only on the version it ran on. The
background pass is `tests_connection_check_due.py`'s; a run's engine is
`engine/tests_connection_engine.py`'s."""

from datetime import timedelta
from unittest import mock

from django.db import DatabaseError
from django.db.models import QuerySet
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from common.locks import connection_check_lock
from integrations.models import Connection
from integrations.services import ConnectionGone, ConnectionService
from integrations.services._connection._report import SaveCheck, report_fields, report_of
from integrations.testing import (
    CHECK_OK,
    LLM_CHECK_OK,
    llm_body,
    openbower_body,
    with_check,
    with_report_check,
)
from openmagpie_schema.connection_checks import ConnectionCheckResponse, LLMCheckResponse
from openmagpie_schema.connection_reports import ConnectionReport, LLMReport
from openmagpie_schema.connection_status import ConnectionStatusResponse
from openmagpie_schema.connections import (
    ConnectionInput,
    ConnectionKind,
    OpenAICompatSettings,
)

DOWN = ConnectionCheckResponse(ok=False, error="can't reach it", field="base_url")


class _Account:
    """An account with a signed-in client, and its connections' helpers."""

    def setUp(self) -> None:
        user = SignupOperation(email="status@example.com", password="Str0ng-Passw0rd!").run()
        account_id = AccountService.Global.primary_account_id_for(user_id=str(user.id))
        assert account_id is not None
        self.user_id, self.account_id = str(user.id), account_id
        self.svc = ConnectionService(account_id=account_id)
        self.client = APIClient()
        self.client.force_authenticate(user=user)

    def _seed(self, host: str = "home.test") -> Connection:
        llm = OpenAICompatSettings(base_url=f"http://{host}/v1", default_model="m1")
        return self.svc.seed(user_id=self.user_id, settings=llm)

    def _kept(self, connection: Connection) -> LLMReport | None:
        report = report_of(Connection.objects.get(id=connection.id))
        assert report is None or isinstance(report, LLMReport)
        return report

    def _age(self, connection: Connection, minutes: int) -> None:
        kept = self._kept(connection)
        assert kept is not None
        old = kept.model_copy(update={"reported_at": timezone.now() - timedelta(minutes=minutes)})
        Connection.objects.filter(id=connection.id).update(**report_fields(old))


class ConnectionStatusTests(_Account, TestCase):
    def test_a_report_write_doesnt_make_an_edit_read_as_changed_meanwhile(self) -> None:
        connection = self._seed()
        read = Connection.objects.get(id=connection.id)
        with with_report_check(LLM_CHECK_OK):
            self.svc.reports.check_now(connection)
        # FAILS (409) if a status write bumps updated_at under an edit that read the row before it.
        with with_check(LLM_CHECK_OK):
            self.svc.update(read, ConnectionInput.model_validate(llm_body(name="renamed")), dry_run=False)
        self.assertEqual(Connection.objects.get(id=connection.id).name, "renamed")

    def test_a_check_of_an_address_moved_meanwhile_isnt_kept(self) -> None:
        self._check_while_edited({"base_url": "http://moved.test/v1"})

    def test_a_check_of_a_key_replaced_meanwhile_isnt_kept(self) -> None:
        # A key-only edit keeps the settings and the secret's id (replaced in
        # place); only the edit's claim on the row moves its updated_at.
        self._check_while_edited({})

    def _check_while_edited(self, changed: dict[str, str]) -> None:
        connection = self._seed()
        edited = mock.Mock(run=mock.Mock(side_effect=lambda: self._edit(connection, changed)))
        with mock.patch("integrations.services._connection._report.ConnectionCheckOperation", return_value=edited):
            self.svc.reports.check_now(connection)
        # FAILS (the old answer kept) if a check overwrites a newer edit's row.
        self.assertIsNone(self._kept(connection))

    def _edit(self, connection: Connection, changed: dict[str, str]) -> ConnectionCheckResponse:
        settings = {**connection.settings, **changed}
        Connection.objects.filter(id=connection.id).update(settings=settings, updated_at=timezone.now())
        return LLM_CHECK_OK

    # ── saves ──────────────────────────────────────────────────────────

    def test_a_save_keeps_its_check_and_an_edit_to_new_settings_replaces_it(self) -> None:
        with with_check(LLM_CHECK_OK):
            created = self.client.post("/v1/connections", llm_body(), format="json").json()
        connection = Connection.objects.get(id=created["id"])
        kept = self._kept(connection)
        # FAILS if a save doesn't keep what its check said.
        assert kept is not None
        self.assertEqual((kept.available, kept.models), (True, ["m1", "m2"]))

        with with_check(LLMCheckResponse(ok=True, models=["m1", "m3"])):
            self.client.put(f"/v1/connections/{connection.id}", llm_body(name="renamed"), format="json")
        self.assertEqual(self._kept(connection), kept)  # a rename checks nothing, keeps what's kept
        with with_check(LLMCheckResponse(ok=True, models=["m1", "m3"])):
            body = llm_body(url="http://other.test:11434/v1", name="renamed")
            self.client.put(f"/v1/connections/{connection.id}", body, format="json")
        replaced = self._kept(connection)
        assert replaced is not None
        self.assertEqual(replaced.models, ["m1", "m3"])

    # ── Check now ──────────────────────────────────────────────────────

    def test_check_now_asks_and_keeps_what_it_says(self) -> None:
        connection = self._seed()
        with with_report_check(LLM_CHECK_OK):
            resp = self.client.post(f"/v1/connections/{connection.id}/check")
        self.assertEqual(resp.status_code, 200, resp.content)
        body = resp.json()
        self.assertEqual(
            (body["checking"], body["available"], body["available_models"]),
            (False, True, ["m1", "m2"]),
        )
        self.assertIsNotNone(self._kept(connection))

    def test_check_now_while_a_check_runs_says_checking_and_calls_nothing(self) -> None:
        connection = self._seed()
        with connection_check_lock(str(connection.id)), with_report_check(LLM_CHECK_OK) as check:
            body = self.client.post(f"/v1/connections/{connection.id}/check").json()
        check.assert_not_called()
        self.assertEqual((body["checking"], body["available"], body["checked_at"]), (True, False, None))

    def test_check_now_on_another_accounts_connection_is_a_404(self) -> None:
        other = SignupOperation(email="other-status@example.com", password="Str0ng-Passw0rd!").run()
        other_account = AccountService.Global.primary_account_id_for(user_id=str(other.id))
        assert other_account is not None
        theirs = ConnectionService(account_id=other_account).seed(
            user_id=str(other.id), settings=OpenAICompatSettings(base_url="http://theirs.test/v1", default_model="m1")
        )
        with with_report_check(LLM_CHECK_OK) as check:
            resp = self.client.post(f"/v1/connections/{theirs.id}/check")
        self.assertEqual(resp.status_code, 404)
        # FAILS if another account's connection reads differently from one that never existed.
        self.assertEqual(resp.json(), {"error": "not_found", "detail": f"no connection {theirs.id}"})
        check.assert_not_called()

    # ── kinds, scope, and the 409 ──────────────────────────────────────

    def test_a_kind_that_keeps_no_report_is_answered_and_not_kept(self) -> None:
        with with_check(CHECK_OK):
            created = self.client.post("/v1/connections", openbower_body(), format="json").json()
        openbower = Connection.objects.get(id=created["id"])
        # FAILS if an OpenBower save keeps a status nothing reads.
        self.assertIsNone(openbower.reported)
        with with_report_check(CHECK_OK):
            resp = self.client.post(f"/v1/connections/{openbower.id}/check")
        self.assertEqual((resp.status_code, resp.json()["available"]), (200, True))
        self.assertIsNone(Connection.objects.get(id=openbower.id).reported)
        with self.assertRaises(ValueError):
            self.svc.reports.of_kind(ConnectionKind.OPENBOWER)

    def test_check_now_on_one_that_cant_be_used_is_the_coded_409_and_kept_unreachable(self) -> None:
        connection = self._seed("192.168.1.5:11434")
        with override_settings(LLM_BLOCK_PRIVATE_IPS=True), with_report_check(LLM_CHECK_OK) as check:
            resp = self.client.post(f"/v1/connections/{connection.id}/check")
        check.assert_not_called()
        # FAILS (a 200 with only words) if Check now drops the code and the settings to fix.
        self.assertEqual(resp.status_code, 409, resp.content)
        self.assertEqual((resp.json()["kind"], resp.json()["connection_id"]), ("llm", str(connection.id)))
        kept = self._kept(connection)
        assert kept is not None
        self.assertEqual((kept.available, kept.unreachable_field), (False, "base_url"))

    def test_another_accounts_connection_is_never_checked_or_marked(self) -> None:
        other = SignupOperation(email="scope-status@example.com", password="Str0ng-Passw0rd!").run()
        other_account = AccountService.Global.primary_account_id_for(user_id=str(other.id))
        assert other_account is not None
        theirs_svc = ConnectionService(account_id=other_account)
        theirs = theirs_svc.seed(
            user_id=str(other.id), settings=OpenAICompatSettings(base_url="http://theirs.test/v1", default_model="m1")
        )
        with with_report_check(LLM_CHECK_OK):
            theirs_svc.reports.check_now(theirs)
        before = self._kept(theirs)
        with with_report_check(DOWN) as check, self.assertRaises(ConnectionGone):
            self.svc.reports.check_now(theirs)
        check.assert_not_called()
        self.svc.reports.mark(
            str(theirs.id), ConnectionKind.LLM, version=theirs.updated_at, available=False, reason="down"
        )
        # FAILS if this account's service checks or marks another's row.
        self.assertEqual(self._kept(theirs), before)

    def test_a_run_mark_never_overwrites_a_check_written_meanwhile(self) -> None:
        connection = self._seed()
        with with_report_check(LLM_CHECK_OK):
            self.svc.reports.check_now(connection)
        newer = LLMReport(available=True, models=["m9"], reported_at=timezone.now())
        real = report_of

        def read_then_a_check_writes(row: Connection) -> ConnectionReport | None:
            kept = real(row)
            Connection.objects.filter(id=connection.id).update(**report_fields(newer))
            return kept

        with mock.patch("integrations.services._connection._report.report_of", read_then_a_check_writes):
            self.svc.reports.mark(
                str(connection.id), ConnectionKind.LLM, version=connection.updated_at, available=False, reason="down"
            )
        # FAILS (the run's stale copy written over m9) if the mark isn't conditional on what it read.
        self.assertEqual(self._kept(connection), newer)

    def test_a_run_on_a_connection_edited_since_never_marks_it(self) -> None:
        connection = self._seed()
        with with_report_check(LLM_CHECK_OK):
            self.svc.reports.check_now(connection)
        built_from = connection.updated_at
        self._edit(connection, {"base_url": "http://moved.test/v1"})
        before = self._kept(connection)
        self.svc.reports.mark(str(connection.id), ConnectionKind.LLM, version=built_from, available=False, reason="x")
        # FAILS (the old address's failure marked on the edited connection) if a mark isn't fenced on its version.
        self.assertEqual(self._kept(connection), before)

    def test_a_run_answering_after_an_unreachable_check_makes_it_due(self) -> None:
        connection = self._seed()
        with with_report_check(DOWN):
            self.svc.reports.check_now(connection)
        self.svc.reports.mark(str(connection.id), ConnectionKind.LLM, version=connection.updated_at, available=True)
        row = Connection.objects.get(id=connection.id)
        kept = self._kept(connection)
        assert kept is not None
        # FAILS (due in 15 minutes, no models till then) if an answer after an unreachable one doesn't make it due.
        self.assertEqual((kept.available, kept.models), (True, []))
        self.assertLessEqual(row.report_due_at, timezone.now())
        due = ConnectionService.Global.due_for_check(ConnectionKind.LLM, limit=5)
        self.assertEqual([c.id for c in due], [connection.id])

    def test_an_edits_check_isnt_kept_over_a_later_edit(self) -> None:
        connection = self._seed()
        as_edited = Connection.objects.get(id=connection.id)
        self._edit(connection, {"base_url": "http://later.test/v1"})
        later = timezone.now() + timedelta(minutes=15)
        Connection.objects.filter(id=connection.id).update(report_due_at=later)  # its turn set ahead
        self.svc.reports.record_check(as_edited, SaveCheck(LLM_CHECK_OK, timezone.now()))
        # FAILS (the earlier edit's check written over the later one) if record_check isn't fenced.
        self.assertIsNone(self._kept(connection))
        # FAILS (the later edit's settings unchecked for 15 minutes) if a lost write doesn't make it due.
        self.assertLessEqual(Connection.objects.get(id=connection.id).report_due_at, timezone.now())

    def test_the_pass_leaves_a_connection_checked_since_it_was_picked(self) -> None:
        connection = self._seed()
        picked = Connection.objects.get(id=connection.id)  # due, as the pass read it
        with with_report_check(LLM_CHECK_OK):
            self.svc.reports.check_now(connection)  # Check now, meanwhile
        with with_report_check(DOWN) as check:
            read = self.svc.reports.check_now(picked, due_only=True)
        # FAILS (a second call, and Check now's answer replaced) if the pass re-checks it.
        check.assert_not_called()
        kept = self._kept(connection)
        assert kept is not None
        self.assertEqual((read.checking, kept.available), (False, True))

    def test_an_edits_check_not_kept_for_a_database_error_leaves_the_edit_and_makes_it_due(self) -> None:
        connection = self._seed()
        with mock.patch.object(QuerySet, "update", side_effect=[DatabaseError("down"), 1]) as update:
            # FAILS (the DatabaseError) if a saved edit answers 500 for want of its report.
            self.svc.reports.record_check(connection, SaveCheck(LLM_CHECK_OK, timezone.now()))
        self.assertIn("report_due_at", update.call_args.kwargs)

    def test_a_runs_marks_keep_the_problem_its_check_found_under_its_setting(self) -> None:
        refused = ConnectionCheckResponse(ok=False, answered=True, error="no m1", field="default_model")
        checked = LLMReport.of_check(refused, at=timezone.now())
        down = checked.marked(available=False, reason="can't reach it", field="base_url")
        back = down.marked(available=True, reason=None, field="base_url")
        shown = [ConnectionStatusResponse.of(r, checking=False) for r in (down, back)]
        # FAILS (no setting, or the address under the problem) if a mark loses the check's field.
        self.assertEqual([(s.problem, s.field) for s in shown], [(None, "base_url"), ("no m1", "default_model")])

    # ── what a check says ──────────────────────────────────────────────

    def test_a_server_that_answers_but_refuses_the_settings_is_reachable_with_a_problem(self) -> None:
        connection = self._seed()
        refused = LLMCheckResponse(
            ok=False, answered=True, error="it doesn't serve m1", field="default_model", models=["m2"]
        )
        with with_report_check(refused):
            self.svc.reports.check_now(connection)
        kept = self._kept(connection)
        assert kept is not None
        self.assertEqual(
            (kept.available, kept.unreachable_reason, kept.problem, kept.models),
            (True, None, "it doesn't serve m1", ["m2"]),
        )
        (item,) = self.client.get("/v1/engines").json()["items"]
        # FAILS (None) if /v1/engines drops a problem the server answered with.
        self.assertEqual(
            (item["available"], item["problem"], item["unreachable_reason"]), (True, "it doesn't serve m1", None)
        )

    def test_a_server_that_doesnt_answer_is_unreachable_with_a_reason_and_no_problem(self) -> None:
        connection = self._seed()
        with with_report_check(DOWN):
            self.svc.reports.check_now(connection)
        kept = self._kept(connection)
        assert kept is not None
        self.assertEqual((kept.available, kept.unreachable_reason, kept.problem), (False, "can't reach it", None))
