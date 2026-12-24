"""What the bot says, one file per language. To add one: copy en.py, translate it, add it here and give it a grammar."""
from . import en, it

LANGS = {"it": it, "en": en}
FIRST = "it"      # until the owner chooses
