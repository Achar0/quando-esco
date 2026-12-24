"""English. Words in {braces} are filled in by texts.py: they can move, not change."""
NAME = "English"
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

# ---------- commands: what it does: (name, description in Telegram's menu) ----------
COMMANDS = {
    "departures": ("departures", "What leaves near here"),
    "places": ("places", "Your saved places"),
    "trip": ("trip", "The trip I'm following"),
    "delays": ("delays", "How your trains are doing"),
    "settings": ("settings", "Language, walking time, reminders"),
    "help": ("help", "What you can ask me"),
}
SHORTCUTS = {"walk": "walk", "stop": "stop", "language": "language"}      # they work, but aren't in the menu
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
B_RAIL = "🚇 Metro and trains"
B_BACK = "⬅️ Back"
B_NOW = "Now"
B_TODAY = "Today"
B_TOMORROW = "Tomorrow"
B_CANCEL = "Cancel"
B_RETRY = "🔄 Try again"
B_REMOVE = "✏️ Remove a place"
B_LANGUAGE = "🌐 Language"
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
NOT_FOUND = "I can't find “{word}” in Lombardy. Try a stop, a street or a neighbourhood."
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
ARRIVE = "You arrive at <b>{time}</b>"
TODAY = ""
TOMORROW = " tomorrow"
LATE_TONIGHT = " tonight"
ON_DAY = " on {weekday} {date}"
LONG = "{n} min"
CHANGES = ("direct", "1 change", "{n} changes")
WALK = "{n} min walk"
ONLY_WALK = "on foot"
TOWARDS = "towards {place}"
MODES = {"SUBWAY": "M{line}", "TRAM": "Tram {line}", "BUS": "Bus {line}"}
ON_TIME = "on time"
LATE = "+{n} min"
UNKNOWN = "delay not known yet"
CANCELLED = "❌ cancelled"
USUAL = "usually {delay}"
MISSED = "⚠️ With these delays you may miss the change."
TRAIN_CANCELLED = "⚠️ A train on this route is cancelled."
LATE_THERE = "⚠️ You arrive {n} min after {time}."
TIMETABLE = "Metro, trams and buses: timetable only."
CHECKED = "Delays read at {time}."
FROM_LAST = "Starting from {place}, where you should be at {time}."
FROM_THERE = "Starting from {place}, the last place you were going to. If you're somewhere else, tap 📍 <b>Leave from here</b>."
TOO_LATE = "You can't make it by {time}. This is the earliest:"
OTHERS = "<b>Other routes</b>\n{a} → {b}\n\nTap the one you want to see."
LAST = "🌙 <b>The last ride back</b>, not counting night buses"

# ---------- following a trip ----------
WILL_WRITE = "🔔 I'll write to you at {time}, {n} min before you leave"
WILL_WATCH = "🔔 I'm following this trip"
AND_TRAINS = ", and if anything changes with the trains."
NO_TRAINS = ". There are no trains here, so I can't see any delays."
FOLLOWING = "Done, I'll let you know."
STOPPED = "OK, no more reminders."
NOT_FOLLOWING = "I'm not following any trip. Ask me for a route and tap <b>🔔 Remind me</b>."
REMINDER = "⏰ <b>Leave in {n} minutes</b>, at {time}."
TRAIN_OF = "{line} at {time}: {late}"
LOST_CHANGE = "⚠️ You'll miss the change."
NEW_ARRIVAL = "You arrive at <b>{time}</b>."
INSTEAD = "Try this instead:"
NO_INSTEAD = "I can't find an alternative. Tap <b>📍 Leave from here</b> and tell me where you're going."

# ---------- departures ----------
NEAR = "<b>Departures near {place}</b>, from {time}"
NEAR_HOME = "<b>Departures near home</b>, from {time}"
NEAR_YOU = "<b>Departures near you</b>, from {time}"
NO_DEPARTURES = "Nothing leaves in the next few hours."
MARKS = "Trains: ✓ on time, no mark means the delay isn't known yet."
NO_DELAYS_NOW = "Train delays can't be read right now."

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

# ---------- settings ----------
SETTINGS = "⚙️ <b>Settings</b>\n\nLanguage: <b>{language}</b>\nHome to your stop: <b>{walk} min</b> on foot\nI write to you <b>{remind} min</b> before you leave"
ASK_WALK = "How many minutes does it take you to walk from home to the stop? I count them when I tell you when to leave."
ASK_REMIND = "How many minutes before you leave should I write to you?"
WALK_SET = "Done: I count {n} min on foot from home to the stop."
DONE = "Done"
