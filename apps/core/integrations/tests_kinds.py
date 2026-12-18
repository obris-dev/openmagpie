"""Every connection kind names each of its settings in words a person reads
(`FIELD_WORDS`), so a refusal never shows a code name (`api_key`). Caught
here, as a kind is added, never at run time."""

from django.test import SimpleTestCase

from openmagpie_schema.connections import ConnectionKind, settings_class


class KindWordsTests(SimpleTestCase):
    def test_every_kind_has_words_for_every_setting(self) -> None:
        for kind in ConnectionKind:
            cls = settings_class(kind)
            with self.subTest(kind=kind.value):
                # FAILS (naming the kind and the settings) when a kind's words leave one out.
                self.assertEqual(sorted(set(cls.model_fields) - set(cls.FIELD_WORDS)), [])
