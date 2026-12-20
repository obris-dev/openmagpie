"""`integrations.openbower.push_protocol`: the names a sent row is read back by are
the envelope's own, and what a run keeps of a refusal."""

import httpx
from django.test import SimpleTestCase

from integrations.openbower import push_protocol
from openmagpie_schema.watch_actions import BowerPush, BowerRow


class PushShapeTests(SimpleTestCase):
    def test_a_sent_row_is_found_by_the_envelope_s_own_field_names(self) -> None:
        # FAILS (every run's drawer reading nothing back) if the envelope renames either.
        self.assertIn(push_protocol.ROWS, BowerPush.model_fields)
        self.assertIn(push_protocol.ROW_KEY, BowerRow.model_fields)

    def test_a_row_read_back_is_its_cells(self) -> None:
        row = {"external_id": "hn:1", "cells": {"f_title": "Hello"}}
        self.assertEqual(push_protocol.sent_cells(row), {"f_title": "Hello"})


class RefusalTests(SimpleTestCase):
    def test_rows_that_dont_fit_keep_the_code_and_not_openbowers_words(self) -> None:
        # Its words echo a whole cell value under a row index: the run keeps only the code.
        detail = 'row 0: c_salary: "Show HN: A test from OpenMagpie" is not a number'
        refused = httpx.Response(400, json={"error": push_protocol.ROWS_INVALID, "detail": detail})
        result = push_protocol.run_result(400, refused)
        self.assertEqual((result["error"], result["detail"]), (push_protocol.ROWS_INVALID, ""))

    def test_another_refusal_keeps_openbowers_words(self) -> None:
        refused = httpx.Response(413, json={"error": "ingest_too_large", "detail": "The push is over 4 MiB."})
        result = push_protocol.run_result(413, refused)
        self.assertEqual((result["error"], result["detail"]), ("ingest_too_large", "The push is over 4 MiB."))
