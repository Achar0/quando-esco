"""Strikes of public transport in Italy, from the Ministry of Transport's list.

Its feed only has the twenty oldest announcements. The page has them all, with every field in an attribute of the row.
They are written by hand: what isn't understood is shown as it was written, never guessed."""
import html
import re
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta

from . import web
from .model import ROME, Unavailable
from .tools import plain

URL = "https://scioperi.mit.gov.it/scioperi?dataInizio={first}&dataFine={last}&stato=all&per_page=100&page={page}"
PAGE, PAGES = 100, 3
STARTED = timedelta(days=3)            # the list is by the day a strike begins: one that began before today may not be over
AHEAD = timedelta(days=60)
EVERY = timedelta(hours=6)
AGAIN = timedelta(minutes=30)          # after a try without an answer
STILL_GOOD = timedelta(days=1)         # an older list says nothing any more
AROUND = timedelta(hours=2)            # before and after a strike the service isn't the usual one either
LONG_STRIKE = 8                        # hours: a longer one goes over the guaranteed hours

LOCAL, RAIL = "local", "rail"          # metro, trams and buses; trains
_LOCAL_MODES = ("SUBWAY", "TRAM", "BUS", "COACH", "FUNICULAR", "AERIAL_LIFT")
_KINDS = {"trasporto pubblico locale": (LOCAL,), "ferroviario": (RAIL,), "generale": (LOCAL, RAIL), "plurisettoriale": (LOCAL, RAIL)}

_ROW = re.compile(r"<tr\b[^>]*\bdata-inizio=[^>]*>")
_FIELD = re.compile(r'\bdata-([a-z]+)="([^"]*)"')

# ---------- the sectors inside an announcement for more than one ----------
_NAMED = {RAIL: re.compile(r"(?<!APPALTI )\bFERROVIARI[OAE]?\b|\bTRENORD\b|\bTRENITALIA\b|\bFSI\b"),
          LOCAL: re.compile(r"(?<!\*)\bTPL\b(?!\s*\(\s*SOLO)|\bTRASPORTO PUBBLICO LOCALE\b")}      # *TPL: only the companies of a footnote
_SECTOR = re.compile(r"\b(?:SETTORE|FERROVIARI\w*|TPL|AEREO|MARITTIMO|AUTOSTRADE|TAXI|PORT[IU]\w*|TRASP\w*|MERCI)\b")
_PUBLIC = re.compile(r"CATEGORIE PUBBLICHE|SETTORI PUBBLICI")
_PARTS = re.compile(r";|\s/\s|\s-\s*(?=[*A-Z]|\d+/\d+\s[A-Z])|,\s(?=TPL\s*:)")
_TIMED = re.compile(r"\d+ ORE?\b|\b\d{1,2}\.\d\d|\bDAL|\bMODALIT|\bINTER[AO]\b|\bVARIE\b|\bFINO\b|\bDURATA\b")
_OUT = re.compile(r"\bESCLUS\w*\b(.*?)(?=ESCLUS|ADESION|;| - |$)")
_BUT = re.compile(r"\bESCLUS\w*\s+PERSONALE\s+SOCC?\.\s*(.*?)(?=\s+ED? ALTR|\s+CATEGORIE|;| - |$)")
# Rail strikes that leave the trains running: maintenance, goods, the private high speed, station services
_ASIDE = re.compile(r"\bITALO\b|\bNTV\b|MANUTENZION|SECURITY|MERCITALIA|CARGO|SALA BLU")
_TRAINS = re.compile(r"TRENORD|TRENITALIA|GRUPPO F|FERROVIE DELLO STATO|MACCHINA|BORDO|CIRCOLAZIONE|FERROVIARI")
_NOT_DRIVING = re.compile(r"PULIZI|\bAPPALTO\b|CUSTOMER|VENDITA")      # cleaning, tickets: everything runs

# ---------- the hours ----------
_CLOCK = r"(?:ORE\s+)?(\d{1,2})[.,:](\d\d)(?:\s*DEL(?:L')?\s*(\d{1,2})/(\d{1,2}))?"
_SPAN = re.compile(rf"(?:\bD[AE]LLE\s+)?\b{_CLOCK}\s*(?:-|\bALLE\b|\bA\b)\s*(?:{_CLOCK}|(?:FINE|TERMINE)\s+\w+)")
_TOTAL = re.compile(r"\b(\d+)\s*OR[EA]\b(?:\s*E\s*\d+\s*MIN\b|\s*\d+')?")
_WHOLE = re.compile(r"\bINTER[AO]\s+\w+(?:/\w+)*(?:\s+LAVORATIV[AO]|\s+DI LAVORO)?(?:\s+DEL(?:L')?\s*\d+/\d+)?(?:\s+DA INIZIO A FINE SERVIZIO)?")
_VAGUE = re.compile(r"\bVARI[EA]\s+MODALIT|\bMODALIT\S*\s+(?:TERRITORIAL|STABILIT|LOCAL|NON )")
_DAY = re.compile(r"\b(\d{1,2})/(\d{1,2})\b")

