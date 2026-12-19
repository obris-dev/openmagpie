"""`integrations.openbower.push_protocol`: the names a sent row is read back by are
the envelope's own."""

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
