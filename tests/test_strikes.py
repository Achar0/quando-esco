"""Strikes: what the Ministry writes, and when the bot speaks of it."""
import random
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

from quando_esco.model import Departure, Trip, Unavailable
from quando_esco.panel import Panel
from quando_esco.strikes import LOCAL, RAIL, Strikes, merge, parse
from quando_esco.trains import Board
from tests import test_app
from tests.helpers import ATM, CADORNA, FLORENCE, HONG_KONG, ISOLA, ROME, TRAINS, Clock, announced, at, listed, metro, strikes
from tests.test_daily import DailyBase
from tests.test_lessons import LessonsBase, lesson
from tests.test_watcher import Base as WatcherBase

PAGE = (Path(__file__).parent / "fixtures" / "scioperi.html").read_text(encoding="utf-8")
MILAN, GENOA = ("Lombardia", "Milano"), ("Liguria", "Genova")


def day(text):
    d, m = map(int, text.split("/"))
    return date(2027 if m < 6 else 2026, m, d)


def when(text):
    """"27/12 21.00"."""
    d, clock = text.split()
    hour, minute = map(int, clock.split("."))
    return datetime.combine(day(d), datetime.min.time(), ROME) + timedelta(hours=hour, minutes=minute)


class ListTest(unittest.TestCase):
    """The page of the Ministry, as it was on 25 December 2026."""

    def setUp(self):
        self.clock, self.asked = Clock(datetime(2026, 12, 25, 4, tzinfo=ROME)), []

    def read(self, *pages):
        pages = list(pages)

        def get_text(url, service):
            self.asked.append(url)
            answer = pages.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer
        return Strikes(self.clock, get_text)

    def test_only_what_stops_trains_and_buses(self):
        found = self.read(PAGE)
        self.assertEqual(found.read(), 11)                  # rows: also goods, planes, a strike that was called off
        self.assertEqual([(s.kinds, s.first, s.who) for s in found.coming()], [
            ((LOCAL,), day("8/1"), "Gest Servizio Tranvia di Firenze"), ((LOCAL,), day("8/1"), "AMT di Genova"),
            ((LOCAL,), day("15/1"), "ANM di Napoli"), ((RAIL,), day("19/1"), ""),
            ((RAIL,), day("22/1"), "RFI Settore Circolazione e Settore Uffici"),
            ((LOCAL,), day("2/2"), ""), ((RAIL,), day("1/2"), ""), ((LOCAL, RAIL), day("12/2"), "EAV di Napoli")])

    def test_asks_from_a_few_days_ago_because_a_strike_may_last_more_than_one(self):
        self.read(PAGE).read()
        [url] = self.asked
        self.assertIn("dataInizio=2026-12-22&dataFine=2027-02-23&stato=all", url)

    def test_goes_on_only_after_a_full_page(self):
        full = listed(*[ATM] * 100)
        found = self.read(full, full, listed(ATM))
        found.read()
        self.assertEqual([url[-6:] for url in self.asked], ["page=1", "page=2", "page=3"])

    def test_a_page_without_rows_is_no_answer(self):
        """There is always something planned: without rows the page has changed, and "no strikes" would be a lie."""
        with self.assertRaises(Unavailable):
            self.read("<html>Manutenzione</html>").read()

    def test_a_list_of_yesterday_says_nothing(self):
        found = self.read(PAGE, Unavailable("Ministero dei Trasporti"))
        found.read()
        self.clock.t += timedelta(hours=23)
        with self.assertRaises(Unavailable):
            found.read()
        self.assertEqual(len(found.coming()), 8)            # the one read before is still good
        self.clock.t += timedelta(hours=1)
        self.assertEqual(found.coming(), [])
        self.assertFalse(found.fresh())

    def test_when_to_read_it_again(self):
        found = self.read(PAGE, Unavailable("Ministero dei Trasporti"))
        self.assertTrue(found.due())
        found.read()
        self.clock.t += timedelta(hours=5, minutes=59)
        self.assertFalse(found.due())
        self.clock.t += timedelta(minutes=1)
        self.assertTrue(found.due())
        with self.assertRaises(Unavailable):
            found.read()
        self.assertFalse(found.due())                       # not every minute: the site may be in trouble
        self.clock.t += timedelta(minutes=30)
        self.assertTrue(found.due())

    def test_a_damaged_page_is_read_as_far_as_possible(self):
        dice, read = random.Random(25), 0
        for _ in range(600):
            text = list(PAGE)
            for _ in range(dice.randrange(1, 60)):
                i = dice.randrange(len(text))
                text[i] = dice.choice(["", "9", "/", '"', "<", "A", ".", " ", "\x00", "’", "99/99"])
            found = self.read("".join(text))
            try:
                found.read()
                read += len(merge(found.coming()))
            except Unavailable:
                pass
        self.assertGreater(read, 1000)

    def test_yesterday_is_over(self):
        found = strikes(Clock(at(9, 0, 29)), ATM, TRAINS, announced("PERSONALE SOC. ATM DI MILANO", first=29))
        self.assertEqual([s.first.day for s in found.coming()], [29])


