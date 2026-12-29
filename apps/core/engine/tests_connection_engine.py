"""`ConnectionEngine`: the engine a step runs on, bound to its LLM connection.
A call that couldn't reach the LLM keeps its connection unavailable saying
why, and still raises for the drain to retry; one that answered keeps it
available; one that failed any other way (a refused key, a timeout, a bug)
says nothing. With nothing kept it writes nothing, and a run never fails
for want of its report."""

from unittest import mock

import httpx
from django.db import DatabaseError
from django.test import TestCase
from openai import APIConnectionError, APITimeoutError

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from engine import registry
from engine.connection_engine import ConnectionEngine
from engine.engines import EngineRequestRejected, JudgmentResult
from integrations.models import Connection
from integrations.services import ConnectionService
from integrations.services._connection._report import report_of
from integrations.testing import LLM_CHECK_OK, with_report_check
from openmagpie_schema.connection_reports import LLMReport
from openmagpie_schema.connections import OpenAICompatSettings

REQUEST = httpx.Request("POST", "http://home.test/v1/chat/completions")
JUDGED = JudgmentResult(score=0.9, reason="on topic", model="m1", latency_ms=1, raw_response="{}")


class ConnectionEngineTests(TestCase):
    def setUp(self) -> None:
        user = SignupOperation(email="runs@example.com", password="Str0ng-Passw0rd!").run()
        account_id = AccountService.Global.primary_account_id_for(user_id=str(user.id))
        assert account_id is not None
        self.account_id = account_id
        self.svc = ConnectionService(account_id=account_id)
        llm = OpenAICompatSettings(base_url="http://home.test/v1", default_model="m1")
        self.connection = self.svc.seed(user_id=str(user.id), settings=llm)

    def _checked(self) -> LLMReport:
        with with_report_check(LLM_CHECK_OK):
            self.svc.reports.check_now(self.connection)
        kept = self._kept()
        assert kept is not None
        return kept

    def _kept(self) -> LLMReport | None:
        report = report_of(Connection.objects.get(id=self.connection.id))
        assert report is None or isinstance(report, LLMReport)
        return report

    def _judge(self, outcome: JudgmentResult | BaseException) -> None:
        engine = registry.engine_for(self.account_id, None)
        assert isinstance(engine, ConnectionEngine)
        judge = (
            mock.Mock(side_effect=outcome) if isinstance(outcome, BaseException) else mock.Mock(return_value=outcome)
        )
        with mock.patch.object(engine.engine, "judge", judge):
            engine.judge(mock.Mock(), instructions="anything")

    def test_the_registry_binds_the_engine_to_the_default_connection(self) -> None:
        engine = registry.engine_for(self.account_id, None)
        assert isinstance(engine, ConnectionEngine)
        self.assertEqual(engine.connection_id, str(self.connection.id))

    def test_one_that_cant_reach_its_llm_says_so_and_still_raises_then_one_that_answers_says_available(self) -> None:
        checked_at = self._checked().reported_at
        # FAILS if the engine swallows the error (the drain must still retry).
        with self.assertRaises(APIConnectionError):
            self._judge(APIConnectionError(request=REQUEST))
        kept = self._kept()
        assert kept is not None and kept.unreachable_reason is not None
        # FAILS ([]) if a blip empties the models the last check listed.
        self.assertEqual((kept.available, kept.models), (False, ["m1", "m2"]))
        # FAILS (a class name) if a run's words aren't the check's.
        self.assertIn("Can't reach an LLM at http://home.test/v1", kept.unreachable_reason)

        self._judge(JUDGED)
        back = self._kept()
        assert back is not None
        self.assertEqual((back.available, back.unreachable_reason, back.models), (True, None, ["m1", "m2"]))
        # FAILS if a run's write claims a fresh check, pushing the pass back.
        self.assertEqual(back.reported_at, checked_at)

    def test_a_call_that_failed_some_other_way_says_nothing(self) -> None:
        self._checked()
        Connection.objects.filter(id=self.connection.id).update(
            reported={**Connection.objects.get(id=self.connection.id).reported, "available": False}
        )
        before = self._kept()
        for failure in (EngineRequestRejected("bad key"), APITimeoutError(request=REQUEST)):
            with self.subTest(failure=type(failure).__name__), self.assertRaises(type(failure)):
                self._judge(failure)
        with self.assertRaises(ValueError):
            self._judge(ValueError("a bug before the call"))
        # FAILS (available) if a refused key, a slow model or a bug marks the LLM reachable.
        self.assertEqual(self._kept(), before)

    def test_one_with_nothing_kept_writes_nothing_so_it_still_reads_as_not_checked(self) -> None:
        self._judge(JUDGED)
        # FAILS if a run makes a report with no models (it would read as checked, listing none).
        self.assertIsNone(self._kept())

    def test_one_that_agrees_with_whats_kept_writes_nothing(self) -> None:
        self._checked()
        engine = registry.engine_for(self.account_id, None)
        assert isinstance(engine, ConnectionEngine)
        with mock.patch.object(engine.engine, "judge", return_value=JUDGED), self.assertNumQueries(1):
            engine.judge(mock.Mock(), instructions="anything")

    def test_one_doesnt_fail_for_want_of_its_report(self) -> None:
        self._checked()
        with mock.patch("integrations.services._connection._report.report_of", side_effect=DatabaseError):
            self._judge(JUDGED)
