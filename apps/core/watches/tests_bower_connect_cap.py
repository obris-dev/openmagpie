"""connect-bower and the step cap: a full chain is refused before OpenBower
is asked to create a signal, so a refusal never leaves an orphan signal.
Split from tests_bower_connect.py (the length cap)."""

from unittest import mock

from openmagpie_schema.watch import PATH_MAX_ACTIONS
from watches.models import Watch, WatchAction
from watches.tests_bower_connect import API_URL, KEY, _WatchWithSources


class BowerConnectCapTests(_WatchWithSources):
    def test_a_full_chain_is_refused_before_any_call(self) -> None:
        # A full chain refuses before OpenBower is asked to create a signal,
        # so the refusal never leaves an orphan signal behind; the preview too.
        watch = Watch.objects.get(id=self.watch_id)
        WatchAction.objects.bulk_create(
            WatchAction(account_id=self.account_id, path_id=watch.initial_path_id, kind="log", config={}, rank=rank)
            for rank in range(PATH_MAX_ACTIONS)
        )
        with (
            mock.patch("watches.services._bower_http.destination_block_reason", return_value=None),
            mock.patch("watches.services._bower_http.post") as post,
        ):
            for query in ("", "?dry_run=true"):
                with self.subTest(query=query):
                    resp = self.client.post(
                        f"/v1/watches/{self.watch_id}/connect-bower{query}",
                        {"api_url": API_URL, "api_key": KEY},
                        format="json",
                    )
                    self.assertEqual(resp.status_code, 400, resp.content)
                    self.assertIn(f"at most {PATH_MAX_ACTIONS} steps", resp.json()["detail"])
        post.assert_not_called()
        self.assertFalse(WatchAction.objects.filter(kind="bower").exists())