# ---------- the names ----------
_EVERYBODY = {RAIL: re.compile(r"\b(?:IMPRESE|AZIENDE|COMPARTO)\b(?:(?!\bSOCC?\b).)*?\bFERROVIARI"),
              LOCAL: re.compile(r"^(?:(?!\bSOCC?\b).)*(?:\bTRASPORTO PUBBLICO LOCALE\b|\bTPL\b|\bAUTOFERROTRANVIERI\b)")}
_STATE = re.compile(r"\bGRUPPO (?:FERROVIE DELLO STATO|FSI?\b)")
_SMALL = set("a ad agli ai al alla alle con da dal dalla dalle degli dei del dell della delle dello di e ed il in la le per su sull tra un".split())
_PLAIN = _SMALL | set("anche che fine fino ogni ora ore min più prestazione prime servizio sono termine turno ultime urbano extraurbano "
                      "giornata intera intero lavorativa lavoro modalità varie".split())
_WORDS = {"sud", "est", "bus", "uno", "due", "tre", "san"}      # short, but not initials
_IN_FRONT = {"provincia", "autonoma", "citta", "metropolitana", "libero", "consorzio", "comunale"}


@dataclass(frozen=True)
class Strike:
    kinds: tuple            # (LOCAL,), (RAIL,), or both for a company that has buses and railways
    first: date
    last: date
    who: str = ""           # "ATM di Milano". Empty: everybody
    total: int = 0          # hours. 0: it isn't written
    spans: tuple = ()       # ((start, end), ...). An end that is None: until the last run
    text: str = ""          # the hours as they were written, when it isn't as simple as that
    region: str = ""        # empty: the whole country
    province: str = ""      # empty: the whole region
    but: str = ""           # companies that work as usual
    named: str = ""         # the announcement, when it's for some regions only and the Ministry files it under "Italy"
    safe: str = ""          # whose guaranteed hours are worth telling: see `guaranteed`

    def on(self, day):
        return self.first <= day <= self.last

    def during(self, start, end):
        """Does it touch what happens between these two moments?"""
        if not self.spans:
            return self.on(start.date()) or self.on(end.date())
        return any(start < (b or _midnight(a) + timedelta(days=1)) + AROUND and end > a - AROUND for a, b in self.spans)

    def near(self, region, province):
        """The same province is written in more than one way: "Monza e Brianza", "Monza e della Brianza"."""
        if not region:             # not in Italy
            return False
        if self.named and not any(_word(area) in self.named.split() for area in (region, province)):
            return False
        return all(not mine or _word(mine) == _word(theirs) for mine, theirs in ((self.region, region), (self.province, province)))

    def guaranteed(self, province):
        """Hours with a service also during a strike: the ones of the "rail"ways, of "atm", or "": only the company knows them."""
        if self.spans and 0 < self.total <= LONG_STRIKE or self.text:
            return ""
        if LOCAL in self.kinds:
            return "atm" if _word(province) == "milano" and (not self.who or "ATM" in self.who.split()) else ""
        return "rail"


def kind(mode):
    return LOCAL if mode in _LOCAL_MODES else RAIL


class Strikes:
    """Read in the background and kept in memory: no answer waits for the list, or fails because of it."""
    name = "Ministero dei Trasporti"

    def __init__(self, now, get_text=web.get_text):
        self.now, self.get_text = now, get_text
        self.known, self.read_at, self.next = (), None, None

    def due(self):
        return not self.next or self.now() >= self.next

    def read(self):
        now = self.now()
        self.next = now + AGAIN
        today = now.astimezone(ROME).date()
        rows = []
        for page in range(1, PAGES + 1):
            text = self.get_text(URL.format(first=today - STARTED, last=today + AHEAD, page=page), self.name)
            found = [dict(_FIELD.findall(row)) for row in _ROW.findall(text)]
            rows += found
            if len(found) < PAGE:
                break
        if not rows:               # all the sectors are there, so there's always something: the page has changed
            raise Unavailable(self.name)
        self.known = tuple(s for row in rows for s in parse(row))
        self.read_at, self.next = now, now + EVERY
        return len(rows)

    def fresh(self):
        return bool(self.read_at) and self.now() - self.read_at < STILL_GOOD

    def coming(self):
        """From today on. Empty when the list is too old to be believed: see `fresh`."""
        today = self.now().astimezone(ROME).date()
        return [s for s in self.known if s.last >= today] if self.fresh() else []


