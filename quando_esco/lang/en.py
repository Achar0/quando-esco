"""English. Words in {braces} are filled in by texts.py: they can move, not change."""
NAME = "English"
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

# ---------- commands: what it does: (name, description in Telegram's menu) ----------
COMMANDS = {
    "departures": ("departures", "What leaves near here"),
    "places": ("places", "Your saved places"),
    "trip": ("trip", "The trip I'm following"),
    "delays": ("delays", "How your trains are doing"),
    "city": ("city", "Change city"),
    "settings": ("settings", "City, home, language, reminders"),
    "help": ("help", "What you can ask me"),
}
SHORTCUTS = {"home": "home", "stop": "stop", "language": "language"}      # they work, but aren't in the menu
CHANGE_CITY = ("change city", "another city", "switch city")
HELLO = ("hi", "hello", "hey", "good morning", "good afternoon", "good evening")
THANKS = ("thanks", "thank you", "thanks a lot", "ok thanks", "perfect", "great", "cool", "ok")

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

# ---------- hello ----------
ASK_LANGUAGE = "Which language do you prefer?"
HELP = """<b>Tell me where you're going and when.</b>

<code>Navigli at 8pm</code>
<code>from Duomo to Isola at half past nine</code>
<code>Bovisa tomorrow morning at 9</code>

After that a few words are enough: <code>at 10</code> plans the same trip for another time, <code>from Cadorna</code> starts it from there.

With <b>🔔 Remind me</b> I write to you before you leave, and if your train gets delayed.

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
PAST = "That time has already passed."
SAME_PLACE = "You'd be leaving from the place you're going to."
NOT_FOUND = "I can't find “{word}” near {city}. Try a stop, a street or a neighbourhood.\nAre you somewhere else? /city"
WHICH = "Which “{word}”? I'll remember it for next time."
ONLY_PLACE = "I can't find other places with this name. Try adding the street or the town."
NO_TRIP = "I can't find a way from {a} to {b} at that time."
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

# ---------- delays ----------
DELAYS = "<b>Your trains</b>, last {days} days"
DELAYS_ROW = "{percent}% at least 5 min late, out of {seen}"
DELAYS_CANCELLED = ("1 cancelled", "{n} cancelled")
NO_HISTORY = "I've only just started writing down delays. Try again in a few days."
TRAIN = "Train"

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
