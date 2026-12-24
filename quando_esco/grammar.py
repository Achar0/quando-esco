from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Grammar:
    # Leading chat connectors and greetings dropped before a bare time or place
    connectors: re.Pattern[str]
    # Relative elapsed time ("tra 20 minuti", "in half an hour"); groups: half, one_hour, mins, hours
    relative: re.Pattern[str]
    # Words meaning the given time is departure rather than arrival ("parto", "leaving")
    leave: re.Pattern[str]
    # Day expression with optional part of day ("domani sera", "on Saturday"); groups: day, weekday, part
    day: re.Pattern[str]
    # Standalone part of day ("di mattina", "in the evening"); group: part
    part: re.Pattern[str]
    # Day phrase -> offset in days from today (0=today, 1=tomorrow, 2=day after tomorrow)
    day_offsets: dict[str, int]
    # Weekday name -> weekday index (0=Monday .. 6=Sunday)
    weekdays: dict[str, int]
    # Day or part-of-day phrase -> "am" or "pm"
    parts: dict[str, str]
    # Named clock time ("a mezzanotte", "at noon"); group: name
    named_time: re.Pattern[str]
    # Named clock time -> 24-hour clock hour (0 or 12)
    named_hours: dict[str, int]
    # Cued or meridiem-tagged clock times tried in order; groups: hour, minute, add, sub, ampm
    clock_times: tuple[re.Pattern[str], ...]
    # Spoken hour word -> integer 1..12
    hour_words: dict[str, int]
    # Spoken minute or fraction phrase -> integer minutes
    minute_words: dict[str, int]
    # Explicit "from origin to dest" split; groups: origin, dest
    from_to: re.Pattern[str]
    # Optional "dest from origin" split (None if "from" appears inside local place names); groups: dest, origin
    dest_from: re.Pattern[str] | None
    # Only the starting place ("da Duomo"); group: origin
    only_from: re.Pattern[str]
    # Leading intent fillers stripped from a place ("devo andare", "how do I get")
    filler: re.Pattern[str]
    # Optional leading zone/area prefix stripped from a place ("in zona", "zona")
    zone: re.Pattern[str] | None
    # Leading directional prepositions and articles stripped from a place ("ai", "to the", "for")
    prep: re.Pattern[str]
    # Full match for a cleaned place meaning home ("casa", "home")
    home: re.Pattern[str]


_IT_HOURS = "una|due|tre|quattro|cinque|sei|sette|otto|nove|dieci|undici|dodici"
_IT_MINS = (
    r"un\s+quarto|tre\s+quarti|mezza|mezzo|"
    r"cinque|dieci|quindici|venti|venticinque|trenta|quaranta|quarantacinque|cinquanta|\d{1,2}"
)

_EN_HOURS = "one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve"
_EN_MINS = r"half|quarter|five|ten|fifteen|twenty[- ]five|twenty|\d{1,2}"