def merge(strikes):
    """Every union announces the same strike on its own, and one of everybody is announced again for the bigger companies."""
    def inside(s, m):
        if not (set(s.kinds) <= set(m.kinds) and s.first <= m.last and m.first <= s.last):
            return False
        left_out = (set(plain(s.who).split()) - _SMALL) & set(plain(m.but).split())
        return plain(s.who) == plain(m.who) or not m.who and s.total <= m.total and not left_out

    out = []
    for s in sorted(strikes, key=lambda s: (bool(s.who), -s.total, not s.spans)):
        for i, m in enumerate(out):
            if inside(s, m):
                spans = _joined(m.spans + s.spans) if m.spans and s.spans and s.who == m.who else m.spans
                out[i] = replace(m, spans=spans, first=min(m.first, s.first), last=max(m.last, s.last), but=m.but if s.but or s.who else "")
                break
        else:
            out.append(s)
    return sorted(out, key=lambda s: (s.first, s.kinds, s.who))


def told(found, areas):
    """Ready to be told, for these (region, province)."""
    return [replace(s, safe=next((x for x in (s.guaranteed(province) for _, province in sorted(areas)) if x), "")) for s in merge(dict.fromkeys(found))]


def _joined(spans):
    """The same hours without the ones that are inside others."""
    out = []
    for start, end in sorted(spans, key=lambda span: span[0]):
        if out and (out[-1][1] is None or start <= out[-1][1]):
            before, until = out[-1]
            out[-1] = (before, until and end and max(until, end))
        else:
            out.append((start, end))
    return tuple(out)


# ---------- one row of the list ----------
def parse(row):
    """The strikes in one row: none if it isn't about public transport, two if trains and buses have hours of their own."""
    try:
        row = {k: re.sub(r"\s+", " ", html.unescape(v)).strip() for k, v in row.items()}
        sector = row["settore"].lower()
        if sector not in _KINDS or "revocat" in row.get("stato", "").lower():
            return []
        first, last = (datetime.strptime(row[k], "%d/%m/%Y").date() for k in ("inizio", "fine"))
        return _read(row, sector, first, last)
    except (KeyError, ValueError, OverflowError):      # one row written badly isn't worth losing the others
        return []


def _read(row, sector, first, last):
    who, modes, note = row["categoria"].upper(), row["modalita"].upper(), row.get("note", "").upper()
    area = {"region": _area(row.get("regione", "")), "province": _area(row.get("provincia", ""))}
    if not area["region"] and row.get("rilevanza", "").lower() not in ("nazionale", ""):
        area["named"] = plain(f"{who} {note}")
    if len(_KINDS[sector]) == 1 and _NOT_DRIVING.search(who):
        return []
    if sector == "ferroviario":
        if _ASIDE.search(who) and not _TRAINS.search(who):
            return []
        area["province"] = ""                          # trains don't stop at its border
        return _strike((RAIL,), modes, first, last, who=_who(who, RAIL), but=_but(modes, note), **area)
    if sector == "trasporto pubblico locale":
        kinds = (LOCAL, RAIL) if re.search(r"FERROVI(?!ARI\w* LOCAL)|VESUVIAN|\bEAV\b", who) else (LOCAL,)
        return _strike(kinds, modes, first, last, who=_who(who, LOCAL), but=_but(modes, note), **area)
    out, general = [], sector == "generale" or bool(_PUBLIC.search(who))
    for one in _KINDS[sector]:
        before, own = _part(modes, one)
        if general and one in _excluded(f"{who} - {modes} - {note}") or not (general or own or _NAMED[one].search(who)):
            continue
        days = _only(before, first, last) if own and _DAY.search(before) else (first, last)
        hours = own or _SECTOR.split(_PARTS.split(modes)[0])[0]
        out += _strike((one,), hours, *days, who="" if general else _who(who, one), but=_but(modes, note), **area)
    return out


def _strike(kinds, hours, first, last, **rest):
    total, spans, text = _hours(hours, first)
    if re.match(r"\s*0 ORE\b", hours):
        return []
    if spans:
        total = total or round(sum(((b - a).total_seconds() for a, b in spans if b), 0) / 3600)
        first = min(a.date() for a, _ in spans)
        last = max((b - timedelta(minutes=1) if b else a).date() for a, b in spans)
    return [Strike(kinds, first, last, total=total, spans=spans, text=text, **rest)]


