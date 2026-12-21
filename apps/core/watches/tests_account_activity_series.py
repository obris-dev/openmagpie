"""Activity over time: `GET /v1/activity/series`, the figures per hour or day
in the reader's time zone, every bucket present."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone

from watches.models import WatchActionRun

from .tests_account_activity import HOUR, RUN, _Watches

DAY = timedelta(days=1)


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
        for key in ("entered", "filtered_out", "delivered", "failed"):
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

    def test_entered_lands_on_the_day_the_post_came_in_not_the_day_it_finished(self) -> None:
        run = self._run(self.filter, RUN.GATED, ago=3 * DAY)
        WatchActionRun.objects.filter(id=run.id).update(completed_at=timezone.now() - DAY)
        points = self._series("window=7d&tz=UTC")["points"]
        entered_on = [p["start"][:10] for p in points if p["entered"]]
        filtered_on = [p["start"][:10] for p in points if p["filtered_out"]]
        self.assertEqual(entered_on, [(timezone.now() - 3 * DAY).astimezone(UTC).date().isoformat()])
        self.assertEqual(filtered_on, [(timezone.now() - DAY).astimezone(UTC).date().isoformat()])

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
