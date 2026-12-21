"""Activity over time: the summary's `previous` figures (the range of the same
length just before, for each figure's change) and `GET /v1/activity/series`,
the figures per hour or day in the reader's time zone, every bucket present."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone

from watches.models import WatchActionRun

from .tests_account_activity import HOUR, RUN, _Watches

DAY = timedelta(days=1)


class ActivityPreviousTests(_Watches):
    def _summary(self, query: str) -> dict:
        resp = self.client.get(f"/v1/activity/summary?{query}")
        self.assertEqual(resp.status_code, 200, resp.content)
        return resp.json()

    def test_previous_is_the_range_of_the_same_length_just_before(self) -> None:
        self._run(self.filter, RUN.GATED, ago=2 * HOUR)  # this week
        self._run(self.filter, RUN.GATED, ago=8 * DAY)  # the week before
        self._run(self.filter, RUN.GATED, ago=20 * DAY)  # neither
        self._run(self.webhook, RUN.PENDING, ago=None)  # the queue is now, never "previous"
        body = self._summary("window=7d")
        self.assertEqual(body["figures"]["filtered_out"], 1)
        self.assertEqual(body["previous"]["filtered_out"], 1)
        self.assertEqual(body["previous"]["waiting"], 0)
        narrowed = self._summary(f"window=7d&watch={self.logs}")
        self.assertEqual(narrowed["previous"]["filtered_out"], 0)

    def test_previous_is_null_when_it_would_reach_back_past_a_year(self) -> None:
        self.assertIsNone(self._summary("completed_since=300d")["previous"])
        self.assertIsNotNone(self._summary("completed_since=100d")["previous"])


class ActivitySeriesTests(_Watches):
    def _series(self, query: str) -> dict:
        resp = self.client.get(f"/v1/activity/series?{query}")
        self.assertEqual(resp.status_code, 200, resp.content)
        return resp.json()

    def _finished_at(self, run: WatchActionRun, at: datetime) -> None:
        WatchActionRun.objects.filter(id=run.id).update(completed_at=at)

    def test_every_day_is_a_point_and_the_points_add_up_to_the_figures(self) -> None:
        self._through()
        self._run(self.filter, RUN.GATED, ago=3 * DAY)
        self._run(self.log, RUN.ERRORED, ago=5 * DAY)
        series = self._series("window=7d&tz=UTC")
        self.assertEqual(series["step"], "day")
        self.assertEqual(len(series["points"]), 8)  # a partial first and last day
        figures = self.client.get("/v1/activity/summary?window=7d").json()["figures"]
        for key in ("judged", "filtered_out", "delivered", "failed"):
            with self.subTest(key=key):
                self.assertEqual(sum(point[key] for point in series["points"]), figures[key])

    def test_days_are_the_readers_days(self) -> None:
        # 02:00 UTC is still the day before in New York.
        midnight = timezone.now().astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0) - 5 * DAY
        self._finished_at(self._run(self.filter, RUN.GATED), midnight + 2 * HOUR)
        since, until = (midnight - 3 * DAY).isoformat(), (midnight + 3 * DAY).isoformat()
        query = f"completed_since={since}&completed_until={until}".replace("+", "%2B")
        for tz, day in (("UTC", midnight.date()), ("America/New_York", (midnight - DAY).date())):
            with self.subTest(tz=tz):
                points = self._series(f"{query}&tz={tz}")["points"]
                hit = [p for p in points if p["filtered_out"]]
                self.assertEqual(len(hit), 1)
                self.assertEqual(datetime.fromisoformat(hit[0]["start"]).astimezone(ZoneInfo(tz)).date(), day)

    def test_two_days_or_less_is_by_the_hour(self) -> None:
        self._run(self.filter, RUN.GATED, ago=3 * HOUR)
        series = self._series("completed_since=24h&tz=UTC")
        self.assertEqual(series["step"], "hour")
        self.assertIn(len(series["points"]), (24, 25))  # the hour it started in, to now
        self.assertEqual(sum(point["filtered_out"] for point in series["points"]), 1)

    def test_a_zone_it_doesnt_know_is_a_400_under_tz(self) -> None:
        for raw in ("Mars/Olympus", "../etc/passwd"):
            with self.subTest(tz=raw):
                resp = self.client.get(f"/v1/activity/series?tz={raw}")
                self.assertEqual(resp.status_code, 400)
                self.assertIn("tz", resp.json())