def _hours(text, day):
    """(how many hours, from when to when, the text itself if it says more than that)."""
    total = _TOTAL.search(text)
    n = int(total[1]) if total else 24 if _WHOLE.search(text) else 0
    rest = _WHOLE.sub(" ", _TOTAL.sub(" ", _SPAN.sub(" ", text)))
    if re.sub(r"\bE\b|\bMIN\b|[\W\d_]", "", rest):
        return (n, (), "") if _VAGUE.search(text) or not _TIMED.search(text) else (n, (), _tidy(text, _PLAIN))
    spans = []
    for h, m, d, mo, to_h, to_m, to_d, to_mo in _SPAN.findall(text):
        start = _moment(h, m, d, mo, day)
        end = _moment(to_h, to_m, to_d, to_mo, start.date()) if to_h else None
        if end and end <= start:
            end += timedelta(days=1)
        spans.append((start, end))
    return n, tuple(spans), ""


def _moment(h, m, d, mo, day):
    """24.00 is midnight. The year isn't written: it's the nearest one."""
    if d:
        years = [date(day.year + n, int(mo), int(d)) for n in (-1, 0, 1) if not (mo == "2" and d == "29") or _leap(day.year + n)]
        day = min(years, key=lambda x: abs(x - day))
    return datetime.combine(day, time(), ROME) + timedelta(hours=int(h), minutes=int(m))


def _leap(year):
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def _midnight(t):
    return t.replace(hour=0, minute=0)


def _part(modes, one):
    """What the announcement says about this kind of transport, when it has a part of its own."""
    for part in _PARTS.split(modes):
        named = _NAMED[one].search(part)
        timed = named and _TIMED.search(part, named.end())
        if timed:
            return part[:named.start()], part[timed.start():]
    return "", ""


def _only(text, first, last):
    """"2/2 TPL 4 ORE": that part of the strike has a day of its own."""
    day = _moment(0, 0, *_DAY.search(text).groups(), first).date()
    return (day, day) if abs(day - first) < timedelta(days=15) else (first, last)


def _excluded(text):
    """The kinds of transport that a strike of everybody leaves out."""
    out = set()
    for part in _OUT.findall(text):
        part = re.split(r"INTERESSAT|PRECEDENT", part)[0]          # "companies already on strike": not a whole sector
        if re.search(r"\bTRASPORTI\b|TRASPORTO PASSEGGERI|TRASPORTO PUBBLICO", part):
            return {LOCAL, RAIL}
        if re.search(r"(?<!APPALTI )\bFERROVIARIO\b(?! \))", part):
            out.add(RAIL)
        if re.search(r"(?<!AZIENDE )(?<!SOCC\. )(?<!VARIE )\bTPL\b", part):
            out.add(LOCAL)
    return out


# ---------- names ----------
def _area(name):
    return "" if name.lower() in ("italia", "tutte", "") else name


def _word(area):
    """The word that tells an area from the others, whatever is written around it."""
    return next((w for w in plain(area).split() if len(w) > 2 and w not in _IN_FRONT), "")


def _tidy(text, small=_SMALL):
    """From capitals to normal writing. Up to three letters it's the initials of a company."""
    text = re.sub(r"\s+", " ", text).strip(" -*,:;.")
    text = re.sub(r"(?<=[A-Z])A'(?!\w)", "À", text)
    text = re.sub(r"\bE'(?!\w)", "È", text)
    initials = lambda w: len(w) <= 3 and w.lower() not in _WORDS
    word = lambda m: m[0].lower() if m[0].lower() in small else m[0] if initials(m[0]) else m[0].capitalize()
    text = re.sub(r"[^\W\d_]+", word, text)
    text = re.sub(r"\bdi l([aeo]) (?=[A-Z])", r"di L\1 ", text)            # La Spezia
    return re.sub(r"\((\w\w)\)", lambda m: m[0].upper(), text)            # the letters of a province


def _who(text, one):
    """"PERSONALE SOCC. GRUPPO ATM DI MILANO": "ATM di Milano". Empty: the whole sector."""
    if _EVERYBODY[one].search(text):
        return ""
    if _STATE.search(text):
        return "Trenitalia, gruppo FS"
    text = re.sub(r"^.*?\bSOCC?\b\.?\s*|^PERSONALE\s+(?:DIPENDENTE\s+)?(?:DELL[AE]\s+|DEL\s+)?(?:AZIENDE\s+)?", "", text, count=1)
    text = re.sub(r"\bSOCC?\b\.?\s*|^GRUPPO\s+|\s+(?:PROVINCE?|REGIONE|CON INTERESSAMENTO|UNITA' PRODUTTIV[AE])\b.*", "", text)
    return "" if text == "TPL" else _short(_tidy(text), 60)


def _but(modes, note):
    found = _BUT.search(f"{modes} - {note}")
    return _short(_tidy(re.sub(r"\bSOCC?\b\.?\s*", "", found[1])), 80) if found else ""


def _short(text, limit):
    """Whole words only."""
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0].rstrip(" ,") + "…"