ITALIAN = Grammar(
    connectors=re.compile(
        r"^(?:ciao|salve|buongiorno|buonasera|ehi|hey|ok|allora|invece|ed|e)(?:[\s,;:]+|$)",
        re.I,
    ),
    relative=re.compile(
        r"\b(?:tra|fra)\s+(?:"
        r"(?P<half>mezz['’]?\s*ora)"
        r"|(?P<one_hour>un['’]?\s*ora)"
        r"|(?P<mins>\d+)\s*(?:minuti|minuto|min)"
        r"|(?P<hours>\d+)\s*(?:ore|ora)"
        r")\b",
        re.I,
    ),
    leave=re.compile(r"\b(?:parto|partendo|partiamo|esco|uscendo|usciamo)\b", re.I),
    day=re.compile(
        r"\b(?:"
        r"(?P<day>dopodomani|domani|oggi|stasera|stamattina|stamani|questa\s+sera|questa\s+mattina|questo\s+pomeriggio)"
        r"|(?P<weekday>luned[iì]|marted[iì]|mercoled[iì]|gioved[iì]|venerd[iì]|sabato|domenica)"
        r")(?:\s+(?P<part>mattina|pomeriggio|sera|notte))?\b",
        re.I,
    ),
    part=re.compile(r"\b(?:di|del|della)\s+(?P<part>mattina|mattino|pomeriggio|sera|notte)\b", re.I),
    day_offsets={
        "oggi": 0,
        "stasera": 0,
        "stamattina": 0,
        "stamani": 0,
        "questa sera": 0,
        "questa mattina": 0,
        "questo pomeriggio": 0,
        "domani": 1,
        "dopodomani": 2,
    },
    weekdays={
        "lunedi": 0,
        "lunedì": 0,
        "martedi": 1,
        "martedì": 1,
        "mercoledi": 2,
        "mercoledì": 2,
        "giovedi": 3,
        "giovedì": 3,
        "venerdi": 4,
        "venerdì": 4,
        "sabato": 5,
        "domenica": 6,
    },
    parts={
        "mattina": "am",
        "mattino": "am",
        "notte": "am",
        "stamattina": "am",
        "stamani": "am",
        "questa mattina": "am",
        "pomeriggio": "pm",
        "sera": "pm",
        "stasera": "pm",
        "questa sera": "pm",
        "questo pomeriggio": "pm",
    },
    named_time=re.compile(
        r"\b(?:(?:alle|a|ore|per\s+le|entro\s+le|verso\s+le)\s+)?(?P<name>mezzanotte|mezzogiorno)\b",
        re.I,
    ),
    named_hours={"mezzanotte": 0, "mezzogiorno": 12},
    clock_times=(
        # Guard against Milan place names like "alle Cinque Giornate" / "alle 5 giornate" / "alle Cinque Vie"
        re.compile(
            r"\b(?:(?:alle\s+ore|alle|ore|per\s+le|entro\s+le|verso\s+le)\s+|all['’]\s*)"
            rf"(?P<hour>\d{{1,2}}|{_IT_HOURS})(?!\s+(?:giornate|vie)\b)"
            rf"(?:[:.,](?P<minute>\d{{2}})|\s+e\s+(?P<add>{_IT_MINS})|\s+meno\s+(?P<sub>{_IT_MINS}))?\b",
            re.I,
        ),
    ),
    hour_words={
        "una": 1,
        "due": 2,
        "tre": 3,
        "quattro": 4,
        "cinque": 5,
        "sei": 6,
        "sette": 7,
        "otto": 8,
        "nove": 9,
        "dieci": 10,
        "undici": 11,
        "dodici": 12,
    },
    minute_words={
        "cinque": 5,
        "dieci": 10,
        "un quarto": 15,
        "quindici": 15,
        "venti": 20,
        "venticinque": 25,
        "mezza": 30,
        "mezzo": 30,
        "trenta": 30,
        "quaranta": 40,
        "tre quarti": 45,
        "quarantacinque": 45,
        "cinquanta": 50,
    },
    from_to=re.compile(
        r"^da\s+(?P<origin>.+?)\s+(?:ai|al|alla|all['’]|alle|agli|a|in|per|verso)\s+(?P<dest>.+)$",
        re.I,
    ),
    # "da" appears inside street names like "Via Leonardo da Vinci", so no "dest da origin" rule
    dest_from=None,
    only_from=re.compile(r"^da\s+(?P<origin>.+)$", re.I),
    filler=re.compile(
        r"^(?:(?:devo|voglio|vorrei|dobbiamo|vogliamo)\s+(?:andare|arrivare|essere|tornare)|come\s+(?:arrivo|vado|torno|si\s+arriva|si\s+va)"
        r"|portami|torno|torniamo|tornare|andare|arrivare|andiamo|vado)\s+",
        re.I,
    ),
    zone=re.compile(r"^(?:in\s+zona|zona)\s+", re.I),
    prep=re.compile(r"^(?:ai|al|alla|all['’]|alle|agli|a|in|per|verso)\s+", re.I),
    home=re.compile(r"^casa$", re.I),
)

