from datetime import datetime, timedelta
import unittest
from zoneinfo import ZoneInfo

from quando_esco.hellobus import HelloBus
from quando_esco.model import Leg, Unavailable

ROME = ZoneInfo("Europe/Rome")

_SAMPLE_XML = (
    '<?xml version="1.0" encoding="utf-8"?>\n'
    '<string xmlns="https://hellobuswsweb.tper.it/web-services/hello-bus.asmx">'
    "TperHellobus: 20 DaSatellite 19:44 (Bus1651 CON PEDANA), 20 Previsto 19:48"
    "</string>"
)
_NONE_XML = (
    '<?xml version="1.0" encoding="utf-8"?>\n'
    "<string>TperHellobus: OGGI NESSUNA ALTRA CORSA DI 27 PER FERMATA 303</string>"
)


def _bus_leg(
    line: str = "20",
    origin_id: str = "it-Emilia-Romagna-TPER-Bologna_303",
    start: datetime | None = None,
    mode: str = "BUS",
) -> Leg:
    t0 = start or datetime(2026, 12, 24, 19, 40, tzinfo=ROME)
    return Leg(
        mode=mode,
        line=line,
        start=t0,
        end=t0 + timedelta(minutes=15),
        origin="Ugo Bassi",
        dest="Stazione Centrale",
        origin_id=origin_id,
    )


class TestHelloBus(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 12, 24, 19, 30, tzinfo=ROME)

    def test_parses_satellite_only_and_quotes_line(self) -> None:
        urls: list[str] = []
        hb = HelloBus(
            get_text=lambda url, svc, **k: urls.append(url) or _SAMPLE_XML,
            now=lambda: self.now,
        )
        res = hb.check(_bus_leg(line="20/A"))
        self.assertEqual(res, {"seen": ("19:44",)})
        self.assertEqual(len(urls), 1)
        self.assertIn("fermata=303&oraHHMM=&linea=20%2FA", urls[0])

    def test_no_satellite_empties_what_was_seen_before(self) -> None:
        hb = HelloBus(get_text=lambda *a, **k: _NONE_XML, now=lambda: self.now)
        self.assertEqual(hb.check(_bus_leg(line="27")), {"seen": ()})

        only_planned = "<string>TperHellobus: 20 Previsto 19:48, 20 Previsto 20:03</string>"
        hb2 = HelloBus(get_text=lambda *a, **k: only_planned, now=lambda: self.now)
        self.assertEqual(hb2.check(_bus_leg(line="20")), {"seen": ()})

    def test_multiple_satellite_times_and_xml_entities(self) -> None:
        xml = "<string>TperHellobus: 20 DaSatellite 19:44 (A &amp; B), 20 DaSatellite 19:58 (Bus2)</string>"
        hb = HelloBus(get_text=lambda *a, **k: xml, now=lambda: self.now)
        self.assertEqual(hb.check(_bus_leg()), {"seen": ("19:44", "19:58")})

    def test_skips_ineligible_legs_without_request(self) -> None:
        hb = HelloBus(
            get_text=lambda *a, **k: (_ for _ in ()).throw(AssertionError("should not request")),
            now=lambda: self.now,
        )
        self.assertIsNone(hb.check(_bus_leg(mode="TRAM")))
        self.assertIsNone(hb.check(_bus_leg(origin_id="it-Lombardia-ATM_303")))
        self.assertIsNone(hb.check(_bus_leg(origin_id="it-Emilia-Romagna-TPER-Bologna_abc")))
        self.assertIsNone(hb.check(_bus_leg(start=self.now + timedelta(minutes=61))))
        self.assertIsNone(hb.check(_bus_leg(start=self.now - timedelta(minutes=61))))

    def test_cache_30_seconds_per_stop_and_line(self) -> None:
        clock = [self.now]
        calls = 0

        def fake_get(url, svc, **k):
            nonlocal calls
            calls += 1
            return _SAMPLE_XML

        hb = HelloBus(get_text=fake_get, now=lambda: clock[0])
        self.assertEqual(hb.check(_bus_leg(line="20")), {"seen": ("19:44",)})
        clock[0] = self.now + timedelta(seconds=29)
        self.assertEqual(hb.check(_bus_leg(line="20")), {"seen": ("19:44",)})
        self.assertEqual(calls, 1)

        # Different line is not cached under line 20.
        hb.check(_bus_leg(line="21"))
        self.assertEqual(calls, 2)

        # After 30 s, line 20 refreshes.
        clock[0] = self.now + timedelta(seconds=31)
        hb.check(_bus_leg(line="20", start=clock[0] + timedelta(minutes=10)))
        self.assertEqual(calls, 3)

    def test_breaker_60_seconds_and_malformed_xml(self) -> None:
        clock = [self.now]
        calls = 0
        fail = True

        def fake_get(url, svc, **k):
            nonlocal calls
            calls += 1
            if fail:
                return "<html><body>Service Down</body></html>"
            return _SAMPLE_XML

        hb = HelloBus(get_text=fake_get, now=lambda: clock[0])
        with self.assertRaises(Unavailable):
            hb.check(_bus_leg(line="20"))
        self.assertEqual(calls, 1)

        # Within 60 s: fails immediately without a second HTTP request.
        clock[0] = self.now + timedelta(seconds=45)
        with self.assertRaises(Unavailable):
            hb.check(_bus_leg(line="27"))
        self.assertEqual(calls, 1)

        # After 60 s: tries again and recovers.
        fail = False
        clock[0] = self.now + timedelta(seconds=61)
        self.assertEqual(hb.check(_bus_leg(line="27", start=clock[0] + timedelta(minutes=5))), {"seen": ("19:44",)})
        self.assertEqual(calls, 2)


if __name__ == "__main__":
    unittest.main()
