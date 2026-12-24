from dataclasses import dataclass
from datetime import datetime, timedelta
import urllib.parse

from quando_esco import web
from quando_esco.model import ROME, Unavailable

_BASE = "http://www.viaggiatreno.it/infomobilita/resteasy/viaggiatreno/"
_SERVICE = "ViaggiaTreno"
_CACHE_TTL = timedelta(seconds=60)
_DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_MONTHS = ("", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


@dataclass(frozen=True)
class Stop:
    code: str
    planned: datetime | None
    delay: int | None
    passed: bool
    cancelled: bool


@dataclass(frozen=True)
class Train:
    number: int
    delay: int | None
    cancelled: bool
    stops: dict[str, Stop]
    seen_at: datetime | None


@dataclass(frozen=True)
class Board:
    number: int
    line_dest: str
    planned: datetime
    delay: int | None
    started: bool


def _from_ms(ms: int | None) -> datetime | None:
    if ms is None:
        return None
    return datetime.fromtimestamp(ms / 1000, tz=ROME)


def _format_board_time(dt: datetime) -> str:
    # Always use English weekday/month names regardless of the system locale.
    dt_rome = dt.astimezone(ROME)
    day = _DAYS[dt_rome.weekday()]
    month = _MONTHS[dt_rome.month]
    offset = dt_rome.strftime("%z")
    return f"{day} {month} {dt_rome.day:02d} {dt_rome.year} {dt_rome:%H:%M:%S} GMT{offset}"


def _parse_train(data: dict) -> Train:
    seen_raw = data.get("oraUltimoRilevamento")
    seen_at = _from_ms(seen_raw) if seen_raw else None
    # A train never detected by the network has unknown delay, never 0.
    delay = None if seen_at is None else data.get("ritardo")
    cancelled = data.get("tipoTreno") == "ST" or data.get("provvedimento") == 1

    stops: dict[str, Stop] = {}
    for item in data.get("fermate") or []:
        code = item.get("id") or ""
        if not code:
            continue
        dep_ms = item.get("partenza_teorica")
        arr_ms = item.get("arrivo_teorico")
        planned = _from_ms(dep_ms if dep_ms is not None else arr_ms)
        status = item.get("actualFermataType")
        passed = status in (1, 2)
        stop_cancelled = status == 3
        if passed:
            is_last = dep_ms is None or item.get("tipoFermata") == "A"
            stop_delay = item.get("ritardoArrivo") if is_last else item.get("ritardoPartenza")
        else:
            stop_delay = delay
        stops[code] = Stop(
            code=code,
            planned=planned,
            delay=stop_delay,
            passed=passed,
            cancelled=stop_cancelled,
        )

    return Train(
        number=int(data["numeroTreno"]),
        delay=delay,
        cancelled=cancelled,
        stops=stops,
        seen_at=seen_at,
    )


def _stop_matches(data: dict, station: str, planned: datetime) -> bool:
    for item in data.get("fermate") or []:
        if item.get("id") != station:
            continue
        for key in ("partenza_teorica", "arrivo_teorico"):
            t = _from_ms(item.get(key))
            if t is not None and abs(t - planned) <= timedelta(minutes=30):
                return True
    return False


class Trains:
    def __init__(
        self,
        get=web.get_json,
        get_text=web.get_text,
        now=lambda: datetime.now(ROME),
    ):
        self._get = get
        self._get_text = get_text
        self._now = now
        self._cache: dict[tuple, tuple[datetime, object]] = {}

    def _cached(self, key: tuple):
        hit = self._cache.get(key)
        if hit is not None and self._now() - hit[0] < _CACHE_TTL:
            return True, hit[1]
        return False, None

    def _store(self, key: tuple, value) -> None:
        now = self._now()
        self._cache = {k: v for k, v in self._cache.items() if now - v[0] < _CACHE_TTL} | {key: (now, value)}

    def train(self, number: int, station: str, planned: datetime) -> Train | None:
        key = ("train", number, station, planned)
        hit, value = self._cached(key)
        if hit:
            return value  # type: ignore[return-value]

        text = self._get_text(f"{_BASE}cercaNumeroTrenoTrenoAutocomplete/{number}", _SERVICE)
        result: Train | None = None
        failed = False
        for line in text.splitlines():
            if "|" not in line:
                continue
            _, meta = line.rsplit("|", 1)
            parts = meta.strip().split("-")
            if len(parts) != 3:
                continue
            num_str, origin, day_ms = parts
            try:
                data = self._get(f"{_BASE}andamentoTreno/{origin}/{num_str}/{day_ms}", _SERVICE)
            except Unavailable:      # yesterday's run may be gone: today's is on another line
                failed = True
                continue
            if isinstance(data, dict) and _stop_matches(data, station, planned):
                result = _parse_train(data)
                break
        if result is None and failed:
            raise Unavailable(_SERVICE)

        self._store(key, result)
        return result

    def board(self, station: str) -> list[Board]:
        key = ("board", station)
        hit, value = self._cached(key)
        if hit:
            return value  # type: ignore[return-value]

        when = urllib.parse.quote(_format_board_time(self._now()), safe="")
        data = self._get(f"{_BASE}partenze/{station}/{when}", _SERVICE)
        rows: list[Board] = []
        for item in data or []:
            started = not bool(item.get("nonPartito"))
            raw_delay = item.get("ritardo")
            delay = None if (not started or raw_delay is None) else int(raw_delay)
            planned = _from_ms(item.get("orarioPartenza"))
            if planned is None:
                continue
            rows.append(
                Board(
                    number=int(item["numeroTreno"]),
                    line_dest=(item.get("destinazione") or "").strip(),
                    planned=planned,
                    delay=delay,
                    started=started,
                )
            )
        self._store(key, rows)
        return rows
