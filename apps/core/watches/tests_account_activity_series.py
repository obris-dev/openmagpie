"""Activity over time: `GET /v1/activity/series`, the figures per hour or day
in the reader's time zone, every bucket present."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from watches.models import WatchActionRun
from watches.services.runs import WatchActionRunService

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
        self.assertEqual(series["bucket"], "day")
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

    def test_a_range_to_now_ends_where_the_summary_counted_to(self) -> None:
        # "Last 48 hours" is two days to the instant: hourly. The summary says
        # where it counted to, and a series read with that end matches it.
        self._run(self.filter, RUN.GATED, ago=3 * HOUR)
        self.assertEqual(self._series("completed_since=48h&tz=UTC")["bucket"], "hour")
        summary = self.client.get("/v1/activity/summary?completed_since=48h").json()
        self.assertIsNotNone(summary["until"])
        query = f"completed_since={summary['since']}&completed_until={summary['until']}&tz=UTC".replace("+", "%2B")
        series = self._series(query)
        self.assertEqual(series["bucket"], "hour")
        self.assertEqual(sum(point["filtered_out"] for point in series["points"]), summary["figures"]["filtered_out"])

    def test_two_days_or_less_is_by_the_hour(self) -> None:
        self._run(self.filter, RUN.GATED, ago=3 * HOUR)
        series = self._series("completed_since=24h&tz=UTC")
        self.assertEqual(series["bucket"], "hour")
        self.assertIn(len(series["points"]), (24, 25))  # the hour it started in, to now
        self.assertEqual(sum(point["filtered_out"] for point in series["points"]), 1)

    def test_a_zone_it_doesnt_know_is_a_400_under_tz(self) -> None:
        for raw in ("Mars/Olympus", "../etc/passwd"):
            with self.subTest(tz=raw):
                resp = self.client.get(f"/v1/activity/series?tz={raw}")
                self.assertEqual(resp.status_code, 400)
                self.assertIn("tz", resp.json())

    def test_an_end_past_now_reads_as_up_to_now(self) -> None:
        # Nothing has happened after now: a far end builds no more than the
        # range's year allows, and the furthest one isn't an error.
        self._run(self.filter, RUN.GATED, ago=2 * HOUR)
        for until in ("9999-12-30T00:00:00Z", "9999-12-31T23:59:59Z"):
            with self.subTest(until=until):
                series = self._series(f"completed_since=7d&completed_until={until}&tz=UTC")
                self.assertEqual(len(series["points"]), 8)  # the 7 days to now, a partial first and last
                self.assertEqual(sum(point["filtered_out"] for point in series["points"]), 1)
        tonight = (timezone.now().astimezone(UTC) + DAY).replace(hour=0, minute=0, second=0, microsecond=0)
        today = self._series(f"completed_since=1d&completed_until={tonight.isoformat()}&tz=UTC".replace("+", "%2B"))
        self.assertEqual(today["bucket"], "hour")

    def test_a_series_past_a_year_is_refused_by_its_buckets(self) -> None:
        since = timezone.now() - 400 * DAY
        with self.assertRaises(ValueError):
            WatchActionRunService(account_id=self.filter.account_id).activity_series(
                since=since, until=timezone.now(), tz=ZoneInfo("UTC")
            )

    def _at(self, *moments: str) -> None:
        """A filtered-out run that came in and finished at each UTC moment."""
        for moment in moments:
            run = self._run(self.filter, RUN.GATED)
            at = datetime.fromisoformat(moment)
            WatchActionRun.objects.filter(id=run.id).update(created_at=at, completed_at=at)

    def _hours(self, since: str, until: str, tz: str) -> list[tuple[str, int]]:
        points = self._series(f"completed_since={since}&completed_until={until}&tz={tz}".replace("+", "%2B"))["points"]
        return [(p["start"], p["filtered_out"]) for p in points if p["filtered_out"]]

    def test_a_fall_back_nights_two_1am_hours_are_two_buckets(self) -> None:
        # New York, 2026-11-01: 01:00 EDT is 05:00Z, the repeated 01:00 EST is 06:00Z.
        self._at("2026-11-01T05:30:00+00:00", "2026-11-01T06:30:00+00:00")
        hours = self._hours("2026-11-01T04:00:00Z", "2026-11-01T09:00:00Z", "America/New_York")
        self.assertEqual(hours, [("2026-11-01T01:00:00-04:00", 1), ("2026-11-01T01:00:00-05:00", 1)])

    def test_a_range_starting_inside_the_repeated_hour_buckets_it(self) -> None:
        self._at("2026-11-01T06:40:00+00:00")
        hours = self._hours("2026-11-01T06:20:00Z", "2026-11-01T09:00:00Z", "America/New_York")
        self.assertEqual(hours, [("2026-11-01T01:00:00-05:00", 1)])

    def test_half_hour_zones_bucket_on_their_own_hours(self) -> None:
        # Lord Howe Island, 2026-04-05 local: +11:00 falls back half an hour to +10:30 at 15:00Z.
        self._at("2026-04-04T14:10:00+00:00", "2026-04-04T16:10:00+00:00")
        hours = self._hours("2026-04-04T13:00:00Z", "2026-04-04T18:00:00Z", "Australia/Lord_Howe")
        self.assertEqual(hours, [("2026-04-05T01:00:00+11:00", 1), ("2026-04-05T02:00:00+10:30", 1)])
        # Inside the half hour the change repeats (+11 to +10:30) or skips
        # (+10:30 to +11): each run lands in the bar it fell in.
        self._at("2026-04-04T15:10:00+00:00")
        hours = self._hours("2026-04-04T13:00:00Z", "2026-04-04T18:00:00Z", "Australia/Lord_Howe")
        self.assertEqual(hours, [("2026-04-05T01:00:00+11:00", 2), ("2026-04-05T02:00:00+10:30", 1)])
        self._at("2026-10-03T15:40:00+00:00")
        hours = self._hours("2026-10-03T13:00:00Z", "2026-10-03T18:00:00Z", "Australia/Lord_Howe")
        self.assertEqual(hours, [("2026-10-04T01:00:00+10:30", 1)])
        self._at("2026-04-04T16:50:00+00:00")  # India, +05:30 all year: 22:20 local
        self.assertEqual(
            self._hours("2026-04-04T16:00:00Z", "2026-04-04T18:00:00Z", "Asia/Kolkata")[-1][0][11:16], "22:00"
        )

    def test_a_zone_the_database_doesnt_know_is_a_400_under_tz(self) -> None:
        resp = self.client.get("/v1/activity/series?tz=localtime")
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json(), {"tz": ["unknown time zone 'localtime'"]})

    def test_another_accounts_watch_is_a_404_and_the_reads_are_fixed(self) -> None:
        other = SignupOperation(email="other@example.com", password="Str0ng-Passw0rd!").run()
        client = APIClient()
        client.force_authenticate(user=other)
        resp = client.get(f"/v1/activity/series?watch={self.logs}")
        self.assertEqual(resp.status_code, 404)
        self.assertEqual(resp.json()["error"], "not_found")

        def reads(n: int) -> int:
            for _ in range(n):
                self._run(self.filter, RUN.GATED)
            with CaptureQueriesContext(connection) as ctx:
                self._series(f"window=7d&tz=UTC&watch={self.hiring}")
            return len(ctx.captured_queries)

        self.assertEqual(reads(1), reads(5))
