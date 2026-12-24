from datetime import datetime, timedelta
import html
import re
import threading
import urllib.parse

from quando_esco import web
from quando_esco.model import ROME, Departure, Leg, Unavailable

_URL = "https://hellobuswsweb.tper.it/web-services/hello-bus.asmx/QueryHellobus"
_STOP_RE = re.compile(r"^it-Emilia-Romagna-TPER-Bologna_(\d+)$")
_STRING_RE = re.compile(r"<string\b[^>]*>(.*?)</string>", re.DOTALL)
_SAT_RE = re.compile(r"\bDaSatellite\s+(\d{1,2}:\d{2})\b")
_CACHE_TTL = timedelta(seconds=30)
_BREAKER_TTL = timedelta(seconds=60)


class HelloBus:
    name = "HelloBus"

    def __init__(
        self,
        get_text=web.get_text,
        now=lambda: datetime.now(ROME),
    ):
        self._get_text = get_text
        self._now = now
        self._lock = threading.Lock()
        self._cache: dict[tuple[str, str], tuple[datetime, dict]] = {}
        self._broken_until: datetime | None = None

    def covers(self, d: Departure) -> bool:
        return d.mode == "BUS" and bool(_STOP_RE.fullmatch(d.stop_id))

    def check(self, leg: Leg) -> dict | None:
        if leg.mode != "BUS" or not leg.line:
            return None
        match = _STOP_RE.fullmatch(leg.origin_id)
        if not match:
            return None
        if abs(leg.start - self._now()) > timedelta(minutes=60):
            return None

        stop = match.group(1)
        key = (stop, leg.line)
        with self._lock:
            now = self._now()
            if self._broken_until is not None and now < self._broken_until:
                raise Unavailable(self.name)
            hit = self._cache.get(key)
            if hit is not None and now - hit[0] < _CACHE_TTL:
                return hit[1]

        quoted_line = urllib.parse.quote(leg.line, safe="")
        url = f"{_URL}?fermata={stop}&oraHHMM=&linea={quoted_line}"
        try:
            raw = self._get_text(url, self.name)
            if not isinstance(raw, str):
                raise Unavailable(self.name)
            xml_match = _STRING_RE.search(raw)
            if xml_match is None:
                raise Unavailable(self.name)
        except Unavailable:
            with self._lock:
                self._broken_until = self._now() + _BREAKER_TTL
            raise

        body = html.unescape(xml_match.group(1))
        times = tuple(dict.fromkeys(_SAT_RE.findall(body)))
        result = {"seen": times}      # empty when none is seen any more: the old ones have to go

        with self._lock:
            now = self._now()
            self._broken_until = None
            self._cache = {k: v for k, v in self._cache.items() if now - v[0] < _CACHE_TTL} | {key: (now, result)}
        return result