class RowTest(unittest.TestCase):
    """Real announcements, with everything that people write by hand."""

    def one(self, who, hours="24 ORE", *days, **more):
        [s] = parse(announced(who, hours, *days, **more))
        return s

    def hours(self, text, *days):
        s = self.one("PERSONALE SOC. ATM DI MILANO", text, *(days or (28,)))
        return s.total, [(a, b) for a, b in s.spans], s.text

    def test_simple_hours(self):
        for text, total, spans in (
                ("4 ORE: DALLE 8.45 ALLE 12.45", 4, ["28/12 8.45", "28/12 12.45"]),
                ("4 ORE: DALLE 18.00 ALLE ORE 22.00", 4, ["28/12 18.00", "28/12 22.00"]),
                ("6 ORE 15': DALLE 8.45 ALLE 15.00", 6, ["28/12 8.45", "28/12 15.00"]),
                ("3 ORE E 59 MIN.: DALLE 9.00 ALLE 12.59", 3, ["28/12 9.00", "28/12 12.59"]),
                ("24 ORE: DALLE 00.00 ALLE 24.00", 24, ["28/12 0.00", "29/12 0.00"]),
                ("8 ORE: DALLE 22.00 ALLE 6.00", 8, ["28/12 22.00", "29/12 6.00"]),
                ("DALLE 9.00 ALLE 17,00", 8, ["28/12 9.00", "28/12 17.00"])):
            with self.subTest(text=text):
                self.assertEqual(self.hours(text), (total, [tuple(map(when, spans))], ""))

    def test_from_the_evening_before(self):
        s = self.one("PERSONALE SOC. TRENORD", "24 ORE: DALLE 21.00 DEL 27/12 ALLE 20.59 DELL' 28/12", sector="Ferroviario")
        self.assertEqual((s.first, s.last), (day("27/12"), day("28/12")))
        self.assertEqual(s.spans, ((when("27/12 21.00"), when("28/12 20.59")),))

    def test_over_the_end_of_the_year(self):
        s = self.one("PERSONALE SOC. TRENORD", "23 ORE: DALLE 3.00 DEL 31/12 ALLE 2.00 DEL 1/1", 31, sector="Ferroviario", fine="01/01/2027")
        self.assertEqual(s.spans, ((when("31/12 3.00"), when("1/1 2.00")),))

    def test_two_times_and_the_last_run(self):
        self.assertEqual(self.hours("4 ORE: 9.30-11.30 E 17.00-19.00")[1],
                         [(when("28/12 9.30"), when("28/12 11.30")), (when("28/12 17.00"), when("28/12 19.00"))])
        self.assertEqual(self.hours("4 ORE: DALLE 20.00 A FINE SERVIZIO")[1], [(when("28/12 20.00"), None)])

    def test_hours_that_are_not_said(self):
        for text, total in (("24 ORE", 24), ("24 ORE: VARIE MODALITA'", 24), ("4 ORE CON MODALITA' TERRITORIALI", 4), ("INTERA GIORNATA", 24),
                            ("INTERA GIORNATA LAVORATIVA DEL 28/12 DA INIZIO A FINE SERVIZIO", 24), ("USB", 0), ("", 0)):
            with self.subTest(text=text):
                self.assertEqual(self.hours(text), (total, [], ""))

    def test_what_is_not_simple_stays_as_it_was_written(self):
        """Which hours are of the metro and which of Monza's buses? The reader can tell, the bot can't."""
        self.assertEqual(self.hours("4 ORE: ATM E NET TREZZO 8.45 - 12.45, NET MONZA 14.50 - 18.50"),
                         (4, [], "4 ore: ATM e NET Trezzo 8.45 - 12.45, NET Monza 14.50 - 18.50"))
        self.assertEqual(self.hours("PRIME 4 ORE DI OGNI TURNO"), (4, [], "prime 4 ore di ogni turno"))

    def test_names(self):
        for text, name in (("PERSONALE SOCC. GRUPPO ATM DI MILANO", "ATM di Milano"), ("PERSONALE SOC ATC DI LA SPEZIA", "ATC di La Spezia"),
                           ("PERSONALE SOC. AUTOGUIDOVIE PROVINCE DI MILANO, PAVIA, LODI", "Autoguidovie"),
                           ("OPERATORI DI ESERCIZIO SOC. CSP DI CIVITAVECCHIA (RM)", "CSP di Civitavecchia (RM)"),
                           ("PERSONALE DELLE AZIENDE DI TRASPORTO PUBBLICO LOCALE", ""), ("PERSONALE ADDETTO AL TRASPORTO PUBBLICO LOCALE", "")):
            self.assertEqual(self.one(text).who, name)
        for text, name in (("PERSONALE DI MACCHINA E DI BORDO DEL GRUPPO FERROVIE DELLO STATO ITALIANE", "Trenitalia, gruppo FS"),
                           ("PERSONALE SOC. TRENORD", "Trenord"), ("PERSONALE DELLE IMPRESE FERROVIARIE", ""),
                           ("PERSONALE AZIENDE DELLA SOCIETÀ DEL GRUPPO FSI E TUTTE LE IMPRESE FERROVIARIE PRIVATE", "")):
            self.assertEqual(self.one(text, sector="Ferroviario").who, name)
        self.assertLessEqual(len(self.one("PERSONALE SOC. " + "AUTOLINEE INVENTATE, " * 9).who), 61)

    def test_strikes_that_stop_nothing(self):
        for who in ("PERSONALE SOC. RFI IMPIANTI MANUTENZIONE INFRASTRUTTURE", "PERSONALE SOC. MERCITALIA SHUNTING & TERMINAL",
                    "PERSONALE SOC. ITALO NTV", "PERSONALE SOC. TRENITALIA ADDETTO A VENDITA E ASSISTENZA"):
            self.assertEqual(parse(announced(who, sector="Ferroviario")), [], who)
        self.assertEqual(parse(announced("PERSONALE SOC. PINCO IN APPALTO PRESSO ATM DI MILANO")), [])
        self.assertEqual(parse(announced("PERSONALE SOC. ENAV", sector="Aereo")), [])
        self.assertEqual(parse(ATM | {"stato": "Revocato (include le azioni di revoca, sospensione e differimento)"}), [])
        self.assertEqual(parse(announced("PERSONALE SOC. TRENORD", "0 ORE", sector="Ferroviario")), [])

    def general(self, hours, note="", who="SCIOPERO GENERALE CATEGORIE PUBBLICHE E PRIVATE"):
        found = parse(announced(who, hours, sector="Generale", region=" Italia", province="Tutte", note=note, rilevanza="Nazionale"))
        return {kind: s for s in found for kind in s.kinds}

    def test_a_strike_of_everybody_has_hours_for_each_sector(self):
        found = self.general("INTERA GIORNATA - AEREO: DALLE 00.00 ALLE 23.59; FERROVIARIO: DALLE 21.00 DEL 27/12 ALLE 20.59 DEL 28/12; "
                             "TPL, MARITTIMO: 4 ORE VARIE MODALITA'; TAXI: DALLE 00.00 ALLE 23.59")
        self.assertEqual(found[RAIL].spans, ((when("27/12 21.00"), when("28/12 20.59")),))
        self.assertEqual((found[LOCAL].total, found[LOCAL].spans, found[LOCAL].who), (4, (), ""))
        found = self.general("INTERA GIORNATA - FERROVIARIO E AUTOSTRADE: 0 ORE")
        self.assertEqual((list(found), found[LOCAL].total), ([LOCAL], 24))

    def test_everybody_but_transport(self):
        for note in ("ESCLUSO INTERO SETTORE TRASPORTI", "ESCLUSO SERVIZIO TRASPORTO PASSEGGERI",
                     "CON ESCLUSIONE DELLE AZIENDE DI TRASPORTO PUBBLICO - ADESIONE OOSS SI-COBAS"):
            self.assertEqual(self.general("INTERA GIORNATA", note), {}, note)
        self.assertEqual(list(self.general("INTERA GIORNATA", "ESCLUSI SETTORI TRASPORTO AEREO, FERROVIARIO, MARITTIMO")), [LOCAL])
        self.assertEqual(len(self.general("24 ORE", "ESCLUSE AZIENDE TPL INTERESSATE DA SCIOPERI PRECEDENTEMENTE PROCLAMATI")), 2)

    def test_who_works_as_usual(self):
        found = self.general("INTERA GIORNATA", "ADESIONE FISI - ESCLUSO PERSONALE SOCC. TRENORD E FNM ED ALTRE CATEGORIE")
        self.assertEqual(found[RAIL].but, "Trenord e FNM")

    def test_each_sector_on_its_own_day(self):
        found = parse(announced("PERSONALE AZIENDE ATTIVITA' FERROVIARIE, TRASPORTO PUBBLICO LOCALE, MARITTIMO ED AEREO",
                                "28/12 FERROVIARIO 8 ORE: DALLE 9.00 ALLE 17.00 - 29/12 TPL E MARITTIMO 4 ORE CON MODALITA' TERRITORIALI",
                                sector="Plurisettoriale", region=" Italia", province="Tutte"))
        self.assertEqual({s.kinds: (s.first.day, s.last.day, s.total) for s in found}, {(LOCAL,): (29, 29, 4), (RAIL,): (28, 28, 8)})

    def test_a_row_written_badly_is_skipped(self):
        for row in ({}, ATM | {"inizio": "domani"}, ATM | {"modalita": "DALLE 9.00 DEL 45/19 ALLE 12.00"}, ATM | {"inizio": "01/01/0001"}):
            self.assertIsInstance(parse(row), list)
        found = strikes(Clock(at(9)), ATM | {"inizio": "domani"}, ATM)
        self.assertEqual(len(found.coming()), 1)


