"""`POST /v1/watches/<id>/connect-bower` from a step's own columns: a new
signal named column by column, each filled by a post field or another
step's output, saved, and the step (new, or one of the watch's own by
`step_id`) pointed at it. Every check of ours comes before OpenBower is
called."""

from typing import Any
from unittest import mock

from integrations.models import OpenBowerSignal
from openmagpie_schema.watch_actions import INPUT_MAP_MAX_ENTRIES
from watches.models import WatchAction
from watches.policy import PolicyError
from watches.services.bower_connect import BowerConnectService
from watches.tests_bower_connect import NEW, WEBHOOK_URL, _answer, _created, _made, _WatchWithSources


class BowerConnectColumnsTests(_WatchWithSources):
    def setUp(self) -> None:
        super().setUp()
        fields = [{"name": "company", "description": "the company"}]
        added = self.client.post(
            f"/v1/watches/{self.watch_id}/actions", {"kind": "extract", "config": {"fields": fields}}, format="json"
        )
        self.assertEqual(added.status_code, 201, added.content)
        self.extract_id = added.json()["action"]["id"]
        self.company = {"step": self.extract_id, "field": "company"}

    def _connect(self, body: dict[str, Any]) -> tuple[Any, Any]:
        with mock.patch(
            "integrations.openbower.services.client._post", side_effect=lambda url, **kw: _made(kw)
        ) as post:
            resp = self.client.post(f"/v1/watches/{self.watch_id}/connect-bower", {**NEW, **body}, format="json")
        return resp, post

    def test_named_columns_make_the_signal_and_the_step_takes_each_from_its_source(self) -> None:
        columns = [
            {"label": "Company", "source": self.company},
            {"label": "Role", "source": "title"},
            {"label": "Link", "source": "url"},
        ]
        resp, post = self._connect({"name": "Hiring leads", "columns": columns})
        self.assertEqual(resp.status_code, 201, resp.content)
        # Named as typed; a step's output is text, a post field its own type.
        sent = post.call_args.kwargs["json"]
        self.assertEqual(
            [(c["label"], c["type"]) for c in sent["columns"]], [("Company", "text"), ("Role", "text"), ("Link", "url")]
        )
        saved = OpenBowerSignal.objects.get(account_id=self.account_id, name="Hiring leads")
        step = WatchAction.objects.get(id=resp.json()["action"]["id"])
        self.assertEqual(step.config["signal_id"], str(saved.id))
        self.assertEqual(step.config["columns"], {"f_company": self.company, "f_role": "title", "f_link": "url"})
        company = next(c for c in resp.json()["columns"] if c["label"] == "Company")
        self.assertEqual((company["field"], company["source"]), ("company", self.company))

    def test_step_id_points_the_watchs_own_step_at_the_new_signal(self) -> None:
        own = {"url": "https://bower.example.com/v1/signals/01A/ingest/tok", "columns": {"c_title": "title"}}
        added = self.client.post(
            f"/v1/watches/{self.watch_id}/actions", {"kind": "bower", "config": own}, format="json"
        )
        step_id = added.json()["action"]["id"]
        resp, _post = self._connect({"step_id": step_id, "columns": [{"label": "Role", "source": "title"}]})
        self.assertEqual(resp.status_code, 201, resp.content)
        step = WatchAction.objects.get(id=step_id)
        # The same step (no second one), now sending to the saved signal.
        self.assertEqual(WatchAction.objects.filter(kind="bower").count(), 1)
        self.assertEqual((step.config["url"], step.config["columns"]), (None, {"f_role": "title"}))
        self.assertEqual(step.config["signal_id"], resp.json()["signal_id"])

    def _digest_step(self) -> str:
        """One of the watch's OpenBower steps, sending in batches every hour."""
        own = {
            "url": "https://bower.example.com/v1/signals/01A/ingest/tok",
            "columns": {"c_title": "title"},
            "delivery": "digest",
            "digest_interval_seconds": 3600,
        }
        added = self.client.post(
            f"/v1/watches/{self.watch_id}/actions", {"kind": "bower", "config": own}, format="json"
        )
        self.assertEqual(added.status_code, 201, added.content)
        return added.json()["action"]["id"]

    def test_pointing_a_step_at_the_signal_keeps_when_it_sends(self) -> None:
        step_id = self._digest_step()
        resp, _post = self._connect({"step_id": step_id, "columns": [{"label": "Role", "source": "title"}]})
        self.assertEqual(resp.status_code, 201, resp.content)
        config = WatchAction.objects.get(id=step_id).config
        # FAILS (a digest step silently made instant) if the edit is built from a new step's defaults.
        self.assertEqual((config["delivery"], config["digest_interval_seconds"]), ("digest", 3600))
        self.assertEqual((config["url"], config["columns"]), (None, {"f_role": "title"}))

    def test_a_timing_the_connect_names_wins(self) -> None:
        step_id = self._digest_step()
        body = {"step_id": step_id, "columns": [{"label": "Role", "source": "title"}], "delivery": "instant"}
        resp, _post = self._connect(body)
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertEqual(WatchAction.objects.get(id=step_id).config["delivery"], "instant")

    def test_a_timing_merged_over_the_steps_own_is_refused_before_openbower_is_called(self) -> None:
        # An interval alone keeps the step's digest: 5s, or 0, is what the save would refuse.
        step_id = self._digest_step()
        for interval in (5, 0):
            body = {
                "step_id": step_id,
                "columns": [{"label": "Role", "source": "title"}],
                "digest_interval_seconds": interval,
            }
            with self.subTest(interval=interval):
                resp, post = self._connect(body)
                # FAILS (a 409 with the signal already made) if the body's own timing is checked, not the merged one.
                self.assertEqual(resp.status_code, 400, resp.content)
                # 5s is under the policy's floor, said under the field; 0 is the schema's own rule, said whole.
                self.assertEqual(list(resp.json()), ["digest_interval_seconds" if interval else "detail"])
                self.assertNotIn("Value error", str(resp.json()))
                post.assert_not_called()
        self.assertFalse(OpenBowerSignal.objects.exists())
        self.assertEqual(WatchAction.objects.get(id=step_id).config["digest_interval_seconds"], 3600)

    def test_a_step_whose_settings_dont_read_is_refused_before_openbower_is_called(self) -> None:
        step_id = self._digest_step()
        WatchAction.objects.filter(id=step_id).update(config={"columns": "not a map"})
        resp, post = self._connect({"step_id": step_id, "columns": [{"label": "Role", "source": "title"}]})
        # The code a test from it answers too, so a client tells it from a refused setting.
        self.assertEqual((resp.status_code, resp.json()["error"]), (400, "step_settings_unreadable"), resp.content)
        self.assertIn("leave `step_id` out to add a new one", resp.json()["detail"])
        post.assert_not_called()
        self.assertFalse(OpenBowerSignal.objects.exists())

    def test_what_we_would_refuse_is_refused_before_openbower_is_called(self) -> None:
        not_given = {"step": self.extract_id, "field": "salary"}
        cases = {
            "an input no step gives": {"columns": [{"label": "Salary", "source": not_given}]},
            "a field the items lack": {"columns": [{"label": "X", "source": "no_such_field"}]},
            "a step that isn't the watch's": {
                "step_id": self.extract_id,
                "columns": [{"label": "R", "source": "title"}],
            },
            "a column named twice": {"columns": [{"label": "R", "source": "title"}, {"label": "r", "source": "url"}]},
            "a place and a step": {"step_id": self.extract_id, "rank": 0},
            "columns and fields": {"columns": [{"label": "R", "source": "title"}], "fields": ["url"]},
            "more fields than a step takes": {"fields": [f"f{n}" for n in range(129)]},
            "a step id longer than an id": {"step_id": "x" * 27, "columns": [{"label": "R", "source": "title"}]},
        }
        for case, body in cases.items():
            with self.subTest(case):
                resp, post = self._connect(body)
                self.assertEqual(resp.status_code, 400, resp.content)
                post.assert_not_called()
        self.assertFalse(OpenBowerSignal.objects.exists())

    def test_each_refusal_lands_under_the_field_it_is_about(self) -> None:
        not_given = {"step": self.extract_id, "field": "salary"}
        cases = {
            "columns[1].source": [{"label": "Role", "source": "title"}, {"label": "Salary", "source": not_given}],
            "columns[0].source": [{"label": "X", "source": "no_such_field"}],
            "columns[0].label": [{"label": "  ", "source": "title"}],
        }
        for path, columns in cases.items():
            with self.subTest(path):
                resp, post = self._connect({"columns": columns})
                # FAILS (one flat line a form can't place) if the refusal isn't keyed by its field.
                self.assertEqual((resp.status_code, list(resp.json())), (400, [path]), resp.content)
                post.assert_not_called()
        one = [{"label": "R", "source": "title"}]
        bodies = {
            "step_id": {"step_id": self.extract_id, "columns": one},
            # Two that can't go together: under the one declared after the other (`_one_target`'s way).
            "step_id ": {"step_id": self.extract_id, "rank": 0, "columns": one},
            "columns": {"columns": one, "fields": ["url"]},
            "fields[0]": {"fields": ["x" * 65]},
        }
        for path, body in bodies.items():
            with self.subTest(path):
                resp, _post = self._connect(body)
                self.assertEqual((resp.status_code, list(resp.json())), (400, [path.strip()]), resp.content)
        self._connect({"name": "Leads", "columns": [{"label": "R", "source": "title"}]})
        taken, _post = self._connect({"name": "Leads", "columns": [{"label": "R", "source": "title"}]})
        self.assertEqual(taken.json(), {"name": ["Another signal is named Leads."]})

    def test_a_name_already_saved_is_refused_before_openbower_is_called(self) -> None:
        first, _post = self._connect({"name": "Leads", "columns": [{"label": "Role", "source": "title"}]})
        self.assertEqual(first.status_code, 201, first.content)
        again, post = self._connect({"name": "Leads", "columns": [{"label": "Role", "source": "title"}]})
        self.assertEqual(again.status_code, 400, again.content)
        self.assertIn("Another signal is named Leads.", again.content.decode())
        post.assert_not_called()

    def test_a_step_not_saved_after_the_signal_hands_back_the_saved_signal(self) -> None:
        with mock.patch("watches.services.watches.WatchActionService.add", side_effect=PolicyError("chain is full")):
            resp, _post = self._connect({})
        self.assertEqual(resp.status_code, 409, resp.content)
        body = resp.json()
        saved = OpenBowerSignal.objects.get(account_id=self.account_id)
        # FAILS (a second signal made on a retry) if the saved signal isn't handed back.
        self.assertEqual(
            (body["error"], body["signal_id"], body["signal_name"]), ("step_not_saved", str(saved.id), "Mentions")
        )
        self.assertEqual(body["column_map"]["f_title"], "title")
        self.assertEqual(
            body["detail"],
            "The signal Mentions was saved, but the step wasn't (chain is full). "
            "Point a step at Mentions rather than making another signal.",
        )
        self.assertFalse(WatchAction.objects.filter(kind="bower").exists())

    def test_named_no_columns_it_starts_with_the_earlier_outputs_then_title_and_url(self) -> None:
        resp = self.client.post(f"/v1/watches/{self.watch_id}/connect-bower?dry_run=true", NEW, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        columns = [(c["label"], c["type"], c["source"]) for c in resp.json()["columns"]]
        self.assertEqual(
            columns,
            [
                ("Company", "text", self.company),
                ("Title", "text", "title"),
                ("Url", "url", "url"),
            ],
        )
        # Placed first, no step comes before it: just the post's title and url.
        first = self.client.post(
            f"/v1/watches/{self.watch_id}/connect-bower?dry_run=true", {**NEW, "rank": 0}, format="json"
        )
        self.assertEqual([c["label"] for c in first.json()["columns"]], ["Title", "Url"])

    def test_named_no_columns_a_second_signal_from_the_watch_takes_the_next_free_name(self) -> None:
        first, _post = self._connect({})

        def another(url: str, **kw: Any) -> Any:
            # OpenBower makes another signal, with its own id and webhook URL.
            made = _created(kw["json"]["columns"])
            made["sheet"]["id"], made["webhook_url"] = "01SIG2", WEBHOOK_URL.replace("01SIG", "01SIG2")
            return _answer(made)

        with mock.patch("integrations.openbower.services.client._post", side_effect=another):
            second = self.client.post(f"/v1/watches/{self.watch_id}/connect-bower", NEW, format="json")
        self.assertEqual((first.status_code, second.status_code), (201, 201), second.content)
        self.assertEqual((first.json()["signal_name"], second.json()["signal_name"]), ("Mentions", "Mentions 2"))

    def test_more_outputs_before_it_than_a_step_takes_start_capped_not_a_500(self) -> None:
        for extract in range(3):
            fields = [{"name": f"f{extract}_{n}", "description": "a field"} for n in range(60)]
            added = self.client.post(
                f"/v1/watches/{self.watch_id}/actions", {"kind": "extract", "config": {"fields": fields}}, format="json"
            )
            self.assertEqual(added.status_code, 201, added.content)
        resp = self.client.post(f"/v1/watches/{self.watch_id}/connect-bower?dry_run=true", NEW, format="json")
        # FAILS (a 500 building a step's map past its limit) if the starting set isn't capped.
        self.assertEqual(resp.status_code, 200, resp.content)
        labels = [c["label"] for c in resp.json()["columns"]]
        self.assertEqual(len(labels), INPUT_MAP_MAX_ENTRIES)
        self.assertEqual(labels[-2:], ["Title", "Url"])

    def test_a_step_removed_after_the_preflight_hands_back_the_saved_signal(self) -> None:
        step_id = self._digest_step()
        preflight = BowerConnectService._preflight

        def then_removed(service: BowerConnectService, *args: Any, **kwargs: Any) -> Any:
            checked = preflight(service, *args, **kwargs)
            WatchAction.objects.filter(id=step_id).delete()  # another tab removes it meanwhile
            return checked

        with mock.patch.object(BowerConnectService, "_preflight", then_removed):
            resp, _post = self._connect({"step_id": step_id, "columns": [{"label": "Role", "source": "title"}]})
        # FAILS (a 500 with the signal saved and not handed back) if the failed save isn't caught.
        self.assertEqual((resp.status_code, resp.json()["error"]), (409, "step_not_saved"), resp.content)
        saved = OpenBowerSignal.objects.get(account_id=self.account_id)
        self.assertEqual(resp.json()["signal_id"], str(saved.id))
