"""Italiano. Words in {braces} are filled in by texts.py: they can move, not change."""
NAME = "Italiano"
DAYS = ("lun", "mar", "mer", "gio", "ven", "sab", "dom")

# ---------- commands: what it does: (name, description in Telegram's menu) ----------
COMMANDS = {
    "departures": ("partenze", "I prossimi mezzi qui vicino"),
    "places": ("posti", "I tuoi posti salvati"),
    "tomorrow": ("domani", "Le lezioni di domani, e quando esci"),
    "week": ("settimana", "Lezioni ed esami dei prossimi giorni"),
    "lessons": ("lezioni", "Calendario, esami, edifici, pausa"),
    "trip": ("viaggio", "Il viaggio che sto seguendo"),
    "delays": ("ritardi", "Come vanno i tuoi treni"),
    "strikes": ("scioperi", "Gli scioperi dei mezzi in arrivo"),
    "rooms": ("aule", "Aule libere adesso, al Politecnico di Milano"),
    "city": ("citta", "Cambia città"),
    "settings": ("impostazioni", "Città, casa, lingua, avvisi"),
    "help": ("aiuto", "Cosa puoi chiedermi"),
}
SHORTCUTS = {"home": "casa", "stop": "basta", "language": "lingua", "today": "oggi", "pause": "pausa"}      # they work, but aren't in the menu
CHANGE_CITY = ("cambia città", "cambio città", "altra città")
HELLO = ("ciao", "salve", "ehi", "hey", "buongiorno", "buonasera", "buon pomeriggio")
THANKS = ("grazie", "grazie mille", "ok grazie", "perfetto", "perfetto grazie", "ottimo", "ok", "va bene")
STRIKE_WORDS = ("sciopero", "scioperi")
ROOM_WORDS = ("aule libere", "aula libera", "dove studio", "dove studiare")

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
B_RAIL = "🚇 Gli altri mezzi"
B_BACK = "⬅️ Indietro"
B_NOW = "Adesso"
B_TODAY = "Oggi"
B_TOMORROW = "Domani"
B_CANCEL = "Annulla"
B_RETRY = "🔄 Riprova"
B_REMOVE = "✏️ Togli un posto"
B_CITY = "🏙 Città"
B_LANGUAGE = "🌐 Lingua"
B_HOME = "🏠 Casa"
B_SET_HOME = "🏠 Dimmi dov'è casa"
B_CHANGE_HOME = "📍 Cambia casa"
B_FORGET_HOME = "🗑 Dimenticala"
B_GO_TO_CITY = "🏙 Passa a {city}"
B_STAY_HERE = "Resto su {city}"
B_WALK = "🚶 Minuti a piedi"
B_REMIND = "⏰ Avviso"
B_GO = "🚶 Andata"
B_BACK_HOME = "🏠 Ritorno"
B_NOT_GOING = "🚫 Non ci vado"
B_GOING = "↩️ Ci vado"
B_TAKE = "✅ Segui queste"
B_ALL = "Mostra gli altri {n}"
B_WEEK = "📅 Prossimi giorni"
B_SPOTS = "📍 Edifici"
B_TELL_SPOT = "📍 Ti dico dov'è"
B_SEARCH_SPOT = "🔎 Cerca questo indirizzo"
B_LIKE_SPOT = "Come {spot}"
B_SKIP = "Salta"
B_EARLY = "⏱ Anticipo"
B_PAUSE = "⏸ Pausa"
B_RESUME = "▶️ Riprendi"
B_FORGET_LESSONS = "🗑 Dimentica il calendario"
B_FORGET_EXAM = "🗑 Togli un esame"
B_REALLY = "Sì, dimenticalo"
B_DROP = "🗑 Togli"
B_WEEKS = ("1 settimana", "2 settimane")
B_UNTIL_I_SAY = "Finché non lo dico io"