class NearTest(unittest.TestCase):
    def near(self, area, **row):
        [s] = parse(announced(**{"who": "PERSONALE SOC. ATM DI MILANO"} | row))
        return s.near(*area)

    def test_buses_have_a_province_and_trains_a_region(self):
        self.assertTrue(self.near(MILAN))
        self.assertFalse(self.near(("Lombardia", "Bergamo")))
        self.assertFalse(self.near(GENOA))
        self.assertTrue(self.near(("Lombardia", "Bergamo"), who="PERSONALE SOC. TRENORD", sector="Ferroviario"))
        self.assertFalse(self.near(GENOA, who="PERSONALE SOC. TRENORD", sector="Ferroviario"))

    def test_the_same_province_with_another_name(self):
        for theirs, mine in (("Monza e Brianza", "Monza e della Brianza"), ("Roma", "Roma Capitale"), ("Trento", "Provincia di Trento"),
                             ("Aosta", "Città metropolitana di Aosta"), ("L'Aquila", "L’Aquila")):
            self.assertTrue(self.near(("Lombardia", mine), province=theirs), mine)

    def test_the_whole_country_is_not_the_world(self):
        self.assertTrue(self.near(GENOA, region=" Italia", province="Tutte", rilevanza="Nazionale"))
        self.assertFalse(self.near(("", ""), region=" Italia", province="Tutte", rilevanza="Nazionale"))

    def test_some_regions_filed_under_italy(self):
        row = {"who": "PERSONALE SOC. BUSITALIA UNITA' PRODUTTIVE VENETO, UMBRIA E CAMPANIA", "region": " Italia", "province": "Tutte",
               "rilevanza": "Interregionale"}
        self.assertTrue(self.near(("Veneto", "Padova"), **row))
        self.assertFalse(self.near(MILAN, **row))