ENGLISH = Grammar(
    connectors=re.compile(
        r"^(?:what\s+about|how\s+about|hello|hey|hi|okay|ok|well|and)(?:[\s,;:]+|$)",
        re.I,
    ),
    relative=re.compile(
        r"\bin\s+(?:"
        r"(?P<half>half\s+an\s+hour)"
        r"|(?P<one_hour>an?\s+hour)"
        r"|(?P<mins>\d+)\s*(?:minutes|minute|mins|min)"
        r"|(?P<hours>\d+)\s*(?:hours|hour|hrs|hr)"
        r")\b",
        re.I,
    ),
    leave=re.compile(r"\b(?:(?:i|we)\s+leave|leave|leaving|departing)\b", re.I),
    day=re.compile(
        r"\b(?:"
        r"(?P<day>tomorrow|today|tonight|this\s+evening|this\s+morning|this\s+afternoon)"
        r"|(?:on\s+)?(?P<weekday>monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
        r")(?:\s+(?P<part>morning|afternoon|evening|night))?\b",
        re.I,
    ),
    part=re.compile(
        r"\b(?P<part>in\s+the\s+morning|in\s+the\s+afternoon|in\s+the\s+evening|at\s+night)\b",
        re.I,
    ),
    day_offsets={
        "today": 0,
        "tonight": 0,
        "this evening": 0,
        "this morning": 0,
        "this afternoon": 0,
        "tomorrow": 1,
    },
    weekdays={
        "monday": 0,
        "tuesday": 1,
        "wednesday": 2,
        "thursday": 3,
        "friday": 4,
        "saturday": 5,
        "sunday": 6,
    },
    parts={
        "morning": "am",
        "this morning": "am",
        "in the morning": "am",
        "afternoon": "pm",
        "this afternoon": "pm",
        "in the afternoon": "pm",
        "evening": "pm",
        "this evening": "pm",
        "in the evening": "pm",
        "night": "pm",
        "tonight": "pm",
        "at night": "pm",
    },
    named_time=re.compile(r"\b(?:(?:at|by|around)\s+)?(?P<name>midnight|noon|midday)\b", re.I),
    named_hours={"midnight": 0, "noon": 12, "midday": 12},
    clock_times=(
        # "at half past 8", "at a quarter to 9", "at ten to nine"
        re.compile(
            rf"\b(?:at|by|around)\s+(?:(?:a\s+)?(?P<add>{_EN_MINS})\s+past|(?:a\s+)?(?P<sub>{_EN_MINS})\s+to)\s+"
            rf"(?P<hour>\d{{1,2}}|{_EN_HOURS})(?:\s*(?P<ampm>am|pm))?\b",
            re.I,
        ),
        # "at 8", "at 8:30pm", "at 9 o'clock", "at eight"
        re.compile(
            rf"\b(?:at|by|around)\s+(?P<hour>\d{{1,2}}|{_EN_HOURS})(?!\s+(?:giornate|vie)\b)"
            r"(?::(?P<minute>\d{2}))?(?:\s*o['’]clock|\s*(?P<ampm>am|pm))?\b",
            re.I,
        ),
        # Uncued explicit am/pm ("Navigli 8 pm", "9pm")
        re.compile(r"\b(?P<hour>\d{1,2})(?::(?P<minute>\d{2}))?\s*(?P<ampm>am|pm)\b", re.I),
    ),
    hour_words={
        "one": 1,
        "two": 2,
        "three": 3,
        "four": 4,
        "five": 5,
        "six": 6,
        "seven": 7,
        "eight": 8,
        "nine": 9,
        "ten": 10,
        "eleven": 11,
        "twelve": 12,
    },
    minute_words={
        "five": 5,
        "ten": 10,
        "quarter": 15,
        "fifteen": 15,
        "twenty": 20,
        "twenty-five": 25,
        "twenty five": 25,
        "half": 30,
    },
    from_to=re.compile(r"^from\s+(?P<origin>.+?)\s+to\s+(?P<dest>.+)$", re.I),
    dest_from=re.compile(r"^(?P<dest>.+?)\s+from\s+(?P<origin>.+)$", re.I),
    only_from=re.compile(r"^from\s+(?P<origin>.+)$", re.I),
    filler=re.compile(
        r"^(?:how\s+(?:do\s+i|can\s+i|to)\s+(?:get|go)|(?:i|we)\s+(?:need|want|have)\s+to\s+(?:be|go|get)|i['’]d\s+like\s+to\s+go"
        r"|(?:i['’]m|we['’]re)\s+going|(?:take|get)\s+(?:me|us)|going|go|get)\s+",
        re.I,
    ),
    zone=None,
    prep=re.compile(r"^(?:to\s+the|to|at|for|in)\s+", re.I),
    home=re.compile(r"^home$", re.I),
)

GRAMMARS: dict[str, Grammar] = {"it": ITALIAN, "en": ENGLISH}
