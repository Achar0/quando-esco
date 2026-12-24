"""Italiano. Words in {braces} are filled in by texts.py: they can move, not change."""
NAME = "Italiano"
DAYS = ("lun", "mar", "mer", "gio", "ven", "sab", "dom")

# ---------- commands: what it does: (name, description in Telegram's menu) ----------
COMMANDS = {
    "departures": ("partenze", "I prossimi mezzi qui vicino"),
    "places": ("posti", "I tuoi posti salvati"),
    "trip": ("viaggio", "Il viaggio che sto seguendo"),
    "delays": ("ritardi", "Come vanno i tuoi treni"),
    "settings": ("impostazioni", "Lingua, minuti a piedi, avvisi"),
    "help": ("aiuto", "Cosa puoi chiedermi"),
}
SHORTCUTS = {"walk": "casa", "stop": "basta", "language": "lingua"}      # they work, but aren't in the menu
HELLO = ("ciao", "salve", "ehi", "hey", "buongiorno", "buonasera", "buon pomeriggio")
THANKS = ("grazie", "grazie mille", "ok grazie", "perfetto", "perfetto grazie", "ottimo", "ok", "va bene")

# ---------- the four buttons under the text field ----------
MENU_HOME = "🏠 Casa"
MENU_DEPARTURES = "🚉 Partenze"
MENU_HERE = "📍 Parto da qui"
MENU_PLACES = "⭐ Posti"
HINT = "Navigli alle 20"

# ---------- buttons under the answers ----------
B_FOLLOW = "🔔 Avvisami"
B_STOP = "🔕 Basta avvisi"
B_OTHERS = "🔀 Altri percorsi"
B_LAST = "🌙 Ultimo per tornare"
B_MORE = "⋯ Altro"
B_HOUR = "🕗 Cambia ora"
B_REFRESH = "🔄 Aggiorna"
B_SAVE = "⭐ Salva posto"
B_WRONG = "📍 Posto sbagliato"
B_ROAD = "🚌 Tram e bus"
B_RAIL = "🚇 Metro e treni"
B_BACK = "⬅️ Indietro"
B_NOW = "Adesso"
B_TODAY = "Oggi"
B_TOMORROW = "Domani"
B_CANCEL = "Annulla"
B_RETRY = "🔄 Riprova"
B_REMOVE = "✏️ Togli un posto"
B_LANGUAGE = "🌐 Lingua"
B_WALK = "🚶 Minuti a piedi"
B_REMIND = "⏰ Avviso"

# ---------- hello ----------
ASK_LANGUAGE = "Che lingua preferisci?"
HELP = """<b>Scrivimi dove vai e a che ora.</b>

<code>Navigli alle 20</code>
<code>da Duomo a Isola alle 21 e mezza</code>
<code>Bovisa domani mattina alle 9</code>

Poi basta poco: <code>alle 22</code> rifà lo stesso viaggio a un'altra ora, <code>da Cadorna</code> lo fa partire da lì.

Con <b>🔔 Avvisami</b> ti scrivo io prima di uscire, e se il treno fa ritardo.

I quattro tasti qui sotto servono per le cose di tutti i giorni. Il resto è nel menu /"""
SPEAKS = "Da ora ti rispondo in italiano. Puoi scrivermi anche in un'altra lingua che conosco: ti capisco lo stesso."
HI = "Ciao! Dove andiamo?"
YOU_ARE_WELCOME = "Di niente! Buon viaggio 👋"

# ---------- something is missing or wrong ----------
SORRY = "Qualcosa è andato storto, colpa mia. Riprova tra un minuto."
DOWN = "😕 {service} non risponde."
OLD = "Risposta vecchia: riscrivimi dove vai."
WHERE_TO = "Dove vuoi andare?"
WHERE_TO_AT = "Alle {time}, va bene. Dove vuoi andare?"
WHERE_FROM = "Da dove parti? Scrivimelo, oppure tocca <b>📍 Parto da qui</b>."
WHAT_TIME = "<b>{place}</b>{day}: a che ora vuoi arrivare?\nTocca un'ora o scrivila, per esempio <code>20:30</code>"
BAD_TIME = "Quell'ora non esiste. Scrivila così: <code>20:30</code>"
PAST = "Quell'ora è già passata."
SAME_PLACE = "Partenza e arrivo sono lo stesso posto."
NOT_FOUND = "Non trovo «{word}» in Lombardia. Prova con una fermata, una via o una zona."
WHICH = "Quale «{word}»? Me lo ricordo per la prossima volta."
ONLY_PLACE = "Non trovo altri posti con questo nome. Prova ad aggiungere la via o il comune."
NO_TRIP = "Non trovo mezzi da {a} a {b} a quell'ora."
NO_LAST = "Non trovo un ultimo mezzo per quella notte."
GOT_POSITION = "📍 Ricevuta: per mezz'ora parto da lì. Dove vuoi andare?"

