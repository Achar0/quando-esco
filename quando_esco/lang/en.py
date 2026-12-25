"""English. Words in {braces} are filled in by texts.py: they can move, not change."""
NAME = "English"
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

# ---------- commands: what it does: (name, description in Telegram's menu) ----------
COMMANDS = {
    "departures": ("departures", "What leaves near here"),
    "places": ("places", "Your saved places"),
    "tomorrow": ("tomorrow", "Tomorrow's lessons, and when you leave"),
    "week": ("week", "Lessons and exams of the next days"),
    "lessons": ("lessons", "Calendar, exams, buildings, pause"),
    "trip": ("trip", "The trip I'm following"),
    "delays": ("delays", "How your trains are doing"),
    "strikes": ("strikes", "Public transport strikes ahead, in Italy"),
    "rooms": ("rooms", "Free rooms now, at Politecnico di Milano"),
    "city": ("city", "Change city"),
    "settings": ("settings", "City, home, language, reminders"),
    "help": ("help", "What you can ask me"),
}
SHORTCUTS = {"home": "home", "stop": "stop", "language": "language", "today": "today", "pause": "pause"}      # they work, but aren't in the menu
CHANGE_CITY = ("change city", "another city", "switch city")
HELLO = ("hi", "hello", "hey", "good morning", "good afternoon", "good evening")
THANKS = ("thanks", "thank you", "thanks a lot", "ok thanks", "perfect", "great", "cool", "ok")
STRIKE_WORDS = ("strike", "strikes")
ROOM_WORDS = ("free rooms", "free room", "empty rooms", "where to study")

# ---------- the four buttons under the text field ----------
MENU_HOME = "🏠 Home"
MENU_DEPARTURES = "🚉 Departures"
MENU_HERE = "📍 Leave from here"
MENU_PLACES = "⭐ Places"
HINT = "Navigli at 8pm"

# ---------- buttons under the answers ----------
B_FOLLOW = "🔔 Remind me"
B_STOP = "🔕 Stop reminders"
B_OTHERS = "🔀 Other routes"
B_LAST = "🌙 Last ride back"
B_MORE = "⋯ More"
B_HOUR = "🕗 Change time"
B_REFRESH = "🔄 Refresh"
B_SAVE = "⭐ Save place"
B_WRONG = "📍 Wrong place"
B_ROAD = "🚌 Trams and buses"
B_RAIL = "🚇 Everything else"
B_BACK = "⬅️ Back"
B_NOW = "Now"
B_TODAY = "Today"
B_TOMORROW = "Tomorrow"
B_CANCEL = "Cancel"
B_RETRY = "🔄 Try again"
B_REMOVE = "✏️ Remove a place"
B_CITY = "🏙 City"
B_LANGUAGE = "🌐 Language"
B_HOME = "🏠 Home"
B_SET_HOME = "🏠 Tell me where home is"
B_CHANGE_HOME = "📍 Change home"
B_FORGET_HOME = "🗑 Forget it"
B_GO_TO_CITY = "🏙 Switch to {city}"
B_STAY_HERE = "Stay with {city}"
B_WALK = "🚶 Walking time"
B_REMIND = "⏰ Reminder"
B_GO = "🚶 Way there"
B_BACK_HOME = "🏠 Way back"
B_NOT_GOING = "🚫 I'm not going"
B_GOING = "↩️ I'm going"
B_TAKE = "✅ Follow these"
B_ALL = "Show the other {n}"
B_WEEK = "📅 Next days"
B_SPOTS = "📍 Buildings"
B_TELL_SPOT = "📍 I'll tell you where"
B_SEARCH_SPOT = "🔎 Search this address"
B_LIKE_SPOT = "Same as {spot}"
B_SKIP = "Skip"
B_EARLY = "⏱ Be early"
B_PAUSE = "⏸ Pause"
B_RESUME = "▶️ Resume"
B_FORGET_LESSONS = "🗑 Forget the calendar"
B_FORGET_EXAM = "🗑 Remove an exam"
B_REALLY = "Yes, forget it"
B_DROP = "🗑 Remove"
B_WEEKS = ("1 week", "2 weeks")
B_UNTIL_I_SAY = "Until I say so"