# ---------- hello ----------
ASK_LANGUAGE = "Che lingua preferisci?"
HELP = """<b>Scrivimi dove vai e a che ora.</b>

<code>Navigli alle 20</code>
<code>da Duomo a Isola alle 21 e mezza</code>
<code>Bovisa domani mattina alle 9</code>

Poi basta poco: <code>alle 22</code> rifà lo stesso viaggio a un'altra ora, <code>da Cadorna</code> lo fa partire da lì.

Con <b>🔔 Avvisami</b> ti scrivo io prima di uscire, e se il treno fa ritardo.

<b>Lezioni ed esami:</b> mandami il tuo calendario (un file <b>.ics</b>), oppure scrivi <code>esame 14 gennaio 9:00 Bovisa</code>. La sera prima ti dico a che ora uscire.

Cerco vicino alla tua città: per cambiarla, /citta.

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
BAD_DAY = "Quel giorno non esiste, o è troppo lontano. Scrivilo così: <code>14 gennaio alle 9</code>"
PAST = "Quell'ora è già passata."
SAME_PLACE = "Partenza e arrivo sono lo stesso posto."
NOT_FOUND = "Non trovo «{word}» vicino a {city}. Prova con una fermata, una via o una zona.\nSei altrove? /citta"
WHICH = "Quale «{word}»? Me lo ricordo per la prossima volta."
ONLY_PLACE = "Non trovo altri posti con questo nome. Prova ad aggiungere la via o il comune."
NO_TRIP = "Non trovo mezzi da {a} a {b} a quell'ora."
NOT_OUT_YET = "Per i giorni lontani gli orari possono non essere ancora usciti: riprova più avanti."
FIRST_RIDE = "La prima corsa che vedo parte{day} alle {time}: per il giorno che chiedi forse mancano gli orari."
NO_TIMETABLE = "⚠️ Alla fermata di casa non vedo corse{day}: forse gli orari non sono ancora usciti. Controlla anche altrove."
EARLY = {(12, 25): "⚠️ A Natale i mezzi ATM girano solo dalle 7 alle 19:30 circa, e di notte non ci sono bus.",
         (5, 1): "⚠️ Il 1° maggio i mezzi ATM girano solo dalle 7 alle 19:30 circa, e di notte non ci sono bus."}
NO_LAST = "Non trovo un ultimo mezzo per quella notte."
GOT_POSITION = "📍 Ricevuta: per mezz'ora parto da lì. Dove vuoi andare?"

# ---------- a trip ----------
AT_HOME = "Casa"
HERE = "La tua posizione"
LEAVE_NOW = "🏃 Esci adesso"
LEAVE = "Esci{day} alle {time}"
IN_MINUTES = "tra {n} min"
ARRIVE = "Arrivi{day} alle <b>{time}</b>"
TODAY = ""
TOMORROW = " domani"
LATE_TONIGHT = " stanotte"
ON_DAY = " {weekday} {date}"
LONG = "{n} min"
HOURS = "{h} h {n} min"
CHANGES = ("diretto", "1 cambio", "{n} cambi")
WALK = "{n} min a piedi"
ONLY_WALK = "a piedi"
TOWARDS = "verso {place}"
MODES = {"SUBWAY": "Metro {line}", "TRAM": "Tram {line}", "BUS": "Bus {line}", "COACH": "Pullman {line}", "FERRY": "Battello {line}",
         "FUNICULAR": "Funicolare {line}"}
ON_TIME = "in orario"
LATE = "+{n} min"
SOURCES = "{late}, {n} fonti"
BETWEEN = "tra +{low} e +{high} min"
MAYBE_CANCELLED = "⚠️ forse cancellato"
PLATFORM = "binario {track}"
SEEN = "visto dal satellite, passa alle {times}"
UNKNOWN = "ritardo non ancora noto"
CANCELLED = "❌ cancellato"
USUAL = "di solito {delay}"
MISSED = "⚠️ Con questi ritardi il cambio è a rischio."
RIDE_CANCELLED = "⚠️ Una corsa di questo percorso è cancellata."
LATE_THERE = "⚠️ Arrivi {n} min dopo le {time}."
DOUBT = "⚠️ Le fonti non dicono la stessa cosa: controlla il tabellone. Per i cambi conto il ritardo più lungo."
UNLISTED = "⚠️ ViaggiaTreno non conosce {line}: oggi potrebbe non esserci."
TOO_EARLY = "Orario previsto: eventuali ritardi si sanno solo poco prima."
NO_LIVE = "Solo orario previsto: per questi mezzi non ho ritardi dal vivo."
SOME_LIVE = "Dove non è scritto un ritardo, è solo l'orario previsto."
CHECKED = "Ritardi letti alle {time}."
LOCAL_TIMES = "Ogni orario è quello del posto."
FROM_LAST = "Parto da {place}, contando che ci arrivi alle {time}."
FROM_THERE = "Parto da {place}, l'ultimo posto dove andavi. Se sei altrove, tocca 📍 <b>Parto da qui</b>."
TOO_LATE = "Per le {time} non ci arrivi. Il prima possibile è questo:"
OTHERS = "<b>Altri percorsi</b>\n{a} → {b}\n\nTocca quello che vuoi vedere."
LAST = "🌙 <b>L'ultimo per tornare</b>, senza contare i bus notturni"

# ---------- following a trip ----------
WILL_WRITE = "🔔 Ti scrivo alle {time}, {n} min prima di uscire"
WILL_WATCH = "🔔 Seguo questo viaggio"
AND_CHANGES = ", e se cambia qualcosa."
NO_CHANGES = ". Per questi mezzi ora non ho ritardi dal vivo."
FOLLOWING = "Fatto, ti avviso io."
STOPPED = "Va bene, non ti avviso più."
NOT_FOLLOWING = "Non sto seguendo nessun viaggio. Chiedimi un percorso e tocca <b>🔔 Avvisami</b>."
REMINDER = "⏰ <b>Tra {n} minuti esci</b>, alle {time}."
RIDE_OF = "{line} delle {time}: {late}"
LOST_CHANGE = "⚠️ Perdi il cambio."
NEW_ARRIVAL = "Arrivi alle <b>{time}</b>."
INSTEAD = "Ti propongo questo:"
NO_INSTEAD = "Non trovo un'alternativa. Tocca <b>📍 Parto da qui</b> e dimmi dove vai."

# ---------- departures ----------
NEAR = "<b>Partenze vicino a {place}</b>, dalle {time}"
NEAR_HOME = "<b>Partenze vicino a casa</b>, dalle {time}"
NEAR_YOU = "<b>Partenze vicino a te</b>, dalle {time}"
NO_DEPARTURES = "Nessuna partenza nelle prossime ore."
MARKS = "✓ in orario. Senza segno è solo l'orario previsto."
ONLY_FIRST = "Vedi le {n} linee che partono prima."
NO_DELAYS_NOW = "Una delle fonti dei ritardi ora non risponde."
SILENT = "😕 <b>{service}</b> non risponde da due giorni: {so}. Se tra qualche giorno è ancora così, il bot va aggiornato."
SILENT_TRAINS = "non vedo i ritardi dei treni e non li segno"
SILENT_ROUTES = "potrei non trovare i percorsi, nemmeno per le lezioni"
SILENT_STRIKES = "non so più se ci sono scioperi"
SILENT_WEATHER = "non so più quando serve l'ombrello"
HEARD_AGAIN = "✅ <b>{service}</b> risponde di nuovo."

# ---------- delays ----------
DELAYS = "<b>I tuoi treni</b>, ultimi {days} giorni"
DELAYS_ROW = "{percent}% con almeno 5 min di ritardo, su {seen}"
DELAYS_CANCELLED = ("1 cancellato", "{n} cancellati")
NO_HISTORY = "Ho appena iniziato a segnare i ritardi. Riprova tra qualche giorno."
TRAIN = "Treno"

# ---------- strikes ----------
STRIKE = "🪧 <b>Sciopero {what}</b>{who}: {hours}."
STRIKE_OF = {"local": "di metro, tram e bus", "rail": "dei treni", "both": "dei mezzi"}
STRIKE_WHAT = {"local": "metro, tram e bus", "rail": "treni", "both": "mezzi pubblici"}
STRIKE_ALL_DAY = "tutto il giorno"
STRIKE_HOURS = "{n} ore, gli orari li decide l'azienda"
STRIKE_NO_HOURS = "gli orari li decide l'azienda"
STRIKE_FROM = "dalle {start} alle {end}"
STRIKE_FROM_DAY = "dalle {start} di {day} alle {end} di {last}"
STRIKE_TO_CLOSE = "dalle {start} a fine servizio"
STRIKE_AND = " e "
STRIKE_BUT = "Non sciopera: {who}."
STRIKE_SAFE = {"rail": "Garantiti i treni dei pendolari: 6–9 e 18–21, nei giorni feriali.",
               "atm": "ATM garantisce il servizio fino alle 8:45 e dalle 15 alle 18."}
STRIKES = "🪧 <b>Scioperi in arrivo</b> vicino a {city}"
NO_STRIKES = "👍 Nessuno sciopero dei mezzi in arrivo vicino a {city}."
STRIKES_SOURCE = "Dal Ministero dei Trasporti, letto alle {time}. Uno sciopero può ancora essere revocato."
STRIKES_ITALY = "Gli scioperi li conosco solo in Italia."

# ---------- the rooms of the university ----------
ROOM_FREE = "⚠️ <b>{title}</b>: alle {time} l'aula {room} risulta libera. La lezione potrebbe essere saltata o spostata."
ROOM_MOVED = "⚠️ <b>{title}</b>: alle {time} risulta in aula {other}, non in {room}."
ROOMS_EMPTY_DAY = "⚠️ Quel giorno al Politecnico risulta tutto vuoto: forse non c'è lezione."
ROOMS_BREAK = "📚 Dalle {start} alle {end} libere nell'edificio {building}: {rooms}."
ROOMS_CHECKED = "Aule controllate sul sito del Politecnico."
ROOMS = "📚 <b>Aule libere adesso</b> · {campus}, edificio {building}"
ROOM_UNTIL = "fino alle {time}"
ROOM_ALL_DAY = "fino a sera"
ROOMS_NONE = "Qui nessuna, per la prossima mezz'ora."
ROOMS_SOURCE = "Dal sito del Politecnico, letto alle {time}. Libera vuol dire non prenotata: può essere chiusa a chiave."
ROOMS_WHERE = "In quale sede del Politecnico?"
ROOMS_HOLIDAY = "Oggi in {campus} risulta tutto vuoto: probabilmente il Politecnico è chiuso."
ROOMS_NIGHT = "A quest'ora le aule sono chiuse."
B_BUILDING = "Ed. {building} · {n}"

# ---------- rain and snow ----------
RAIN = "☔ <b>Prendi l'ombrello</b>: pioggia probabile{way} ({n}%)."
SNOW = "❄️ <b>Neve probabile</b>{way} ({n}%)."
RAIN_WAY = {"go": " all'andata", "back": " al ritorno", "both": " all'andata e al ritorno"}

# ---------- places ----------
PLACES = "⭐ <b>I tuoi posti</b>\nTocca dove vuoi andare: ti dico come arrivarci adesso."
NO_PLACES = ("Qui trovi i posti dove vai spesso.\n\nChiedimi un percorso, poi tocca <b>⋯ Altro</b> e <b>⭐ Salva posto</b>: "
             "gli dai un nome corto, tipo <i>uni</i>, e puoi scrivermi <code>uni alle 9</code>.")
NAME_IT = "Come lo chiamo? Scrivi un nome corto per <b>{place}</b>, per esempio <i>uni</i>."
SAVED = "⭐ Salvato. Ora puoi scrivere <code>{name} alle 9</code>."
NOT_A_NAME = "Questo nome non va bene: scrivine uno corto, che non sia una parola che uso già."
NOT_SAVED = "Va bene, non lo salvo."
WHICH_REMOVE = "Quale tolgo?"

# ---------- cities and homes ----------
ASK_CITY = "Ora cerco vicino a <b>{city}</b>. Scrivimi la città dove ti muovi."
WHICH_CITY = "Quale «{word}»?"
NO_CITY = "Non trovo una città che si chiama «{word}». Riprova, oppure mandami la posizione."
NOWHERE = "Non riconosco questo posto. Scrivimi il nome della città."
NOW_IN = "🏙 Ora cerco vicino a <b>{city}</b>. Orari e partenze sono di lì."
LIVE_HERE = "Dal vivo: {modes}."
PLANNED_HERE = "Solo orario previsto: {modes}."
NOTHING_HERE = "⚠️ Qui non trovo mezzi in partenza: forse questa città non è coperta."
NO_HOME_HERE = "Qui non so dov'è casa."
FROM_WHERE = "Qui non so dov'è casa. Scrivi <code>partenze</code> e una fermata, oppure mandami la posizione e ritocca Partenze."
FAR_AWAY = "📍 Ricevuta: per mezz'ora parto da lì. Però sei a <b>{here}</b>, e io cerco vicino a <b>{city}</b>."
STAYING = "Va bene, resto su {city}."
KINDS = {"SUBWAY": "metro", "TRAM": "tram", "BUS": "bus", "COACH": "pullman", "FERRY": "battelli", "TRAIN": "treni"}
HOME_IS = "🏠 <b>Casa a {city}</b>: {home}"
HOME_UNKNOWN = "non me l'hai ancora detta"
HOME_POINT = "la posizione che mi hai mandato"
HOME_FAR = "Quel punto è lontano da {city}. Mandamene un altro, oppure cambia prima città con /citta."
HOME_GIVEN = "quella con cui mi hai configurato, a {walk} min a piedi dalla fermata"
ASK_HOME = "Dov'è casa a <b>{city}</b>? Mandami la posizione con 📍, oppure scrivi la via o la fermata. La salvo solo qui, sul tuo server."
HOME_SET = "🏠 Fatto: a {city} casa è <b>{home}</b>."

# ---------- settings ----------
SETTINGS = "⚙️ <b>Impostazioni</b>\n\nCittà: <b>{city}</b>\nLingua: <b>{language}</b>\nTi avviso <b>{remind} min</b> prima di uscire"
ASK_WALK = "Quanti minuti ci metti a piedi da casa alla fermata? Li conto quando ti dico a che ora uscire."
ASK_REMIND = "Quanti minuti prima di uscire ti scrivo?"
WALK_SET = "Fatto: conto {n} min a piedi da casa alla fermata."
DONE = "Fatto"

# ---------- lessons and exams: the calendar ----------
FILE_TOO_BIG = "Questo file è troppo grande per essere un calendario: arrivo a 5 MB."
FILE_ZIP = "Questo è un archivio .zip: aprilo e mandami il file <b>.ics</b> che c'è dentro."
FILE_BAD = "Non riesco a leggerlo. Mi serve un calendario in formato <b>.ics</b>: di solito si trova sotto «Esporta»."
FILE_EMPTY = "L'ho letto, ma da oggi in poi non ci sono lezioni con un'aula o un luogo.\nUn esame puoi scrivermelo: <code>esame 14 gennaio 9:00 Bovisa</code>"
FILE_FOUND = "📅 <b>Quali seguo?</b>\nTocca per aggiungere o togliere, poi conferma. Salvo solo quelle con ✅."
FILE_TAKEN = "✅ Seguo {courses}: {lessons}, dal {first} al {last}."
FILE_NOTHING = "Va bene, non seguo niente."
COURSES = ("1 corso", "{n} corsi")
LESSONS = ("1 lezione", "{n} lezioni")
CHANGED = "<b>Cambia rispetto a prima:</b>"
AND_MORE = "… e altri {n}"
NOTHING_CHANGED = "È tutto come prima."
READY = "Fatto. Alle {time} della sera prima ti mando il piano: a che ora esci, con cosa, e come torni."

# ---------- lessons and exams: where they are ----------
WHERE_IS = "📍 Dov'è {spot}?\n<i>{lesson}</i>\n\nScrivi la via o la fermata più vicina, oppure mandami quel punto con 📎 → Posizione. Te lo chiedo una volta sola."
SPOT_SET = "✅ <b>{spot}</b>: {place}."
SPOT_SKIPPED = "Va bene. Quando serve me lo dici da /lezioni."
SPOTS = "📍 <b>Edifici</b>\nTocca quello che vuoi cambiare."
NO_SPOTS = "Non ho ancora edifici da mettere sulla mappa."
ROOM = "aula {room}"
BUILDING = "l'edificio <b>{spot}</b>"

# ---------- lessons and exams: a day ----------
DAY = "🎓 <b>{day}</b>"
NO_LESSONS = "Niente lezioni {day}."
THIS_DAY = "oggi"
NEXT_DAY = "domani"
NEXT_LESSON = "La prossima: {lesson}"
NOTHING_AHEAD = "Non ho lezioni o esami in programma. Mandami un file <b>.ics</b>, oppure scrivi <code>esame 14 gennaio 9:00 Bovisa</code>."
CHANGE_BUILDING = "⚠️ Tra le {end} e le {start} cambi edificio: {n} min a piedi, e ne hai {gap}."
CHANGE_NOW = "⚠️ Alle {start} cambi edificio senza pausa in mezzo: sono circa {n} min a piedi."
CHANGE_AREA = "⚠️ Tra le {end} e le {start} cambi zona: sono circa {km} km."
DAY_GO = "<b>Esci alle {leave}</b>, arrivi alle {there}"
DAY_BACK = "<b>Per tornare</b> esci alle {leave}, a casa alle {there}"
DAY_LATE = "⚠️ Prima non si può: arrivi {n} min dopo l'inizio."
DAY_NO_SPOT = "Non so dov'è <b>{spot}</b>: dimmelo e ti dico a che ora uscire."
DAY_GUESS = "Non so dov'è <b>{spot}</b>: conto di arrivare vicino a <b>{other}</b>."
DAY_NO_HOME = "Non so da dove parti: dimmi dov'è casa e ti dico a che ora uscire."
DAY_NO_TRIP = "⚠️ Non trovo mezzi per quell'ora: gli orari potrebbero non essere ancora usciti. Controlla anche altrove."
DAY_DOWN = "⚠️ Ora non riesco a leggere gli orari. Riprova con /domani."
DAY_REMIND = "🔔 Ti scrivo {n} min prima di uscire."
DAY_OFF = "🚫 {day}: va bene, non ti scrivo."
DAY_ON = "Va bene, ti scrivo."
WEEK = "📅 <b>I prossimi giorni</b>"
WEEK_STRIKE = "🪧 sciopero: {who}"
BACK_HOME = "Ritorno"
LEAVE_MOVED = "🔄 <b>Cambio di programma: esci alle {new}</b>, non alle {old}."

# ---------- lessons and exams: by hand, and the settings ----------
EXAM_WORDS = ("esame", "appello", "parziale")
EXAM = "Esame"
EXAM_WHEN = "🎓 Quando è? Per esempio <code>14 gennaio alle 9</code>"
EXAM_WHERE = "🎓 Dov'è? Scrivi una via, una fermata o una zona."
EXAM_HOUR = "🎓 {day}: a che ora è? Scrivila, per esempio <code>9:00</code>"
EXAM_SAVED = "🎓 Segnato: {lesson}"
EXAM_PLAN = "La sera prima ti dico a che ora uscire."
EXAM_DROPPED = "Tolto: {lesson}"
CARD = "🎓 <b>Lezioni ed esami</b>"
CARD_LESSONS = "Dal calendario: {courses}, {lessons} fino al {last}"
CARD_EXAMS = "Esami:"
CARD_RULES = "Il piano arriva alle {time} della sera prima. Conto di arrivare {early} min prima dell'inizio."
CARD_LOST = "⚠️ Non so dov'è: {spots}"
PAUSED = "⏸ In pausa fino al {day}: non ti scrivo per lezioni ed esami."
PAUSED_LONG = "⏸ In pausa: non ti scrivo per lezioni ed esami finché non tocchi Riprendi."
RESUMED = "▶️ Riprendo a scriverti."
ASK_PAUSE = "Per quanto non ti scrivo? Puoi anche scrivere <code>/pausa 7 gennaio</code>."
ASK_EARLY = "Quanti minuti prima dell'inizio vuoi arrivare?"
FORGET_LESSONS = "Dimentico tutte le lezioni del calendario? Gli esami scritti a mano restano."
