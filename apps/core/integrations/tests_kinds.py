"""Every connection kind's entry holds together, caught here as a kind is
added, never at run time: each of its settings is named in words a person
reads (`FIELD_WORDS`, so a refusal never shows `api_key`), every settings
model has its check (`_CHECKS`) answering the class its entry names
(`check_result`), and every set of outbound rules an entry names has its
policy."""

from unittest import mock

from django.test import SimpleTestCase

from common.outbound_policy import LLM_POLICY, WEBHOOK_POLICY
from integrations.operations.check import _CHECKS, ConnectionCheckOperation
from integrations.outbound import OUTBOUND_POLICIES, policy_of
from openmagpie_schema.connection_checks import ConnectionCheckResponse, LLMCheckResponse, SlackCheckResponse
from openmagpie_schema.connection_kinds import CONNECTION_KINDS, ConnectionOutbound, UnknownApiError, settings_class
from openmagpie_schema.connection_reports import ConnectionReport
from openmagpie_schema.connections import ConnectionKind, OpenAICompatSettings


class KindWordsTests(SimpleTestCase):
    def test_every_kind_has_words_for_every_setting(self) -> None:
        for kind in ConnectionKind:
            for cls in CONNECTION_KINDS[kind].classes():
                with self.subTest(kind=kind.value, settings=cls.__name__):
                    # FAILS (naming the kind and the settings) when a kind's words leave one out.
                    self.assertEqual(sorted(set(cls.model_fields) - set(cls.FIELD_WORDS)), [])
                    self.assertEqual(cls.KIND, kind)


class KindFieldsTests(SimpleTestCase):
    def test_every_kinds_address_and_secrets_are_its_own_settings(self) -> None:
        for kind in ConnectionKind:
            for cls in CONNECTION_KINDS[kind].classes():
                with self.subTest(kind=kind.value, settings=cls.__name__):
                    # FAILS when a settings model leaves ADDRESS_FIELD unset or names a field it hasn't.
                    self.assertIn(getattr(cls, "ADDRESS_FIELD", None), cls.model_fields)
                    self.assertTrue(cls.SECRET_FIELDS)
                    self.assertEqual(sorted(set(cls.SECRET_FIELDS) - set(cls.model_fields)), [])


class KindSettingsTests(SimpleTestCase):
    def test_an_llm_connection_is_checked_as_the_api_it_names(self) -> None:
        cls = settings_class(ConnectionKind.LLM, {"api": "openai_compat"})
        self.assertEqual(cls.__name__, "OpenAICompatSettings")

    def test_an_llm_connection_naming_no_api_it_speaks_is_refused_under_api(self) -> None:
        for settings in ({}, {"api": "anthropic"}, {"api": 3}):
            with self.subTest(settings=settings), self.assertRaises(UnknownApiError) as caught:
                settings_class(ConnectionKind.LLM, settings)
            self.assertEqual(caught.exception.field, "api")


class KindChecksTests(SimpleTestCase):
    def test_a_kind_whose_report_names_an_account_answers_it_and_names_its_noun(self) -> None:
        # FAILS (an edit held to no account, or refused with "another None") if a kind's
        # report, check answer and words disagree on whether its service has several accounts.
        for kind, spec in CONNECTION_KINDS.items():
            names = spec.report is not None and spec.report.service_id is not ConnectionReport.service_id
            with self.subTest(kind=kind):
                self.assertEqual(spec.check_result.service_id is not ConnectionCheckResponse.service_id, names)
                self.assertEqual(spec.account_noun is not None, names)
        self.assertIs(CONNECTION_KINDS[ConnectionKind.SLACK].check_result, SlackCheckResponse)

    def test_every_settings_model_has_a_check(self) -> None:
        # FAILS (settings saved unchecked raise at their first check, or another API's
        # run through this one's) if a kind's model, or one of an LLM's APIs, has no check.
        models = {cls for spec in CONNECTION_KINDS.values() for cls in spec.classes()}
        self.assertEqual(set(_CHECKS), models)
        for model, check in _CHECKS.items():
            with self.subTest(settings=model.__name__):
                self.assertIs(check.SETTINGS, model)

    def test_a_check_answering_another_class_than_its_kinds_raises(self) -> None:
        llm = OpenAICompatSettings(base_url="http://ollama.test:11434/v1", api_key="", default_model="m1")
        check = mock.MagicMock(__name__="FakeCheck")
        check.return_value.run.return_value = ConnectionCheckResponse(ok=True)
        with mock.patch.dict(_CHECKS, {OpenAICompatSettings: check}), self.assertRaises(TypeError):
            # FAILS (an LLM's models dropped from every save and report) if a check's answer goes unchecked.
            ConnectionCheckOperation(llm).run()
        check.return_value.run.return_value = LLMCheckResponse(ok=True, models=["m1"])
        with mock.patch.dict(_CHECKS, {OpenAICompatSettings: check}):
            self.assertEqual(ConnectionCheckOperation(llm).run().listed(), ["m1"])
        # A check is built from its settings alone.
        self.assertEqual(check.call_args.args, (llm,))

    def test_settings_with_no_check_raise(self) -> None:
        llm = OpenAICompatSettings(base_url="http://ollama.test:11434/v1", api_key="", default_model="m1")
        with mock.patch.dict(_CHECKS, clear=True), self.assertRaises(ValueError):
            # FAILS (settings saved unchecked) if a model with no check passes quietly.
            ConnectionCheckOperation(llm)


class OutboundPolicyTableTests(SimpleTestCase):
    def test_every_set_of_rules_an_entry_names_has_its_policy(self) -> None:
        self.assertEqual(set(OUTBOUND_POLICIES), set(ConnectionOutbound))

    def test_an_llm_follows_the_llm_rules_and_the_rest_the_webhook_rules(self) -> None:
        # FAILS (a local LLM refused as a private address) if LLM's entry names the webhook rules.
        self.assertIs(policy_of(ConnectionKind.LLM), LLM_POLICY)
        for kind in set(ConnectionKind) - {ConnectionKind.LLM}:
            with self.subTest(kind=kind):
                self.assertIs(policy_of(kind), WEBHOOK_POLICY)