# ---------- hello ----------
ASK_LANGUAGE = "Which language do you prefer?"
HELP = """<b>Tell me where you're going and when.</b>

<code>Navigli at 8pm</code>
<code>from Duomo to Isola at half past nine</code>
<code>Bovisa tomorrow morning at 9</code>

After that a few words are enough: <code>at 10</code> plans the same trip for another time, <code>from Cadorna</code> starts it from there.

With <b>🔔 Remind me</b> I write to you before you leave, and if your train gets delayed.

<b>Lessons and exams:</b> send me your calendar (an <b>.ics</b> file), or write <code>exam 14 January 9:00 Bovisa</code>. The evening before I'll tell you when to leave.

I search near your city: change it with /city.

The four buttons below are for everyday things. The rest is in the / menu."""
SPEAKS = "From now on I'll answer in English. You can still write to me in the other languages I know: I'll understand."
HI = "Hi! Where are we going?"
YOU_ARE_WELCOME = "You're welcome! Have a good trip 👋"

# ---------- something is missing or wrong ----------
SORRY = "Something went wrong on my side. Try again in a minute."
DOWN = "😕 {service} isn't answering."
OLD = "That's an old answer: tell me again where you're going."
WHERE_TO = "Where do you want to go?"
WHERE_TO_AT = "{time}, got it. Where do you want to go?"
WHERE_FROM = "Where are you leaving from? Write it, or tap <b>📍 Leave from here</b>."
WHAT_TIME = "<b>{place}</b>{day}: what time do you want to be there?\nTap an hour or write it, for example <code>20:30</code>"
BAD_TIME = "That time doesn't exist. Write it like this: <code>20:30</code>"
BAD_DAY = "That day doesn't exist, or it's too far away. Write it like this: <code>14 January at 9</code>"
PAST = "That time has already passed."
SAME_PLACE = "You'd be leaving from the place you're going to."
NOT_FOUND = "I can't find “{word}” near {city}. Try a stop, a street or a neighbourhood.\nAre you somewhere else? /city"
WHICH = "Which “{word}”? I'll remember it for next time."
ONLY_PLACE = "I can't find other places with this name. Try adding the street or the town."
NO_TRIP = "I can't find a way from {a} to {b} at that time."
NOT_OUT_YET = "For days far ahead the timetable may not be out yet: try again later."
FIRST_RIDE = "The first ride I can see leaves{day} at {time}: the timetable of the day you asked for may be missing."
NO_TIMETABLE = "⚠️ I can't see any ride at your home stop{day}: the timetable may not be out yet. Check somewhere else too."
EARLY = {(12, 25): "⚠️ On Christmas Day ATM runs only from about 7:00 to 19:30, and there are no night buses.",
         (5, 1): "⚠️ On 1 May ATM runs only from about 7:00 to 19:30, and there are no night buses."}
NO_LAST = "I can't find a last ride for that night."
GOT_POSITION = "📍 Got it: for half an hour I'll start from there. Where do you want to go?"

# ---------- a trip ----------
AT_HOME = "Home"
HERE = "Your position"
LEAVE_NOW = "🏃 Leave now"
LEAVE = "Leave{day} at {time}"
IN_MINUTES = "in {n} min"
ARRIVE = "You arrive{day} at <b>{time}</b>"
TODAY = ""
TOMORROW = " tomorrow"
LATE_TONIGHT = " tonight"
ON_DAY = " on {weekday} {date}"
LONG = "{n} min"
HOURS = "{h} h {n} min"
CHANGES = ("direct", "1 change", "{n} changes")
WALK = "{n} min walk"
ONLY_WALK = "on foot"
TOWARDS = "towards {place}"
MODES = {"SUBWAY": "Metro {line}", "TRAM": "Tram {line}", "BUS": "Bus {line}", "COACH": "Coach {line}", "FERRY": "Ferry {line}",
         "FUNICULAR": "Funicular {line}"}
ON_TIME = "on time"
LATE = "+{n} min"
SOURCES = "{late}, {n} sources"
BETWEEN = "between +{low} and +{high} min"
MAYBE_CANCELLED = "⚠️ maybe cancelled"
PLATFORM = "platform {track}"
SEEN = "seen by satellite, passes at {times}"
UNKNOWN = "delay not known yet"
CANCELLED = "❌ cancelled"
USUAL = "usually {delay}"
MISSED = "⚠️ With these delays you may miss the change."
RIDE_CANCELLED = "⚠️ A ride on this route is cancelled."
LATE_THERE = "⚠️ You arrive {n} min after {time}."
DOUBT = "⚠️ The sources don't say the same thing: check the departure board. For changes I count the longer delay."
UNLISTED = "⚠️ ViaggiaTreno doesn't know {line}: it may not run today."
TOO_EARLY = "Timetable only: any delays are known shortly before."
NO_LIVE = "Timetable only: I have no live delays for these."
SOME_LIVE = "Where no delay is written, it's the timetable only."
CHECKED = "Delays read at {time}."
LOCAL_TIMES = "Each time is the local one."
FROM_LAST = "Starting from {place}, where you should be at {time}."
FROM_THERE = "Starting from {place}, the last place you were going to. If you're somewhere else, tap 📍 <b>Leave from here</b>."
TOO_LATE = "You can't make it by {time}. This is the earliest:"
OTHERS = "<b>Other routes</b>\n{a} → {b}\n\nTap the one you want to see."
LAST = "🌙 <b>The last ride back</b>, not counting night buses"