class MergeTest(unittest.TestCase):
    def merged(self, *rows):
        return merge([s for row in rows for s in parse(row)])

    def test_every_union_announces_the_same_strike(self):
        [s] = self.merged(ATM, ATM | {"categoria": "PERSONALE SOC. ATM DI MILANO", "modalita": "4 ORE"}, ATM)
        self.assertEqual((s.who, s.total), ("ATM di Milano", 24))

    def test_the_trains_of_everybody_and_of_one_company(self):
        own = announced("PERSONALE SOC. TRENORD", "8 ORE: DALLE 9.00 ALLE 17.00", sector="Ferroviario")
        [s] = self.merged(own, TRAINS)
        self.assertEqual((s.who, s.total), ("", 24))

    def test_a_company_left_out_strikes_on_its_own(self):
        others = announced("PERSONALE DELLE IMPRESE FERROVIARIE", "24 ORE", sector="Ferroviario", note="ESCLUSO PERSONALE SOC. TRENORD")
        own = announced("PERSONALE SOC. TRENORD", "8 ORE: DALLE 9.00 ALLE 17.00", sector="Ferroviario")
        self.assertEqual([(s.who, s.but) for s in self.merged(others, own)], [("", "Trenord"), ("Trenord", "")])

    def test_a_company_that_strikes_for_longer_than_the_others(self):
        others = ATM | {"categoria": "PERSONALE DELLE AZIENDE DI TRASPORTO PUBBLICO LOCALE", "modalita": "4 ORE CON MODALITA' TERRITORIALI"}
        self.assertEqual([(s.who, s.total) for s in self.merged(others, ATM)], [("", 4), ("ATM di Milano", 24)])

    def test_different_hours_of_the_same_company(self):
        morning, evening = (ATM | {"modalita": f"4 ORE: DALLE {x}"} for x in ("8.45 ALLE 12.45", "18.00 ALLE 22.00"))
        [s] = self.merged(evening, morning, morning)
        self.assertEqual([(a.hour, b.hour) for a, b in s.spans], [(8, 12), (18, 22)])

    def test_buses_and_trains_stay_apart(self):
        self.assertEqual(len(self.merged(ATM, TRAINS)), 2)
        self.assertEqual(len(self.merged(ATM, ATM | {"inizio": "30/12/2026", "fine": "30/12/2026"})), 2)


