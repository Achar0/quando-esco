from dataclasses import asdict
from datetime import datetime
import json
import threading
import unittest
from zoneinfo import ZoneInfo

from quando_esco.live import AGREE, add_delays, arrival, combine, problem, rank
from quando_esco.model import Leg, Reading, Trip, Unavailable
from quando_esco.trains import Stop, Train, Trains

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
    maybe_cancelled: bool = False,
    readings: tuple[Reading, ...] = (),
    track: str = "",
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
        maybe_cancelled=maybe_cancelled,
        readings=readings,
        track=track,
    )


class TestLive(unittest.TestCase):
    def test_combine_table(self) -> None:
        self.assertEqual(AGREE, 4)
        cases = [
            ("empty", (), (None, None, False, False)),
            ("unknown_only", (Reading("A", None, False), Reading("B", None, False)), (None, None, False, False)),
            ("single_delay", (Reading("VT", 3, False),), (3, None, False, False)),
            ("agree_within_4", (Reading("VT", 2, False), Reading("Tr", 6, False)), (2, None, False, False)),
            ("agree_early_clamped_to_0", (Reading("VT", -3, False), Reading("Tr", 2, False)), (-3, None, False, False)),
            ("agree_both_early", (Reading("VT", -10, False), Reading("Tr", -1, False)), (-10, None, False, False)),
            ("disagree_positive", (Reading("VT", 2, False), Reading("Tr", 7, False)), (7, 2, False, False)),
            ("disagree_early_keeps_raw_low", (Reading("VT", -3, False), Reading("Tr", 5, False)), (5, -3, False, False)),
            ("all_cancelled", (Reading("VT", None, True), Reading("Tr", None, True)), (None, None, True, False)),
            ("cancelled_plus_silent", (Reading("VT", None, True), Reading("Tr", None, False)), (None, None, True, False)),
            ("cancelled_vs_running", (Reading("VT", None, True), Reading("Tr", 4, False)), (4, None, False, True)),
            ("running_vs_cancelled", (Reading("VT", 1, False), Reading("Tr", None, True)), (1, None, False, True)),
        ]
        for label, readings, expected in cases:
            with self.subTest(label):
                self.assertEqual(combine(readings), expected)

    def test_leg_survives_asdict_json_roundtrip(self) -> None:
        leg = ride(
            "FR 9657", 19, 37, 21, 43,
            train=9657,
            delay=10,
            track="18",
            readings=(Reading("ViaggiaTreno", 10, False), Reading("Transitous", 10, False)),
        )
        raw = json.dumps(asdict(leg), default=lambda d: d.isoformat())
        back = json.loads(raw)
        rebuilt = Leg(
            **{
                **back,
                "start": datetime.fromisoformat(back["start"]),
                "end": datetime.fromisoformat(back["end"]),
                "readings": tuple(Reading(*r) for r in back["readings"]),
                "seen": tuple(back["seen"]),
                "alerts": tuple(back["alerts"]),
            }
        )
        self.assertEqual(rebuilt, leg)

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

        class FakeTrains(Trains):
            passed = False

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
        enriched = add_delays(trip, [fake])
        # First train failed -> delay remains None; second still succeeds and picks stop delay & dest cancel.
        self.assertIsNone(enriched.legs[0].delay)
        self.assertFalse(enriched.legs[0].cancelled)
        self.assertEqual(enriched.legs[1].delay, 5)
        self.assertTrue(enriched.legs[1].cancelled)
        self.assertIsNone(enriched.legs[2].delay)
        fake.passed = True      # already left: how late it is now
        self.assertEqual(add_delays(trip, [fake]).legs[1].delay, 2)

    def test_readings_kept_replaced_ordered_and_walk_skipped(self) -> None:
        initial = ride(
            "FR 9657", 19, 0, 20, 0,
            readings=(Reading("Transitous", 4, False), Reading("Extra", 3, False)),
            delay=4,
            track="18",
        )
        w = walk(18, 50, 19, 0)
        trip = Trip((w, initial))

        walk_called = False

        class FailingTransitous:
            name = "Transitous"

            def check(self, leg: Leg):
                nonlocal walk_called
                if leg.mode == "WALK":
                    walk_called = True
                raise Unavailable("Transitous")

        class DirectVT:
            name = "ViaggiaTreno"

            def check(self, leg: Leg):
                nonlocal walk_called
                if leg.mode == "WALK":
                    walk_called = True
                return {"reading": Reading("ViaggiaTreno", 11, False), "track": "10"}

        class BusSat:
            name = "HelloBus"

            def check(self, leg: Leg):
                return {"seen": ("18:58",)}

        out = add_delays(trip, [DirectVT(), FailingTransitous(), BusSat()])
        self.assertFalse(walk_called)
        updated = out.legs[1]
        # Ordered by sources list first (ViaggiaTreno, kept Transitous), then others (Extra).
        self.assertEqual(
            updated.readings,
            (
                Reading("ViaggiaTreno", 11, False),
                Reading("Transitous", 4, False),
                Reading("Extra", 3, False),
            ),
        )
        self.assertEqual(updated.delay, 11)
        self.assertEqual(updated.low, 3)
        self.assertEqual(updated.track, "10")
        self.assertEqual(updated.seen, ("18:58",))

        # Subsequent refresh from Transitous replaces Transitous's old reading.
        class FreshTransitous:
            name = "Transitous"

            def check(self, leg: Leg):
                return {"reading": Reading("Transitous", 10, False)}

        class SilentVT:
            name = "ViaggiaTreno"

            def check(self, leg: Leg):
                return None

        # A source that answers but knows nothing any more: its old delay would look like a new one.
        out2 = add_delays(out, [SilentVT(), FreshTransitous()])
        updated2 = out2.legs[1]
        self.assertEqual(
            updated2.readings,
            (
                Reading("Transitous", 10, False),
                Reading("Extra", 3, False),
            ),
        )

    def test_order_kept_with_concurrent_threads(self) -> None:
        legs = tuple(ride(f"R{i}", 19, i, 19, i + 10) for i in range(4))
        trip = Trip(legs)
        barrier = threading.Barrier(4, timeout=2.0)
        first_Released = threading.Event()

        class CoordinatedSource:
            name = "SourceA"

            def check(self, leg: Leg):
                # Proves all 4 rides enter check concurrently in the pool.
                barrier.wait()
                idx = int(leg.line[1:])
                if idx == 3:
                    first_Released.set()
                else:
                    first_Released.wait(timeout=2.0)
                return {"reading": Reading("SourceA", idx * 2, False)}

        enriched = add_delays(trip, [CoordinatedSource()])
        self.assertEqual([l.line for l in enriched.legs], ["R0", "R1", "R2", "R3"])
        self.assertEqual([l.delay for l in enriched.legs], [0, 2, 4, 6])

    def test_problem_missed_doubt_and_safe_changes(self) -> None:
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

        # Cancelled ride reports "cancelled" even if maybe_cancelled is present elsewhere.
        cancelled = Trip((
            ride("S3", 19, 0, 19, 10, cancelled=True),
            ride("S9", 19, 20, 19, 30, maybe_cancelled=True),
        ))
        self.assertEqual(problem(cancelled), "cancelled")

        # Missed beats doubt; doubt appears when maybe_cancelled and nothing worse.
        missed_and_doubt = Trip((
            ride("S3", 19, 0, 19, 10, delay=12, maybe_cancelled=True),
            walk(19, 10, 19, 13),
            ride("S9", 19, 15, 19, 30, delay=0),
        ))
        self.assertEqual(problem(missed_and_doubt), "missed")

        only_doubt = Trip((ride("S3", 19, 0, 19, 10, delay=2, maybe_cancelled=True),))
        self.assertEqual(problem(only_doubt), "doubt")

    def test_arrival_ignores_negative_and_unknown_delay(self) -> None:
        early = Trip((ride("S3", 19, 0, 19, 20, delay=-3), walk(19, 20, 19, 25)))
        self.assertEqual(arrival(early), dt(19, 25))

        late = Trip((ride("S3", 19, 0, 19, 20, delay=7), walk(19, 20, 19, 25)))
        self.assertEqual(arrival(late), dt(19, 32))

        unknown = Trip((ride("S3", 19, 0, 19, 20, delay=None), walk(19, 20, 19, 25)))
        self.assertEqual(arrival(unknown), dt(19, 25))

        walk_only = Trip((walk(19, 0, 19, 12),))
        self.assertEqual(arrival(walk_only), dt(19, 12))

    def test_rank_arrive_leave_ties_doubt_and_dedup(self) -> None:
        when = dt(20, 0)

        t_early_leave = Trip((ride("M1", 19, 20, 19, 50),))
        t_late_leave = Trip((ride("M2", 19, 30, 19, 55),))
        t_late_leave_dup = Trip((ride("M2", 19, 30, 19, 56),))
        t_late = Trip((ride("S3", 19, 35, 20, 5),))
        t_cancelled = Trip((ride("S9", 19, 45, 19, 55, cancelled=True),))

        ranked = rank([t_cancelled, t_late, t_early_leave, t_late_leave, t_late_leave_dup], when, arrive=True)
        self.assertEqual(ranked, [t_late_leave, t_early_leave, t_late, t_cancelled])

        ranked_dep = rank([t_cancelled, t_late, t_early_leave, t_late_leave], when, arrive=False)
        self.assertEqual(ranked_dep, [t_early_leave, t_late_leave, t_late, t_cancelled])

        t_one_ride = Trip((ride("M1", 19, 30, 19, 55),))
        t_two_rides = Trip((ride("M3", 19, 30, 19, 40), ride("M2", 19, 45, 19, 55)))
        self.assertEqual(rank([t_two_rides, t_one_ride], when, arrive=True), [t_one_ride, t_two_rides])

        # A "doubt" trip sorts as having no problem (beats slower/earlier-leaving trip),
        # but comes after an equal trip without doubt.
        t_doubt_fast = Trip((ride("S1", 19, 35, 19, 55, maybe_cancelled=True),))
        t_equal_clean = Trip((ride("S2", 19, 35, 19, 55),))
        self.assertEqual(
            rank([t_doubt_fast, t_early_leave, t_equal_clean, t_cancelled], when, arrive=True),
            [t_equal_clean, t_doubt_fast, t_early_leave, t_cancelled],
        )


if __name__ == "__main__":
    unittest.main()
