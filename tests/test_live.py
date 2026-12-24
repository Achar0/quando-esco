import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

from quando_esco.live import add_delays, arrival, problem, rank
from quando_esco.model import Leg, Trip, Unavailable
from quando_esco.trains import Stop, Train

ROME = ZoneInfo("Europe/Rome")


def dt(hour: int, minute: int) -> datetime:
    return datetime(2026, 12, 24, hour, minute, tzinfo=ROME)


def walk(start_h: int, start_m: int, end_h: int, end_m: int) -> Leg:
    return Leg("WALK", "", dt(start_h, start_m), dt(end_h, end_m), "A", "B")


def ride(
    line: str,
    start_h: int,
    start_m: int,
    end_h: int,
    end_m: int,
    *,
    mode: str = "REGIONAL_RAIL",
    origin_id: str = "",
    dest_id: str = "",
    train: int | None = None,
    delay: int | None = None,
    cancelled: bool = False,
) -> Leg:
    return Leg(
        mode=mode,
        line=line,
        start=dt(start_h, start_m),
        end=dt(end_h, end_m),
        origin="A",
        dest="B",
        origin_id=origin_id,
        dest_id=dest_id,
        train=train,
        delay=delay,
        cancelled=cancelled,
    )


class TestLive(unittest.TestCase):
    def test_add_delays_and_unavailable_isolation(self) -> None:
        leg1 = ride(
            "S3", 19, 0, 19, 10,
            origin_id="it-Lombardia-Trenord_S01066",
            dest_id="it-Lombardia-Trenord_S01642",
            train=883,
        )
        leg2 = ride(
            "S9", 19, 20, 19, 30,
            origin_id="it-Lombardia-Trenord_S01642",
            dest_id="it-Lombardia-Trenord_S01645",
            train=24996,
        )
        leg_metro = ride(
            "M1", 19, 35, 19, 45,
            mode="SUBWAY",
            origin_id="it-Lombardia-ATM_DUOMO",
            dest_id="it-Lombardia-ATM_ISOLA",
        )
        trip = Trip((leg1, leg2, leg_metro))

        class FakeTrains:
            def train(self, number, station, planned):
                if number == 883:
                    raise Unavailable("ViaggiaTreno")
                if number == 24996:
                    return Train(
                        number=24996,
                        delay=2,
                        cancelled=False,
                        stops={
                            "S01642": Stop("S01642", planned, delay=5, passed=self.passed, cancelled=False),
                            "S01645": Stop("S01645", None, delay=2, passed=False, cancelled=True),
                        },
                        seen_at=planned,
                    )
                return None

        fake = FakeTrains()
        fake.passed = False
        enriched = add_delays(trip, fake)
        # First train failed -> delay remains None; second still succeeds and picks stop delay & dest cancel.
        self.assertIsNone(enriched.legs[0].delay)
        self.assertFalse(enriched.legs[0].cancelled)
        self.assertEqual(enriched.legs[1].delay, 5)
        self.assertTrue(enriched.legs[1].cancelled)
        self.assertIsNone(enriched.legs[2].delay)
        fake.passed = True      # already left: how late it is now
        self.assertEqual(add_delays(trip, fake).legs[1].delay, 2)

    def test_problem_missed_and_safe_changes(self) -> None:
        # 5-minute change (3 min walk + 2 min buffer): +12 min breaks it.
        tight = Trip((
            ride("S3", 19, 0, 19, 10, delay=12),
            walk(19, 10, 19, 13),
            ride("S9", 19, 15, 19, 30, delay=0),
        ))
        self.assertEqual(problem(tight), "missed")

        # 15-minute change (3 min walk + 12 min buffer): +12 min still fits (19:22 + 3 = 19:25 <= 19:25).
        wide = Trip((
            ride("S3", 19, 0, 19, 10, delay=12),
            walk(19, 10, 19, 13),
            ride("S9", 19, 25, 19, 40, delay=0),
        ))
        self.assertEqual(problem(wide), "")

        # Both trains late by 10 stays fine.
        both_late = Trip((
            ride("S3", 19, 0, 19, 10, delay=10),
            walk(19, 10, 19, 13),
            ride("S9", 19, 15, 19, 30, delay=10),
        ))
        self.assertEqual(problem(both_late), "")

        # Cancelled ride reports "cancelled".
        cancelled = Trip((ride("S3", 19, 0, 19, 10, cancelled=True),))
        self.assertEqual(problem(cancelled), "cancelled")

    def test_arrival_ignores_negative_and_unknown_delay(self) -> None:
        early = Trip((ride("S3", 19, 0, 19, 20, delay=-3), walk(19, 20, 19, 25)))
        self.assertEqual(arrival(early), dt(19, 25))

        late = Trip((ride("S3", 19, 0, 19, 20, delay=7), walk(19, 20, 19, 25)))
        self.assertEqual(arrival(late), dt(19, 32))

        unknown = Trip((ride("S3", 19, 0, 19, 20, delay=None), walk(19, 20, 19, 25)))
        self.assertEqual(arrival(unknown), dt(19, 25))

        walk_only = Trip((walk(19, 0, 19, 12),))
        self.assertEqual(arrival(walk_only), dt(19, 12))

    def test_rank_arrive_leave_ties_and_dedup(self) -> None:
        when = dt(20, 0)

        # On time, leaves earlier
        t_early_leave = Trip((ride("M1", 19, 20, 19, 50),))
        # On time, leaves later -> should win for arrive=True
        t_late_leave = Trip((ride("M2", 19, 30, 19, 55),))
        # Duplicate of t_late_leave (same line and start) -> deduplicated
        t_late_leave_dup = Trip((ride("M2", 19, 30, 19, 56),))
        # Late arrival -> after on-time ones
        t_late = Trip((ride("S3", 19, 35, 20, 5),))
        # Cancelled, even though fastest -> must be last
        t_cancelled = Trip((ride("S9", 19, 45, 19, 55, cancelled=True),))

        ranked = rank([t_cancelled, t_late, t_early_leave, t_late_leave, t_late_leave_dup], when, arrive=True)
        self.assertEqual(ranked, [t_late_leave, t_early_leave, t_late, t_cancelled])

        # For arrive=False, earliest arrival wins, and cancelled is still last.
        ranked_dep = rank([t_cancelled, t_late, t_early_leave, t_late_leave], when, arrive=False)
        self.assertEqual(ranked_dep, [t_early_leave, t_late_leave, t_late, t_cancelled])

        # Ties broken by fewer rides.
        t_one_ride = Trip((ride("M1", 19, 30, 19, 55),))
        t_two_rides = Trip((ride("M3", 19, 30, 19, 40), ride("M2", 19, 45, 19, 55)))
        self.assertEqual(rank([t_two_rides, t_one_ride], when, arrive=True), [t_one_ride, t_two_rides])


if __name__ == "__main__":
    unittest.main()
