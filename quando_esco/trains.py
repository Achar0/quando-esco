from dataclasses import dataclass
from datetime import datetime, timedelta
import threading
import urllib.parse

from quando_esco import web
from quando_esco.model import ROME, Leg, Reading, Unavailable, believable
from quando_esco.routes import station_code

_BASE = "http://www.viaggiatreno.it/infomobilita/resteasy/viaggiatreno/"
_SERVICE = "ViaggiaTreno"
_CACHE_TTL = timedelta(seconds=60)
_BREAKER_TTL = timedelta(seconds=60)
_SLOW = timedelta(seconds=5)
_DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_MONTHS = ("", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


@dataclass(frozen=True)
class Stop:
    code: str
    planned: datetime | None
    delay: int | None
    passed: bool
    cancelled: bool
    track: str = ""
    arrival: datetime | None = None


@dataclass(frozen=True)
class Train:
    number: int
    delay: int | None
    cancelled: bool
    stops: dict[str, Stop]
    seen_at: datetime | None

    def stop(self, code: str, planned: datetime) -> Stop | None:
        if code in self.stops:
            return self.stops[code]
        near = [
            s for s in self.stops.values()
            if any(abs(t - planned) <= timedelta(minutes=2) for t in (s.planned, s.arrival) if t is not None)
        ]
        return near[0] if len(near) == 1 else None


@dataclass(frozen=True)
class Board:
    number: int
    line_dest: str
    planned: datetime
    delay: int | None
    started: bool
    track: str = ""


def _is_num(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _as_int(value) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            return None
    return None


def _from_ms(ms) -> datetime | None:
    if ms is None:
        return None
    if not _is_num(ms):
        raise ValueError("bad ms timestamp")
    try:
        return datetime.fromtimestamp(ms / 1000, tz=ROME)
    except (OverflowError, OSError, ValueError) as err:
        raise ValueError("out of range timestamp") from err


def _track(item: dict) -> str:
    for key in ("binarioEffettivoPartenzaDescrizione", "binarioProgrammatoPartenzaDescrizione"):
        val = item.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def _format_board_time(dt: datetime) -> str:
    # Always use English weekday/month names regardless of the system locale.
    dt_rome = dt.astimezone(ROME)
    day = _DAYS[dt_rome.weekday()]
    month = _MONTHS[dt_rome.month]
    offset = dt_rome.strftime("%z")
    return f"{day} {month} {dt_rome.day:02d} {dt_rome.year} {dt_rome:%H:%M:%S} GMT{offset}"


def _parse_train(data) -> Train:
    if not isinstance(data, dict):
        raise Unavailable(_SERVICE)
    number = _as_int(data.get("numeroTreno"))
    if number is None:
        raise Unavailable(_SERVICE)

    seen_raw = data.get("oraUltimoRilevamento")
    try:
        seen_at = _from_ms(seen_raw) if seen_raw else None
    except ValueError:
        raise Unavailable(_SERVICE) from None

    # A train never detected by the network has unknown delay, never 0.
    if seen_at is None:
        delay = None
    elif data.get("ritardo") is None:
        delay = None
    else:
        delay = _as_int(data.get("ritardo"))
        if delay is None:
            raise Unavailable(_SERVICE)
        delay = believable(delay)

    cancelled = data.get("tipoTreno") == "ST" or data.get("provvedimento") == 1
    fermate = data.get("fermate")
    if fermate is not None and not isinstance(fermate, list):
        raise Unavailable(_SERVICE)

    stops: dict[str, Stop] = {}
    for item in fermate or []:
        if not isinstance(item, dict):
            continue
        code = item.get("id")
        if not isinstance(code, str) or not code.strip():
            continue
        code = code.strip()
        dep_ms = item.get("partenza_teorica")
        arr_ms = item.get("arrivo_teorico")
        try:
            dep = _from_ms(dep_ms)
            arr = _from_ms(arr_ms)
        except ValueError:
            continue
        planned = dep if dep is not None else arr
        arrival = arr if arr is not None else dep
        status = item.get("actualFermataType")
        passed = status in (1, 2)
        stop_cancelled = status == 3
        if passed:
            is_last = dep_ms is None or item.get("tipoFermata") == "A"
            raw_sd = item.get("ritardoArrivo") if is_last else item.get("ritardoPartenza")
            if raw_sd is None:
                stop_delay = None
            else:
                stop_delay = _as_int(raw_sd)
                if stop_delay is None:
                    continue
                stop_delay = believable(stop_delay)
        else:
            stop_delay = delay
        stops[code] = Stop(
            code=code,
            planned=planned,
            delay=stop_delay,
            passed=passed,
            cancelled=stop_cancelled,
            track=_track(item),
            arrival=arrival,
        )

    return Train(
        number=number,
        delay=delay,
        cancelled=cancelled,
        stops=stops,
        seen_at=seen_at,
    )


def _stop_matches(data: Train | dict, station: str, planned: datetime) -> bool:
    train_obj = data if isinstance(data, Train) else _parse_train(data)
    matched = train_obj.stop(station, planned)
    if matched is None:
        return False
    return any(abs(t - planned) <= timedelta(minutes=30) for t in (matched.planned, matched.arrival) if t is not None)


class Trains:
    name = _SERVICE

    def __init__(
        self,
        get=web.get_json,
        get_text=web.get_text,
        now=lambda: datetime.now(ROME),
    ):
        self._get = get
        self._get_text = get_text
        self._now = now
        self._lock = threading.Lock()
        self._cache: dict[tuple, tuple[datetime, object]] = {}
        self._broken_until: datetime | None = None

    def _enter(self, key: tuple):
        with self._lock:
            now = self._now()
            if self._broken_until is not None and now < self._broken_until:
                raise Unavailable(_SERVICE)
            hit = self._cache.get(key)
            if hit is not None and now - hit[0] < _CACHE_TTL:
                return True, hit[1]
            return False, None

    def _succeed(self, key: tuple, value) -> None:
        with self._lock:
            now = self._now()
            self._broken_until = None
            self._cache = {k: v for k, v in self._cache.items() if now - v[0] < _CACHE_TTL} | {key: (now, value)}

    def _trip_breaker(self) -> None:
        with self._lock:
            self._broken_until = self._now() + _BREAKER_TTL

    def train(self, number: int, station: str, planned: datetime) -> Train | None:
        key = ("train", number, station, planned)
        hit, value = self._enter(key)
        if hit:
            return value  # type: ignore[return-value]

        try:
            text = self._get_text(f"{_BASE}cercaNumeroTrenoTrenoAutocomplete/{number}", _SERVICE)
            if not isinstance(text, str):
                raise Unavailable(_SERVICE)

            candidates: list[tuple[str, str, str]] = []
            for line in text.splitlines():
                if "|" not in line:
                    continue
                _, meta = line.rsplit("|", 1)
                parts = meta.strip().split("-")
                if len(parts) == 3 and all(parts):
                    candidates.append((parts[0], parts[1], parts[2]))

            if text.strip() and not candidates:
                raise Unavailable(_SERVICE)

            asked = self._now()
            result: Train | None = None
            failed = False
            for num_str, origin, day_ms in candidates:
                try:
                    data = self._get(f"{_BASE}andamentoTreno/{origin}/{num_str}/{day_ms}", _SERVICE)
                    parsed = _parse_train(data)
                except Unavailable:      # yesterday's run may be gone: today's is on another line
                    failed = True
                    continue
                if _stop_matches(parsed, station, planned):
                    result = parsed
                    break
        except Unavailable:
            self._trip_breaker()
            raise
        if result is None and failed:
            # It has nothing about this train, but it may about the others. Unless it kept us waiting
            if self._now() - asked > _SLOW:
                self._trip_breaker()
            raise Unavailable(_SERVICE)

        self._succeed(key, result)
        return result

    def board(self, station: str) -> list[Board]:
        key = ("board", station)
        hit, value = self._enter(key)
        if hit:
            return value  # type: ignore[return-value]

        try:
            when = urllib.parse.quote(_format_board_time(self._now()), safe="")
            data = self._get(f"{_BASE}partenze/{station}/{when}", _SERVICE)
            if not isinstance(data, list):
                raise Unavailable(_SERVICE)

            rows: list[Board] = []
            for item in data:
                if not isinstance(item, dict):
                    continue
                number = _as_int(item.get("numeroTreno"))
                if number is None:
                    continue
                try:
                    planned = _from_ms(item.get("orarioPartenza"))
                except ValueError:
                    continue
                if planned is None:
                    continue
                dest = item.get("destinazione")
                if dest is not None and not isinstance(dest, str):
                    continue
                started = not bool(item.get("nonPartito"))
                raw_delay = item.get("ritardo")
                if not started or raw_delay is None:
                    delay = None
                else:
                    delay = _as_int(raw_delay)
                    if delay is None:
                        continue
                    delay = believable(delay)
                rows.append(
                    Board(
                        number=number,
                        line_dest=(dest or "").strip(),
                        planned=planned,
                        delay=delay,
                        started=started,
                        track=_track(item),
                    )
                )
        except Unavailable:
            self._trip_breaker()
            raise

        self._succeed(key, rows)
        return rows

    def check(self, leg: Leg) -> dict | None:
        origin_code = station_code(leg.origin_id)
        if not origin_code or leg.train is None:
            return None

        info = self.train(leg.train, origin_code, leg.start)
        if info is None:
            if abs(leg.start - self._now()) <= timedelta(minutes=90):
                return {"unlisted": True}
            return None

        origin_stop = info.stop(origin_code, leg.start)
        dest_code = station_code(leg.dest_id)
        dest_stop = info.stop(dest_code, leg.end) if dest_code else None

        # Once it has left your stop, what counts is how late it is now.
        waiting = origin_stop is not None and not origin_stop.passed
        delay = origin_stop.delay if waiting else info.delay
        cancelled = bool(
            info.cancelled
            or (origin_stop is not None and origin_stop.cancelled)
            or (dest_stop is not None and dest_stop.cancelled)
        )
        out: dict = {
            "reading": Reading(self.name, delay=delay, cancelled=cancelled),
            "unlisted": False,
        }
        if origin_stop is not None and origin_stop.track:
            out["track"] = origin_stop.track
        return out
