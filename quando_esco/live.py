from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta

from quando_esco.model import AGREE, Leg, Reading, Trip, Unavailable, combine

__all__ = ["AGREE", "add_delays", "arrival", "combine", "problem", "rank"]


_FAILED = {"failed": True}


def _effective_delay(delay: int | None) -> timedelta:
    # Early vehicles may still wait; unknown delays are judged by timetable.
    if delay is None or delay < 0:
        return timedelta(0)
    return timedelta(minutes=delay)


def _check_one(source, leg: Leg) -> dict | None:
    try:
        return source.check(leg)
    except Unavailable:
        return _FAILED


def add_delays(trip: Trip, sources: list) -> Trip:
    """Asks every source about every ride, at the same time, and puts together what they say."""
    source_list = list(sources)
    tasks = [
        (leg_idx, src_idx, src, leg)
        for leg_idx, leg in enumerate(trip.legs)
        if leg.mode != "WALK"
        for src_idx, src in enumerate(source_list)
    ]

    results: dict[tuple[int, int], dict | None] = {}
    if tasks:
        with ThreadPoolExecutor(max_workers=min(4, len(tasks))) as pool:
            futures = {
                (leg_idx, src_idx): pool.submit(_check_one, src, leg)
                for leg_idx, src_idx, src, leg in tasks
            }
            for key, fut in futures.items():
                results[key] = fut.result()

    source_names = [src.name for src in source_list]
    known_names = set(source_names)
    updated: list[Leg] = []

    for leg_idx, leg in enumerate(trip.legs):
        if leg.mode == "WALK":
            updated.append(leg)
            continue

        by_source: dict[str, Reading] = {r.source: r for r in leg.readings}
        picked_track = ""
        seen = leg.seen
        unlisted = leg.unlisted

        for src_idx, src in enumerate(source_list):
            change = results.get((leg_idx, src_idx))
            if change is _FAILED:
                continue        # what it said before is the best there is
            change = change or {}
            by_source.pop(src.name, None)        # a source that knows nothing any more: its old delay would look new
            if change.get("reading"):
                by_source[src.name] = change["reading"]
            if not picked_track and change.get("track"):
                picked_track = str(change["track"])
            if "seen" in change and change["seen"] is not None:
                seen = tuple(change["seen"])
            if "unlisted" in change:
                unlisted = bool(change["unlisted"])

        ordered = tuple(
            [by_source[name] for name in source_names if name in by_source]
            + [r for name, r in by_source.items() if name not in known_names]
        )
        delay, low, cancelled, maybe_cancelled = combine(ordered)
        updated.append(
            replace(
                leg,
                track=picked_track or leg.track,
                readings=ordered,
                delay=delay,
                low=low,
                cancelled=cancelled,
                maybe_cancelled=maybe_cancelled,
                unlisted=unlisted,
                seen=seen,
            )
        )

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

    if any(leg.maybe_cancelled for leg in trip.legs):
        return "doubt"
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
        prob = problem(trip)
        doubt = 1 if prob == "doubt" else 0
        has_problem = prob not in ("", "doubt")
        arr = arrival(trip)
        rides_count = len(trip.rides)
        if has_problem:
            return (2, arr.timestamp(), rides_count, doubt)
        if arrive and when is not None:
            if arr <= when:
                # On-time trips: latest departure first, then fewer rides, then no doubt.
                return (0, -trip.leave.timestamp(), rides_count, doubt)
            return (1, arr.timestamp(), rides_count, doubt)
        return (0, arr.timestamp(), rides_count, doubt)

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