class ChatTest(test_app.Base):
    """It's 19:30 on the 24th. The trip: metro at 20:02, train at 20:13."""

    def strikes(self, *rows):
        self.app.strikes = strikes(self.clock, *rows)

    def trip(self):
        return self.ask("Isola alle 20:40").text

    def test_in_the_answer_about_a_trip(self):
        self.strikes(ATM | {"inizio": "24/12/2026", "fine": "24/12/2026"})
        self.assertIn("🪧 <b>Sciopero di metro, tram e bus</b> (ATM di Milano): tutto il giorno. "
                      "ATM garantisce il servizio fino alle 8:45 e dalle 15 alle 18.", self.trip())
        self.strikes(announced("PERSONALE SOC. TRENORD", "23 ORE: DALLE 3.00 DEL 24/12 ALLE 2.00 DEL 25/12", 24, 25, "Ferroviario"))
        self.assertIn("🪧 <b>Sciopero dei treni</b> (Trenord): dalle 03:00 di gio 24/12 alle 02:00 di ven 25/12. Garantiti i treni", self.trip())

    def test_not_on_another_day_in_another_place_or_with_another_transport(self):
        train = {"first": 24, "sector": "Ferroviario"}
        for row in (ATM, announced("PERSONALE SOC. TPER", first=24, region="Emilia-Romagna", province="Bologna"),
                    announced("PERSONALE SOC. TRENORD", "4 ORE: DALLE 9.00 ALLE 13.00", **train)):
            self.strikes(row)
            self.assertNotIn("🪧", self.trip())
        self.strikes(announced("PERSONALE SOC. TRENORD", "8 ORE: DALLE 9.00 ALLE 19.00", **train))
        self.assertIn("🪧", self.trip())                    # just over: the trains aren't back in place yet
        self.routes.trips = [Trip((metro(at(20, 0), at(20, 20)),))]
        self.assertNotIn("🪧", self.trip())

    def test_the_province_is_asked_once_and_only_when_it_matters(self):
        areas = lambda: [a for a in self.routes.asked if a[0] == "area_at"]
        self.strikes(ATM)
        self.trip()
        self.assertEqual(areas(), [])
        self.strikes(ATM | {"inizio": "24/12/2026", "fine": "24/12/2026"})
        self.trip()
        self.trip()
        self.assertEqual(areas(), [("area_at", 45.46, 9.19)])        # one square kilometre: not the front door

    def test_never_in_the_way_of_an_answer(self):
        self.strikes(ATM | {"inizio": "24/12/2026", "fine": "24/12/2026"})

        def down(lat, lon):
            raise Unavailable("Transitous")
        self.routes.area_at = down
        self.assertIn("Esci alle", self.trip())
        self.app.strikes.known, self.app.strikes.read_at = (), None      # never read
        self.assertIn("Esci alle", self.trip())

    def test_the_command(self):
        self.strikes(ATM, TRAINS, announced("PERSONALE SOC. AMT DI GENOVA", region="Liguria", province="Genova"))
        text = self.ask("/scioperi").text
        self.assertEqual(text.split("\n"), [
            "🪧 <b>Scioperi in arrivo</b> vicino a Milano", "",
            "<b>dom 27/12 – lun 28/12</b> · treni", "dalle 21:00 di dom 27/12 alle 20:59 di lun 28/12", "",
            "<b>lun 28/12</b> · metro, tram e bus, ATM di Milano", "tutto il giorno", "",
            "Garantiti i treni dei pendolari: 6–9 e 18–21, nei giorni feriali.", "ATM garantisce il servizio fino alle 8:45 e dalle 15 alle 18.", "",
            "<i>Dal Ministero dei Trasporti, letto alle 19:30. Uno sciopero può ancora essere revocato.</i>"])

    def test_asked_in_other_words(self):
        self.strikes(ATM)
        for text in ("scioperi", "c'è sciopero domani?", "Sciopero ATM", "/strikes", "any strikes tomorrow?"):
            self.assertIn("ATM di Milano", self.ask(text).text)
        self.app.tap("lang:en")
        self.assertIn("<b>Strikes ahead</b> near Milano", self.ask("strike").text)

    def test_no_strikes(self):
        self.strikes(announced("PERSONALE SOC. AMT DI GENOVA", region="Liguria", province="Genova"))
        self.assertIn("👍 Nessuno sciopero dei mezzi in arrivo vicino a Milano.", self.ask("/scioperi").text)

    def test_a_long_list_is_cut(self):
        self.strikes(*(ATM | {"inizio": f"{d}/12/2026", "fine": f"{d}/12/2026"} for d in range(20, 32)))
        text = self.ask("/scioperi").text
        self.assertEqual(text.count("ATM di Milano"), 8)
        self.assertNotIn("20/12", text)                     # 24 to 31: eight days
        self.strikes(*(announced(f"PERSONALE SOC. AUTOLINEE NUMERO {n}") for n in range(10)))
        self.assertIn("… e altri 2", self.ask("/scioperi").text)

    def test_in_another_city(self):
        self.strikes(ATM, announced("PERSONALE SOC. GEST DI FIRENZE", region="Toscana", province="Firenze"))
        self.app.move(FLORENCE)
        self.routes.area = ("Toscana", "Firenze")
        text = self.ask("/scioperi").text
        self.assertIn("Gest di Firenze", text)
        self.assertNotIn("ATM", text)
        self.app.move(HONG_KONG)
        self.routes.area = ("", "")
        self.assertIn("solo in Italia", self.ask("/scioperi").text)

    def test_the_list_is_read_now_if_there_is_none(self):
        pages = [Unavailable("Ministero dei Trasporti"), listed(ATM)]

        def get_text(url, service):
            page = pages.pop(0)
            if isinstance(page, Exception):
                raise page
            return page
        self.app.strikes = Strikes(self.clock, get_text)
        reply = self.ask("/scioperi")
        self.assertIn("Ministero dei Trasporti non risponde", reply.text)
        self.assertIn("ATM di Milano", self.press(reply, "🔄 Riprova").text)

    def test_names_are_not_code(self):
        self.strikes(announced("PERSONALE SOC. PINCO <U> & PALLINO", "PRIME 2 ORE <DI> OGNI TURNO", 24))
        for text in (self.trip(), self.ask("/scioperi").text):
            self.assertIn("Pinco &lt;U&gt; &amp; Pallino", text)
            self.assertIn("&lt;di&gt;", text)


