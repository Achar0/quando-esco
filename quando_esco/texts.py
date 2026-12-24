"""Everything the bot says, in Italian. Texts are HTML for Telegram: names from outside go through `esc`."""
import html
import re
from datetime import timedelta

from .live import arrival, problem

DAYS = ("lun", "mar", "mer", "gio", "ven", "sab", "dom")
ON_TIME = 2       # a delay up to this many minutes is called "in orario"
SHORT = re.compile(r"\b([PCV])\.(Za|Zza|Le|So)\b")   # P.Za, V.Le, C.So: the second half stays small

HELP = """<b>Dimmi dove vai e a che ora.</b> Per esempio:

• <code>Navigli alle 20</code>
• <code>da Duomo a Isola alle 21 e mezza</code>
• <code>Bovisa domani alle 9</code>
• <code>torno a casa</code>

Se non sei a casa, mandami prima la tua posizione 📎.

/partenze  i prossimi mezzi vicino a casa
/ritardi  come vanno i tuoi treni
/casa 5  minuti a piedi da casa alla fermata
/basta  smetto di seguire un viaggio"""

DOWN = "{} non risponde. Riprova tra qualche minuto."
OLD = "Quei pulsanti sono di una risposta vecchia. Riscrivimi dove vuoi andare."
NO_HOUR = "A che ora? Scrivila così: <code>Navigli alle 20:30</code>"
NO_PLACE = "Dove vuoi andare? Per esempio: <code>Navigli alle 20</code>"
NO_ORIGIN = "Da dove parti? Mandami la tua posizione 📎, oppure scrivi <code>da Navigli a casa</code>."
SAME_PLACE = "Partenza e arrivo sono lo stesso posto."
GOT_POSITION = "Posizione ricevuta: per mezz'ora parto da lì. Dove vuoi andare?"
ONLY_PLACE = "Non trovo altri posti con questo nome. Prova ad aggiungere la via o il comune."
NO_LAST = "Non trovo un ultimo mezzo per quella notte."
STOPPED = "Va bene, non seguo più il viaggio."
NOT_FOLLOWING = "Non sto seguendo nessun viaggio."
NO_LIVE = "Metro, tram e bus: orario previsto, i ritardi non sono pubblici."


def esc(text):
    return html.escape(text, quote=False)


def nice(name):
    """ATM writes names all in capitals or all in small letters."""
    if name != name.upper() and name != name.lower():
        return name
    name = re.sub(r"[^\W\d_]+", lambda m: m[0].upper() if m[0].upper() in ("FN", "FS") else m[0].capitalize(), name)
    return SHORT.sub(lambda m: f"{m[1]}.{m[2].lower()}", name)


def line(mode, name):
    return {"SUBWAY": f"M{name}", "TRAM": f"Tram {name}", "BUS": f"Bus {name}"}.get(mode, name)


def clock(t):
    return t.strftime("%H:%M")


def day(t, now):
    gap = (t.date() - now.date()).days
    if t.hour < 4 and gap in (0, 1):      # 1 a.m. belongs to the evening before
        return "stanotte"
    if gap == 0:
        return "stasera" if t.hour >= 18 else "oggi"
    return "domani" if gap == 1 else f"{DAYS[t.weekday()]} {t.day}/{t.month}"


def minutes(delta):
    return round(delta.total_seconds() / 60)


def late(leg):
    """What is known about this train right now."""
    if leg.cancelled:
        return "❌ <b>cancellato</b>"
    if leg.delay is None:
        return "ritardo non ancora noto"
    return "in orario" if leg.delay <= ON_TIME else f"<b>+{leg.delay} min</b>"


def not_found(word):
    return f"Non trovo «{esc(word)}» in Lombardia. Prova con una fermata, una via o una zona."


def which(word):
    return f"Quale «{esc(word)}»? Me lo ricordo per la prossima volta."


def place_label(place):
    return f"{nice(place.name)} · {place.area}"[:60] if place.area else nice(place.name)[:60]


def from_last(place, there, now):
    name = esc(nice(place.name))
    if there > now:
        return f"Da {name}, contando che ci arrivi alle {clock(there)}."
    return f"Da {name}, l'ultimo posto dove andavi. Se sei altrove, mandami la posizione 📎."


def no_trip(a, b):
    return f"Non trovo mezzi da {esc(nice(a.name))} a {esc(nice(b.name))} a quell'ora."