# ---------- following a trip ----------
WILL_WRITE = "🔔 I'll write to you at {time}, {n} min before you leave"
WILL_WATCH = "🔔 I'm following this trip"
AND_CHANGES = ", and if anything changes."
NO_CHANGES = ". I have no live delays for these right now."
FOLLOWING = "Done, I'll let you know."
STOPPED = "OK, no more reminders."
NOT_FOLLOWING = "I'm not following any trip. Ask me for a route and tap <b>🔔 Remind me</b>."
REMINDER = "⏰ <b>Leave in {n} minutes</b>, at {time}."
RIDE_OF = "{line} at {time}: {late}"
LOST_CHANGE = "⚠️ You'll miss the change."
NEW_ARRIVAL = "You arrive at <b>{time}</b>."
INSTEAD = "Try this instead:"
NO_INSTEAD = "I can't find an alternative. Tap <b>📍 Leave from here</b> and tell me where you're going."

# ---------- departures ----------
NEAR = "<b>Departures near {place}</b>, from {time}"
NEAR_HOME = "<b>Departures near home</b>, from {time}"
NEAR_YOU = "<b>Departures near you</b>, from {time}"
NO_DEPARTURES = "Nothing leaves in the next few hours."
MARKS = "✓ on time. No mark means it's the timetable only."
ONLY_FIRST = "These are the {n} lines that leave first."
NO_DELAYS_NOW = "One of the sources of delays isn't answering."
SILENT = "😕 <b>{service}</b> hasn't answered for two days: {so}. If it's still like this in a few days, the bot needs an update."
SILENT_TRAINS = "I can't see how late the trains are, and I'm not writing it down"
SILENT_ROUTES = "I may not find routes, not even for your lessons"
SILENT_STRIKES = "I no longer know about strikes"
SILENT_WEATHER = "I no longer know when you need an umbrella"
HEARD_AGAIN = "✅ <b>{service}</b> answers again."

# ---------- delays ----------
DELAYS = "<b>Your trains</b>, last {days} days"
DELAYS_ROW = "{percent}% at least 5 min late, out of {seen}"
DELAYS_CANCELLED = ("1 cancelled", "{n} cancelled")
NO_HISTORY = "I've only just started writing down delays. Try again in a few days."
TRAIN = "Train"

# ---------- strikes ----------
STRIKE = "🪧 <b>{what} strike</b>{who}: {hours}."
STRIKE_OF = {"local": "Metro, tram and bus", "rail": "Train", "both": "Public transport"}
STRIKE_WHAT = {"local": "metro, trams and buses", "rail": "trains", "both": "public transport"}
STRIKE_ALL_DAY = "all day"
STRIKE_HOURS = "{n} hours, the company decides which"
STRIKE_NO_HOURS = "the company decides the hours"
STRIKE_FROM = "from {start} to {end}"
STRIKE_FROM_DAY = "from {start} on {day} to {end} on {last}"
STRIKE_TO_CLOSE = "from {start} to the last run"
STRIKE_AND = " and "
STRIKE_BUT = "Not on strike: {who}."
STRIKE_SAFE = {"rail": "Commuter trains are guaranteed 6–9 and 18–21, on working days.",
               "atm": "ATM guarantees the service until 8:45 and from 15 to 18."}
STRIKES = "🪧 <b>Strikes ahead</b> near {city}"
NO_STRIKES = "👍 No public transport strikes ahead near {city}."
STRIKES_SOURCE = "From the Italian Ministry of Transport, read at {time}. A strike can still be called off."
STRIKES_ITALY = "I only know about strikes in Italy."