class DayTest(DailyBase):
    """Monday 28 December: a lesson from 11:15 to 13:15. Metro and train, there and back."""

    def setUp(self):
        super().setUp()
        self.app.strikes = strikes(self.clock, ATM, TRAINS)

    def test_the_evening_before_and_before_leaving(self):
        self.run_until(at(20, 31, 27))
        [reply] = self.said
        self.assertIn("🪧 <b>Sciopero dei treni</b>: dalle 21:00 di dom 27/12 alle 20:59 di lun 28/12.", reply.text)
        self.assertIn("🪧 <b>Sciopero di metro, tram e bus</b> (ATM di Milano): tutto il giorno.", reply.text)
        self.app.strikes.read()
        self.run_until(at(10, 21, 28))
        self.assertIn("Tra 10 minuti esci", self.said[-1].text)
        self.assertEqual(self.said[-1].text.count("🪧"), 2)

    def test_no_more_messages_than_without_strikes(self):
        self.run_until(at(16, 0, 28))
        with_strikes = len(self.said)
        self.setUp()
        self.app.strikes = None
        self.run_until(at(16, 0, 28))
        self.assertEqual(with_strikes, len(self.said))

    def test_a_day_without_a_way_there_still_says_it(self):
        self.routes.plan = lambda *a, **k: []
        self.run_until(at(20, 31, 27))
        self.assertIn("🪧", self.said[0].text)

    def test_on_the_file_for_the_display(self):
        self.app.strikes = strikes(self.clock, ATM)
        panel = Panel(self.app, "/nowhere")
        self.run_until(at(20, 31, 27))
        self.assertEqual(panel.next()["strike"], "ATM di Milano")
        self.app.strikes = strikes(self.clock, TRAINS)
        self.assertEqual(panel.next()["strike"], "treni")
        self.app.strikes = strikes(self.clock, ATM, TRAINS)
        self.assertEqual(panel.next()["strike"], "treni, ATM di Milano")
        self.app.strikes = None
        self.assertEqual(panel.next()["strike"], "")


