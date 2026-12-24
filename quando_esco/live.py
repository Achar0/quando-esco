from dataclasses import replace
from datetime import datetime, timedelta

from quando_esco.model import Leg, Trip, Unavailable
from quando_esco.routes import station_code


def _effective_delay(delay: int | None) -> timedelta:
    # Early trains may still wait; unknown delays are judged by timetable.
    if delay is None or delay < 0:
        return timedelta(0)
    return timedelta(minutes=delay)


def add_delays(trip: Trip, trains) -> Trip:
    updated: list[Leg] = []
    for leg in trip.legs:
        origin_code = station_code(leg.origin_id)
        if leg.mode == "WALK" or leg.train is None or not origin_code:
            updated.append(leg)
            continue

        try:
            info = trains.train(leg.train, origin_code, leg.start)
        except Unavailable:
            updated.append(leg)
            continue

        if info is None:
            updated.append(leg)
            continue

        origin_stop = info.stops.get(origin_code)
        dest_code = station_code(leg.dest_id)
        dest_stop = info.stops.get(dest_code) if dest_code else None

        # Once it has left your stop, what counts is how late it is now
        waiting = origin_stop is not None and not origin_stop.passed
        delay = origin_stop.delay if waiting else info.delay
        cancelled = (
            leg.cancelled
            or info.cancelled
            or (origin_stop is not None and origin_stop.cancelled)
            or (dest_stop is not None and dest_stop.cancelled)
        )
        updated.append(replace(leg, delay=delay, cancelled=cancelled))
    return Trip(legs=tuple(updated))


def problem(trip: Trip) -> str:
    if any(leg.cancelled for leg in trip.legs):
        return "cancelled"

    ride_indices = [i for i, leg in enumerate(trip.legs) if leg.mode != "WALK"]
    for idx, next_idx in zip(ride_indices, ride_indices[1:]):
        cur = trip.legs[idx]
        nxt = trip.legs[next_idx]
        walk = sum(
            (trip.legs[k].end - trip.legs[k].start for k in range(idx + 1, next_idx)),
            timedelta(0),
        )
        if cur.end + _effective_delay(cur.delay) + walk > nxt.start + _effective_delay(nxt.delay):
            return "missed"
    return ""


def arrival(trip: Trip) -> datetime:
    ride_indices = [i for i, leg in enumerate(trip.legs) if leg.mode != "WALK"]
    if not ride_indices:
        return trip.arrive
    last_idx = ride_indices[-1]
    last_ride = trip.legs[last_idx]
    walk_after = sum(
        (leg.end - leg.start for leg in trip.legs[last_idx + 1 :]),
        timedelta(0),
    )
    return last_ride.end + _effective_delay(last_ride.delay) + walk_after


def rank(trips: list[Trip], when: datetime | None, arrive: bool) -> list[Trip]:
    def key(trip: Trip):
        has_problem = 1 if problem(trip) else 0
        arr = arrival(trip)
        rides_count = len(trip.rides)
        if has_problem:
            return (2, arr.timestamp(), rides_count)
        if arrive and when is not None:
            if arr <= when:
                # On-time trips: latest departure first, then fewer rides.
                return (0, -trip.leave.timestamp(), rides_count)
            return (1, arr.timestamp(), rides_count)
        return (0, arr.timestamp(), rides_count)

    ordered = sorted(trips, key=key)
    seen: set[tuple[tuple[str, datetime], ...]] = set()
    unique: list[Trip] = []
    for trip in ordered:
        sig = tuple((r.line, r.start) for r in trip.rides)
        if sig in seen:
            continue
        seen.add(sig)
        unique.append(trip)
    return unique
