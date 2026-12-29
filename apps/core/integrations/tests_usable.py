"""`ConnectionService.usable(kind)`: the account's connection with its
secrets, or the coded refusal saying why not (none, a key this server can't
read, a row today's checks refuse, an address the policy now blocks, by its
scheme or IP literal only), and the one 409 every view answers it with."""

import json
from unittest import mock

from cryptography.fernet import Fernet
from django.test import TestCase

from integrations.api import connection_needed
from integrations.services import ConnectionNeeded, ConnectionService
from integrations.testing import stored_connection
from openmagpie_schema.connection_refusals import ConnectionProblem
from openmagpie_schema.connections import (
    ConnectionKind,
    OpenBowerSettings,
)
from vault.box import SecretBox
from vault.testing import reseal_as_is

ACCOUNT = "01USABLE00000000000000000A"
SERVER = "https://openbower.example.com"
OPENBOWER = ConnectionKind.OPENBOWER


class UsableTests(TestCase):
    def _service(self) -> ConnectionService:
        return ConnectionService(account_id=ACCOUNT)

    def _refusal(self) -> ConnectionNeeded:
        with self.assertRaises(ConnectionNeeded) as raised:
            self._service().usable(OPENBOWER)
        return raised.exception

    def _stored(self, server: str = SERVER) -> str:
        row = stored_connection(account_id=ACCOUNT, settings={"server_url": server}, secrets={"api_key": "obw_k"})
        return str(row.id)

    def test_a_usable_connection_comes_with_its_secrets(self) -> None:
        connection_id = self._stored()
        usable = self._service().usable(OPENBOWER)
        self.assertEqual(usable.connection_id, connection_id)
        self.assertEqual(usable.settings, OpenBowerSettings(server_url=SERVER, api_key="obw_k"))

    def test_none_is_missing_asking_for_every_setting(self) -> None:
        refusal = self._refusal()
        self.assertEqual((refusal.problem, refusal.connection_id), (ConnectionProblem.MISSING, None))
        self.assertEqual(refusal.fields, ("server_url", "api_key"))
        self.assertEqual(str(refusal), "OpenBower isn't connected to this account.")

    def test_a_key_this_server_cant_read_asks_for_the_key(self) -> None:
        connection_id = self._stored()
        row = ConnectionService(account_id=ACCOUNT).get(connection_id)
        reseal_as_is(row.secret_id, SecretBox(Fernet.generate_key().decode()).seal(json.dumps({"api_key": "x"})))
        refusal = self._refusal()
        self.assertEqual((refusal.problem, refusal.connection_id), (ConnectionProblem.RECONNECT, connection_id))
        self.assertEqual(refusal.fields, ("api_key",))
        self.assertEqual(str(refusal), "The saved OpenBower API key can't be used anymore.")

    def test_a_row_todays_checks_refuse_asks_for_everything(self) -> None:
        self._stored(server="https://user:pw@openbower.example.com")
        refusal = self._refusal()
        self.assertEqual((refusal.problem, refusal.fields), (ConnectionProblem.RECONNECT, ("server_url", "api_key")))
        self.assertEqual(str(refusal), "The saved OpenBower connection isn't valid anymore.")

    def test_an_address_the_policy_now_blocks_is_refused_without_a_dns_lookup(self) -> None:
        self._stored()
        with (
            mock.patch(
                "integrations.services._connection._reads.outbound_block_reason", return_value="a private address"
            ) as why,
        ):
            refusal = self._refusal()
        self.assertIn("a private address", str(refusal))
        # FAILS (a resolver's hiccup read as "reconnect") if the check resolves the host.
        self.assertIs(why.call_args.kwargs["resolve_dns"], False)

    def test_the_409_names_the_kind_the_connection_and_what_to_enter(self) -> None:
        connection_id = self._stored()
        resp = connection_needed(ConnectionNeeded.key_not_accepted(OPENBOWER, connection_id, doing="create signals"))
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(
            resp.data,
            {
                "error": "connection_reconnect",
                "kind": "openbower",
                "connection_id": connection_id,
                "fields": ["api_key"],
                "detail": "OpenBower didn't accept the saved API key: it may have been revoked, or not be allowed "
                "to create signals.",
            },
        )
