"""The model a judge / extract call records is the one that ANSWERED (the
response's own `model`, e.g. an alias's dated snapshot), falling back to the
one asked for when a backend leaves it out. Split from `tests.py` (length cap);
reuses its client mocks."""

from __future__ import annotations

from unittest import mock

from django.test import SimpleTestCase

from engine.tests import PAYLOAD, _client, _engine, _patch_client
from openmagpie_schema.watch_actions import ExtractField

JUDGED = '{"score": 0.9, "reason": "on topic"}'


def _answered_by(model: object, *, content: str = JUDGED) -> mock.MagicMock:
    """A client whose completion names `model` as the one that answered."""
    client = _client(content=content)
    client.chat.completions.create.return_value.model = model
    return client


class AnsweredModelTests(SimpleTestCase):
    def test_judge_records_the_model_that_answered(self) -> None:
        with _patch_client(_answered_by("gpt-4o-mini-2024-07-18")):
            out = _engine().judge(PAYLOAD, instructions="x", model="gpt-4o-mini")
        self.assertEqual(out.model, "gpt-4o-mini-2024-07-18")  # the snapshot, not the alias asked for

    def test_extract_records_the_model_that_answered(self) -> None:
        fields = [ExtractField(name="company", description="who")]
        with _patch_client(_answered_by("gpt-4o-mini-2024-07-18", content='{"company": "Acme"}')):
            out = _engine().extract(PAYLOAD, fields=fields, model="gpt-4o-mini")
        self.assertEqual(out.model, "gpt-4o-mini-2024-07-18")

    def test_a_backend_that_names_no_model_reports_the_one_asked_for(self) -> None:
        for answered in (None, ""):
            with self.subTest(answered=answered), _patch_client(_answered_by(answered)):
                out = _engine().judge(PAYLOAD, instructions="x", model="llama3.1:70b")
            self.assertEqual(out.model, "llama3.1:70b")