# ---------- a trip ----------
AT_HOME = "Casa"
HERE = "La tua posizione"
LEAVE_NOW = "🏃 Esci adesso"
LEAVE = "Esci{day} alle {time}"
IN_MINUTES = "tra {n} min"
ARRIVE = "Arrivi alle <b>{time}</b>"
TODAY = ""
TOMORROW = " domani"
LATE_TONIGHT = " stanotte"
ON_DAY = " {weekday} {date}"
LONG = "{n} min"
CHANGES = ("diretto", "1 cambio", "{n} cambi")
WALK = "{n} min a piedi"
ONLY_WALK = "a piedi"
TOWARDS = "verso {place}"
MODES = {"SUBWAY": "M{line}", "TRAM": "Tram {line}", "BUS": "Bus {line}"}
ON_TIME = "in orario"
LATE = "+{n} min"
UNKNOWN = "ritardo non ancora noto"
CANCELLED = "❌ cancellato"
USUAL = "di solito {delay}"
MISSED = "⚠️ Con questi ritardi il cambio è a rischio."
TRAIN_CANCELLED = "⚠️ Un treno di questo percorso è cancellato."
LATE_THERE = "⚠️ Arrivi {n} min dopo le {time}."
TIMETABLE = "Metro, tram e bus: solo orario previsto."
CHECKED = "Ritardi letti alle {time}."
FROM_LAST = "Parto da {place}, contando che ci arrivi alle {time}."
FROM_THERE = "Parto da {place}, l'ultimo posto dove andavi. Se sei altrove, tocca 📍 <b>Parto da qui</b>."
TOO_LATE = "Per le {time} non ci arrivi. Il prima possibile è questo:"
OTHERS = "<b>Altri percorsi</b>\n{a} → {b}\n\nTocca quello che vuoi vedere."
LAST = "🌙 <b>L'ultimo per tornare</b>, senza contare i bus notturni"

# ---------- following a trip ----------
WILL_WRITE = "🔔 Ti scrivo alle {time}, {n} min prima di uscire"
WILL_WATCH = "🔔 Seguo questo viaggio"
AND_TRAINS = ", e se cambia qualcosa con i treni."
NO_TRAINS = ". Qui non ci sono treni: i ritardi non li posso vedere."
FOLLOWING = "Fatto, ti avviso io."
STOPPED = "Va bene, non ti avviso più."
NOT_FOLLOWING = "Non sto seguendo nessun viaggio. Chiedimi un percorso e tocca <b>🔔 Avvisami</b>."
REMINDER = "⏰ <b>Tra {n} minuti esci</b>, alle {time}."
TRAIN_OF = "{line} delle {time}: {late}"
LOST_CHANGE = "⚠️ Perdi il cambio."
NEW_ARRIVAL = "Arrivi alle <b>{time}</b>."
INSTEAD = "Ti propongo questo:"
NO_INSTEAD = "Non trovo un'alternativa. Tocca <b>📍 Parto da qui</b> e dimmi dove vai."

# ---------- departures ----------
NEAR = "<b>Partenze vicino a {place}</b>, dalle {time}"
NEAR_HOME = "<b>Partenze vicino a casa</b>, dalle {time}"
NEAR_YOU = "<b>Partenze vicino a te</b>, dalle {time}"
NO_DEPARTURES = "Nessuna partenza nelle prossime ore."
MARKS = "Treni: ✓ in orario, senza segno il ritardo non è ancora noto."
NO_DELAYS_NOW = "I ritardi dei treni ora non si leggono."

# ---------- delays ----------
DELAYS = "<b>I tuoi treni</b>, ultimi {days} giorni"
DELAYS_ROW = "{percent}% con almeno 5 min di ritardo, su {seen}"
DELAYS_CANCELLED = ("1 cancellato", "{n} cancellati")
NO_HISTORY = "Ho appena iniziato a segnare i ritardi. Riprova tra qualche giorno."
TRAIN = "Treno"

# ---------- places ----------
PLACES = "⭐ <b>I tuoi posti</b>\nTocca dove vuoi andare: ti dico come arrivarci adesso."
NO_PLACES = ("Qui trovi i posti dove vai spesso.\n\nChiedimi un percorso, poi tocca <b>⋯ Altro</b> e <b>⭐ Salva posto</b>: "
             "gli dai un nome corto, tipo <i>uni</i>, e puoi scrivermi <code>uni alle 9</code>.")
NAME_IT = "Come lo chiamo? Scrivi un nome corto per <b>{place}</b>, per esempio <i>uni</i>."
SAVED = "⭐ Salvato. Ora puoi scrivere <code>{name} alle 9</code>."
NOT_A_NAME = "Questo nome non va bene: scrivine uno corto, che non sia una parola che uso già."
NOT_SAVED = "Va bene, non lo salvo."
WHICH_REMOVE = "Quale tolgo?"

# ---------- settings ----------
SETTINGS = "⚙️ <b>Impostazioni</b>\n\nLingua: <b>{language}</b>\nDa casa alla fermata: <b>{walk} min</b> a piedi\nTi avviso <b>{remind} min</b> prima di uscire"
ASK_WALK = "Quanti minuti ci metti a piedi da casa alla fermata? Li conto quando ti dico a che ora uscire."
ASK_REMIND = "Quanti minuti prima di uscire ti scrivo?"
WALK_SET = "Fatto: conto {n} min a piedi da casa alla fermata."
DONE = "Fatto"