class WeekTest(LessonsBase):
    def test_a_mark_on_the_days_with_a_strike(self):
        self.known(_3=ISOLA)
        self.take(lesson(), lesson(day=29))
        self.app.strikes = strikes(self.clock, ATM)
        text = self.ask("/settimana").text
        self.assertEqual(text.count("🪧"), 1)
        before, after = text.split("🪧 sciopero: ATM di Milano")
        self.assertIn("lun 28/12", before)
        self.assertIn("mar 29/12", after)

    def test_nothing_for_a_building_nobody_knows(self):
        self.take(lesson())
        self.app.strikes = strikes(self.clock, ATM)
        self.assertNotIn("🪧", self.ask("/settimana").text)


class ReadingTest(WatcherBase):
    """Read in the background, every six hours."""

    def setUp(self):
        super().setUp()
        self.asked, self.answer = [], listed(ATM)
        self.routes.soon = [Departure("S3", "SUBURBAN", "Saronno", at(18, 30), CADORNA, 883)]
        self.trains.boards = {"S01066": [Board(883, "SARONNO", at(18, 30), 0, True)]}

        def get_text(url, service):
            self.asked.append(self.clock.t)
            if isinstance(self.answer, Exception):
                raise self.answer
            return self.answer
        self.app.strikes = Strikes(self.clock, get_text)

    def test_four_times_a_day(self):
        self.run_until(at(17, 0, 25), 5)
        self.assertEqual(len(self.asked), 4)
        self.assertEqual(self.said, [])

    def test_silent_for_two_days_is_told_and_the_rest_goes_on(self):
        self.answer = Unavailable("Ministero dei Trasporti")
        self.run_until(at(12, 0, 26), 10)
        self.assertEqual(self.said, [])
        self.assertLess(len(self.asked), 90)
        self.run_until(at(20, 0, 26), 10)
        self.assertEqual(len(self.said), 1)
        self.assertIn("Ministero dei Trasporti</b> non risponde da due giorni: non so più se ci sono scioperi", self.said[0].text)
        self.answer = listed(ATM)
        self.run_until(at(20, 40, 26), 10)
        self.assertIn("risponde di nuovo", self.said[1].text)