# ---------- the rooms of the university ----------
ROOM_FREE = "⚠️ <b>{title}</b>: at {time} room {room} looks free. The lesson may be cancelled or somewhere else."
ROOM_MOVED = "⚠️ <b>{title}</b>: at {time} it seems to be in room {other}, not in {room}."
ROOMS_EMPTY_DAY = "⚠️ The Politecnico looks completely empty that day: maybe there are no lessons."
ROOMS_BREAK = "📚 From {start} to {end}, free in building {building}: {rooms}."
ROOMS_CHECKED = "Rooms checked on the Politecnico's website."
ROOMS = "📚 <b>Free rooms now</b> · {campus}, building {building}"
ROOM_UNTIL = "until {time}"
ROOM_ALL_DAY = "until the evening"
ROOMS_NONE = "None here, for the next half hour."
ROOMS_SOURCE = "From the Politecnico's website, read at {time}. Free means not booked: it may be locked."
ROOMS_WHERE = "Which campus of the Politecnico?"
ROOMS_HOLIDAY = "Everything looks empty in {campus} today: the Politecnico is probably closed."
ROOMS_NIGHT = "The rooms are closed at this hour."
B_BUILDING = "Bldg {building} · {n}"

# ---------- rain and snow ----------
RAIN = "☔ <b>Take an umbrella</b>: rain is likely{way} ({n}%)."
SNOW = "❄️ <b>Snow is likely</b>{way} ({n}%)."
RAIN_WAY = {"go": " on the way there", "back": " on the way back", "both": " both ways"}

# ---------- places ----------
PLACES = "⭐ <b>Your places</b>\nTap where you want to go: I'll tell you how to get there now."
NO_PLACES = ("The places you often go to live here.\n\nAsk me for a route, then tap <b>⋯ More</b> and <b>⭐ Save place</b>: "
             "give it a short name, like <i>uni</i>, and you can write <code>uni at 9</code>.")
NAME_IT = "What should I call it? Write a short name for <b>{place}</b>, for example <i>uni</i>."
SAVED = "⭐ Saved. Now you can write <code>{name} at 9</code>."
NOT_A_NAME = "That name won't work: write a short one that isn't a word I already use."
NOT_SAVED = "OK, I won't save it."
WHICH_REMOVE = "Which one should I remove?"

# ---------- cities and homes ----------
ASK_CITY = "Right now I search near <b>{city}</b>. Write the city you're getting around in."
WHICH_CITY = "Which “{word}”?"
NO_CITY = "I can't find a city called “{word}”. Try again, or send me your position."
NOWHERE = "I don't recognise this place. Write me the name of the city."
NOW_IN = "🏙 Now I search near <b>{city}</b>. Times and departures are the ones there."
LIVE_HERE = "Live: {modes}."
PLANNED_HERE = "Timetable only: {modes}."
NOTHING_HERE = "⚠️ I can't find anything leaving here: this city may not be covered."
NO_HOME_HERE = "I don't know where home is here."
FROM_WHERE = "I don't know where home is here. Write <code>departures</code> and a stop, or send me your position and tap Departures again."
FAR_AWAY = "📍 Got it: for half an hour I'll start from there. But you're in <b>{here}</b>, and I search near <b>{city}</b>."
STAYING = "OK, staying with {city}."
KINDS = {"SUBWAY": "metro", "TRAM": "trams", "BUS": "buses", "COACH": "coaches", "FERRY": "ferries", "TRAIN": "trains"}
HOME_IS = "🏠 <b>Home in {city}</b>: {home}"
HOME_UNKNOWN = "you haven't told me yet"
HOME_POINT = "the position you sent me"
HOME_FAR = "That point is far from {city}. Send me another one, or change city first with /city."
HOME_GIVEN = "the one I was set up with, {walk} min on foot from the stop"
ASK_HOME = "Where is home in <b>{city}</b>? Send me your position with 📍, or write the street or the stop. I only save it here, on your server."
HOME_SET = "🏠 Done: in {city} home is <b>{home}</b>."

# ---------- settings ----------
SETTINGS = "⚙️ <b>Settings</b>\n\nCity: <b>{city}</b>\nLanguage: <b>{language}</b>\nI write to you <b>{remind} min</b> before you leave"
ASK_WALK = "How many minutes does it take you to walk from home to the stop? I count them when I tell you when to leave."
ASK_REMIND = "How many minutes before you leave should I write to you?"
WALK_SET = "Done: I count {n} min on foot from home to the stop."
DONE = "Done"

# ---------- lessons and exams: the calendar ----------
FILE_TOO_BIG = "This file is too big to be a calendar: I stop at 5 MB."
FILE_ZIP = "This is a .zip archive: open it and send me the <b>.ics</b> file inside."
FILE_BAD = "I can't read this. I need a calendar in the <b>.ics</b> format: it's usually under “Export”."
FILE_EMPTY = "I read it, but from today on there are no lessons with a room or a place.\nYou can write me an exam: <code>exam 14 January 9:00 Bovisa</code>"
FILE_FOUND = "📅 <b>Which ones do I follow?</b>\nTap to add or remove, then confirm. I only save the ones with ✅."
FILE_TAKEN = "✅ I'm following {courses}: {lessons}, from {first} to {last}."
FILE_NOTHING = "All right, I'm not following anything."
COURSES = ("1 course", "{n} courses")
LESSONS = ("1 lesson", "{n} lessons")
CHANGED = "<b>What changes from before:</b>"
AND_MORE = "… and {n} more"
NOTHING_CHANGED = "Everything is the same as before."
READY = "Done. At {time} the evening before I'll send you the plan: when to leave, how to go, and how to get back."

