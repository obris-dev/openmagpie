"""The background pass (`check_due_connections`): which connections it
checks, how many, and how one that fails or is gone is counted."""

from __future__ import annotations

import time
from unittest import mock

from django.core.management import call_command
from django.test import TransactionTestCase, override_settings

from common.locks import connection_check_lock
from integrations.models import Connection
from integrations.operations import check_due
from integrations.services import ConnectionService
from integrations.testing import LLM_CHECK_OK, with_report_check
from openmagpie_schema.connection_checks import ConnectionCheckResponse
from openmagpie_schema.connections import ConnectionKind

from .tests_connection_report import DOWN, _Account


class DuePassTests(_Account, TransactionTestCase):
    """The background pass checks in worker threads, each on its own
    database connection, so these rows are committed as a real pass sees them."""

    def test_the_pass_checks_only_whats_due(self) -> None:
        fresh, stale, never = self._seed("fresh.test"), self._seed("stale.test"), self._seed("never.test")
        with with_report_check(LLM_CHECK_OK):
            self.svc.reports.check_now(fresh)
            self.svc.reports.check_now(stale)
        self._age(stale, 16)
        with with_report_check(DOWN) as check:
            call_command("check_due_connections")
        # FAILS (3 calls) if a fresh status is checked again.
        self.assertEqual(check.call_count, 2)
        for connection in (stale, never):
            kept = self._kept(connection)
            assert kept is not None
            self.assertEqual((kept.available, kept.unreachable_reason), (False, "can't reach it"))
        fresh_kept = self._kept(fresh)
        assert fresh_kept is not None
        self.assertTrue(fresh_kept.available)

    def test_the_pass_checks_at_most_a_batch(self) -> None:
        for n in range(3):
            self._seed(f"llm{n}.test")
        with with_report_check(LLM_CHECK_OK) as check, override_settings(CONNECTION_REPORT_BATCH_CONNECTIONS=2):
            call_command("check_due_connections")
        self.assertEqual(check.call_count, 2)

    def test_the_pass_checks_the_soonest_due_first_whatever_their_ids(self) -> None:
        later, sooner = self._seed("later.test"), self._seed("sooner.test")
        with with_report_check(LLM_CHECK_OK):
            self.svc.reports.check_now(later)
            self.svc.reports.check_now(sooner)
        self._age(later, 30)
        self._age(sooner, 60)
        never = self._seed("never.test")  # due as it's made
        due = ConnectionService.Global.due_for_check(ConnectionKind.LLM, limit=3)
        # FAILS (id order) if the pass doesn't take the soonest due first: high ids would starve.
        self.assertEqual([str(c.id) for c in due], [str(sooner.id), str(later.id), str(never.id)])

    def test_the_pass_leaves_one_being_checked_to_that_check(self) -> None:
        connection = self._seed()
        with connection_check_lock(str(connection.id)), with_report_check(LLM_CHECK_OK) as check:
            done = check_due.CheckDueConnectionsOperation(ConnectionKind.LLM).run()
        # FAILS if a held lock doesn't keep a second check off the server.
        check.assert_not_called()
        self.assertEqual((done.available, done.already_checking), (0, 1))

    def test_one_check_that_fails_is_counted_and_the_pass_goes_on(self) -> None:
        broken, fine = self._seed("broken.test"), self._seed("fine.test")
        real = ConnectionService.usable_of

        def usable_of(svc, connection):
            if connection.id == broken.id:
                raise RuntimeError("a bug in one connection's check")
            return real(svc, connection)

        with mock.patch.object(ConnectionService, "usable_of", usable_of), with_report_check(LLM_CHECK_OK):
            done = check_due.CheckDueConnectionsOperation(ConnectionKind.LLM).run()
        # FAILS (the pass raises, fine.test unchecked) if one connection's failure ends the pass.
        self.assertEqual((done.failed, done.available), (1, 1))
        self.assertIsNotNone(self._kept(fine))
        due = ConnectionService.Global.due_for_check(ConnectionKind.LLM, limit=5)
        # FAILS (broken.test heads the next pass) if a failed check isn't put back in line.
        self.assertEqual(due, [])

    def test_a_connection_deleted_since_the_pass_read_it_is_counted_gone(self) -> None:
        connection = self._seed()
        Connection.objects.filter(id=connection.id).delete()
        read_before = mock.patch.object(ConnectionService.Global, "due_for_check", return_value=[connection])
        with read_before, with_report_check(LLM_CHECK_OK):
            done = check_due.CheckDueConnectionsOperation(ConnectionKind.LLM).run()
        # FAILS (counted failed, or the pass raises) if a row deleted mid-pass isn't told apart.
        self.assertEqual((done.gone, done.failed), (1, 0))

    def test_a_stopped_pass_drops_the_checks_not_yet_started(self) -> None:
        for n in range(3):
            self._seed(f"llm{n}.test")
        ran: list[str] = []

        def check(connection: Connection) -> check_due.Checked:
            if not ran:
                ran.append(str(connection.id))
                # A stop mid-pass. SIGTERM's handler raises it in the main thread,
                # while reading the results; raised here, in a worker, it reaches
                # that same read, so `map` cancels the checks not yet started either way.
                raise SystemExit(143)
            time.sleep(0.2)
            ran.append(str(connection.id))
            return check_due.Checked.AVAILABLE

        with override_settings(CONNECTION_REPORT_CONCURRENCY=1), mock.patch.object(check_due, "_check", check):
            with self.assertRaises(SystemExit):
                check_due.CheckDueConnectionsOperation(ConnectionKind.LLM).run()
        # FAILS (3) if the queued checks still run after the stop.
        self.assertLess(len(ran), 3)

    def test_one_that_cant_be_used_is_kept_unreachable_saying_why_with_no_call(self) -> None:
        connection = self._seed("192.168.1.5:11434")
        with override_settings(LLM_BLOCK_PRIVATE_IPS=True), with_report_check(LLM_CHECK_OK) as check:
            call_command("check_due_connections")
        check.assert_not_called()
        kept = self._kept(connection)
        assert kept is not None and kept.unreachable_reason is not None
        self.assertFalse(kept.available)
        self.assertIn("blocked address", kept.unreachable_reason)

    def test_a_failed_pass_check_never_drops_a_check_now_running_meanwhile(self) -> None:
        connection = self._seed()

        def the_pass_postpones_meanwhile() -> ConnectionCheckResponse:
            self.svc.reports.postpone(Connection.objects.get(id=connection.id))
            return LLM_CHECK_OK

        overlapped = mock.Mock(run=mock.Mock(side_effect=the_pass_postpones_meanwhile))
        with mock.patch("integrations.services._connection._report.ConnectionCheckOperation", return_value=overlapped):
            self.svc.reports.check_now(connection)
        # FAILS (nothing kept) if postponing moves anything Check now's write is fenced on.
        self.assertIsNotNone(self._kept(connection))

    def test_a_server_that_refuses_its_model_list_but_runs_is_checked_on_time_not_every_minute(self) -> None:
        connection = self._seed()
        key_refused = ConnectionCheckResponse(ok=False, answered=True, error="key refused", field="api_key")
        with with_report_check(key_refused):
            self.svc.reports.check_now(connection)
        kept = self._kept(connection)
        assert kept is not None
        self.assertEqual((kept.available, kept.problem, kept.unreachable_reason), (True, "key refused", None))
        self.svc.reports.mark(str(connection.id), ConnectionKind.LLM, version=connection.updated_at, available=True)
        # FAILS (due now, checked again each pass) if an answer that refuses is kept as can't be reached.
        self.assertEqual(ConnectionService.Global.due_for_check(ConnectionKind.LLM, limit=5), [])
