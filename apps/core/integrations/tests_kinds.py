"""Every connection kind names each of its settings in words a person reads
(`FIELD_WORDS`), so a refusal never shows a code name (`api_key`). Caught
here, as a kind is added, never at run time."""

from django.test import SimpleTestCase

from openmagpie_schema.connection_kinds import CONNECTION_KINDS, UnknownApiError, settings_class
from openmagpie_schema.connections import ConnectionKind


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