# ---------- lessons and exams: where they are ----------
WHERE_IS = "📍 Where is {spot}?\n<i>{lesson}</i>\n\nWrite the street or the nearest stop, or send me that point with 📎 → Location. I only ask once."
SPOT_SET = "✅ <b>{spot}</b>: {place}."
SPOT_SKIPPED = "All right. You can tell me later from /lessons."
SPOTS = "📍 <b>Buildings</b>\nTap the one you want to change."
NO_SPOTS = "I have no buildings to put on the map yet."
ROOM = "room {room}"
BUILDING = "building <b>{spot}</b>"

# ---------- lessons and exams: a day ----------
DAY = "🎓 <b>{day}</b>"
NO_LESSONS = "No lessons {day}."
THIS_DAY = "today"
NEXT_DAY = "tomorrow"
NEXT_LESSON = "The next one: {lesson}"
NOTHING_AHEAD = "I have no lessons or exams ahead. Send me an <b>.ics</b> file, or write <code>exam 14 January 9:00 Bovisa</code>."
CHANGE_BUILDING = "⚠️ Between {end} and {start} you change building: {n} min on foot, and you have {gap}."
CHANGE_NOW = "⚠️ At {start} you change building with no break: it's about {n} min on foot."
CHANGE_AREA = "⚠️ Between {end} and {start} you change area: it's about {km} km."
DAY_GO = "<b>Leave at {leave}</b>, you get there at {there}"
DAY_BACK = "<b>To get back</b> leave at {leave}, home at {there}"
DAY_LATE = "⚠️ There's nothing earlier: you get there {n} min after the start."
DAY_NO_SPOT = "I don't know where <b>{spot}</b> is: tell me, and I'll tell you when to leave."
DAY_GUESS = "I don't know where <b>{spot}</b> is: I'm counting on getting near <b>{other}</b>."
DAY_NO_HOME = "I don't know where you start from: tell me where home is, and I'll tell you when to leave."
DAY_NO_TRIP = "⚠️ I can't find a way for that time: the timetable may not be out yet. Check somewhere else too."
DAY_DOWN = "⚠️ I can't read the timetables right now. Try again with /tomorrow."
DAY_REMIND = "🔔 I'll write to you {n} min before you leave."
DAY_OFF = "🚫 {day}: all right, I won't write to you."
DAY_ON = "All right, I'll write to you."
WEEK = "📅 <b>The next days</b>"
WEEK_STRIKE = "🪧 strike: {who}"
BACK_HOME = "Way back"
LEAVE_MOVED = "🔄 <b>Change of plan: leave at {new}</b>, not at {old}."

# ---------- lessons and exams: by hand, and the settings ----------
EXAM_WORDS = ("exam", "midterm")
EXAM = "Exam"
EXAM_WHEN = "🎓 When is it? For example <code>14 January at 9</code>"
EXAM_WHERE = "🎓 Where is it? Write a street, a stop or an area."
EXAM_HOUR = "🎓 {day}: what time is it? Write it, for example <code>9:00</code>"
EXAM_SAVED = "🎓 Noted: {lesson}"
EXAM_PLAN = "The evening before I'll tell you when to leave."
EXAM_DROPPED = "Removed: {lesson}"
CARD = "🎓 <b>Lessons and exams</b>"
CARD_LESSONS = "From the calendar: {courses}, {lessons} until {last}"
CARD_EXAMS = "Exams:"
CARD_RULES = "The plan comes at {time} the evening before. I count on being there {early} min before the start."
CARD_LOST = "⚠️ I don't know where these are: {spots}"
PAUSED = "⏸ Paused until {day}: I won't write to you about lessons and exams."
PAUSED_LONG = "⏸ Paused: I won't write to you about lessons and exams until you tap Resume."
RESUMED = "▶️ I'll write to you again."
ASK_PAUSE = "For how long should I be quiet? You can also write <code>/pause 7 January</code>."
ASK_EARLY = "How many minutes before the start do you want to be there?"
FORGET_LESSONS = "Do I forget all the lessons of the calendar? Exams written by hand stay."