def trip(t, a, b, now, wanted=None, live=False, usual=None, title=""):
    """wanted: the time to be there by. live: delays were asked for. usual: {train number: (low, high)}."""
    out = [title] if title else []
    soon = t.leave - now < timedelta(minutes=2)
    there = arrival(t)
    out.append(f"<b>{'Esci adesso' if soon else 'Esci alle ' + clock(t.leave)}</b> · arrivi alle {clock(there)}")
    out.append(f"{esc(nice(a.name))} → {esc(nice(b.name))}, {day(t.leave, now)}")
    out.append("")
    for leg in t.rides:
        out.append(f"<b>{esc(line(leg.mode, leg.line))}</b> {clock(leg.start)}  {esc(nice(leg.origin))} → {esc(nice(leg.dest))}")
        if leg.train and (live or leg.cancelled):
            out.append(f"      {late(leg)}")
        if leg.train and usual and usual.get(leg.train):
            out.append(f"      di solito {spread(usual[leg.train])}")
    walk = sum((leg.end - leg.start for leg in t.legs if leg.mode == "WALK"), timedelta())
    if minutes(walk):
        out.append(f"A piedi: {minutes(walk)} min in tutto")
    notes = []
    if problem(t) == "missed":
        notes.append("⚠️ Con questi ritardi il cambio è a rischio.")
    if problem(t) == "cancelled":
        notes.append("⚠️ Un treno di questo percorso è cancellato.")
    if wanted and there > wanted:
        notes.append(f"⚠️ Arrivi {minutes(there - wanted)} min dopo le {clock(wanted)}.")
    if any(not leg.train for leg in t.rides):
        notes.append(f"<i>{NO_LIVE}</i>")
    return "\n".join(out + ([""] + notes if notes else []))


def spread(low_high):
    low, high = low_high
    if high <= ON_TIME:
        return "in orario"
    return f"+{high} min" if low == high else f"+{low}–{high} min"


def short_trip(number, t):
    rides = " → ".join(line(leg.mode, leg.line) for leg in t.rides) or "a piedi"
    mark = " ⚠️" if problem(t) else ""
    return f"<b>{number}.</b> {clock(t.leave)} → {clock(arrival(t))}  {esc(rides)}{mark}"


def others(trips):
    return "Altri percorsi:\n\n" + "\n".join(short_trip(i, t) for i, t in enumerate(trips, 1))


def following(t, now):
    remind = t.leave - now > timedelta(minutes=10)
    has_train = any(leg.train for leg in t.rides)
    first = f"Ti scrivo alle {clock(t.leave - timedelta(minutes=10))}, 10 minuti prima di uscire." if remind else "Buon viaggio!"
    then = ("Tengo d'occhio i treni: ti avviso se il ritardo cambia, se un treno è cancellato o se salta un cambio." if has_train
            else "Qui ci sono solo metro, tram o bus: non posso vedere i ritardi.")
    return f"{first}\n{then}"


def departures(groups, now, partial):
    """groups: [(line, headsign, [Departure])]. partial: train delays couldn't be read."""
    if not groups:
        return "Nessuna partenza nelle prossime ore."
    out = [f"<b>Vicino a casa</b>, dalle {clock(now)}", ""]
    for name, headsign, items in groups:
        times = ", ".join(clock(d.when) + (" ❌" if d.cancelled else f" (+{d.delay})" if d.delay and d.delay > ON_TIME else "")
                          for d in items)
        out.append(f"<b>{esc(name)}</b> {esc(nice(headsign))}: {times}")
    out += ["", "<i>I ritardi dei treni ora non si leggono.</i>" if partial else f"<i>{NO_LIVE}</i>"]
    return "\n".join(out)


def delays(rows, days):
    if not rows:
        return "Ho appena iniziato a segnare i ritardi. Riprova tra qualche giorno."
    out = [f"<b>I tuoi treni</b>, ultimi {days} giorni", ""]
    for name, dest, seen, behind, cancelled in rows:
        text = f"<b>{esc(name) or 'Treno'}</b> {esc(nice(dest))}: {round(100 * behind / seen)}% con almeno 5 min di ritardo"
        out.append(text + (f", {cancelled} cancellati" if cancelled > 1 else ", 1 cancellato" if cancelled else "") + f" (su {seen})")
    return "\n".join(out)


def walk_set(n):
    return f"Ok: da casa alla fermata {n} min a piedi. Li conto quando ti dico a che ora uscire."


def walk_ask(n):
    return f"Ora conto {n} min a piedi da casa alla fermata. Per cambiarli: <code>/casa 5</code>"


def reminder(t):
    left = f"<b>Tra 10 minuti esci</b> (alle {clock(t.leave)})."
    trains = [f"{esc(leg.line)} delle {clock(leg.start)}: {late(leg)}" for leg in t.rides if leg.train]
    return "\n".join([left] + trains)


def change(t, changed):
    out = [f"{esc(leg.line)} delle {clock(leg.start)}: {late(leg)}." for leg in changed]
    if problem(t) == "missed":
        out.append("⚠️ Perdi il cambio.")
    elif problem(t) != "cancelled":
        out.append(f"Arrivi alle {clock(arrival(t))}.")
    return "\n".join(out)


def instead(found):
    return "Ti propongo questo:" if found else "Non trovo un'alternativa: scrivimi dove sei e dove vai."
