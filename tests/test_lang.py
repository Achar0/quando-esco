import re
import string
import unittest

from quando_esco.asking import HOME as SAID_HOME
from quando_esco.asking import read
from quando_esco.grammar import GRAMMARS
from quando_esco.lang import FIRST, LANGS
from quando_esco.texts import HOME
from tests.helpers import at


def parts(w):
    return {name: value for name, value in vars(w).items() if name.isupper()}


def strings(value):
    """Every sentence inside a constant, whatever holds it."""
    if isinstance(value, str):
        return [value]
    values = [value[k] for k in sorted(value)] if isinstance(value, dict) else value
    return [s for v in values for s in strings(v)]


def holes(text):
    return sorted(name for _, name, _, _ in string.Formatter().parse(text) if name)


class LanguagesTest(unittest.TestCase):
    """A language with something missing would only be noticed by whoever uses it: so it's checked here."""

    def test_every_language_has_a_grammar(self):
        self.assertEqual(set(LANGS), set(GRAMMARS))
        self.assertIn(FIRST, LANGS)
        self.assertEqual(HOME, SAID_HOME)

    def test_same_sentences_with_the_same_holes(self):
        model = parts(LANGS[FIRST])
        for code, w in LANGS.items():
            self.assertEqual(set(parts(w)), set(model), code)
            for name, value in parts(w).items():
                if name in ("HELLO", "THANKS", "EXAM_WORDS"):
                    continue
                with self.subTest(language=code, sentence=name):
                    self.assertIs(type(value), type(model[name]))
                    self.assertEqual([holes(s) for s in strings(value)], [holes(s) for s in strings(model[name])])
                    self.assertTrue(all(s.strip() for s in strings(value)) or name == "TODAY")

    def test_tags_are_closed(self):
        for code, w in LANGS.items():
            for name, value in parts(w).items():
                for s in strings(value):
                    with self.subTest(language=code, sentence=name):
                        self.assertEqual(sorted(re.findall(r"<(\w+)>", s)), sorted(re.findall(r"</(\w+)>", s)))

    def test_what_telegram_accepts(self):
        for code, w in LANGS.items():
            names = [name for name, _ in w.COMMANDS.values()] + list(w.SHORTCUTS.values())
            for name in names:
                self.assertRegex(name, r"^[a-z0-9_]{1,32}$", code)
            self.assertTrue(all(3 <= len(text) <= 256 for _, text in w.COMMANDS.values()))
            self.assertLessEqual(len(w.HINT), 64)

    def test_a_command_means_one_thing_in_all_languages(self):
        seen = {}
        for w in LANGS.values():
            for what, name in ({k: v[0] for k, v in w.COMMANDS.items()} | w.SHORTCUTS).items():
                self.assertEqual(seen.setdefault(name, what), what, name)

    def test_the_examples_really_work(self):
        """The ones shown to the owner, in <code>."""
        for code, w in LANGS.items():
            for text in re.findall(r"<code>(.+?)</code>", w.HELP + w.NO_PLACES + w.WHAT_TIME + w.BAD_TIME + w.BAD_DAY + w.EXAM_WHEN + w.EXAM_HOUR) + [w.HINT]:
                with self.subTest(language=code, text=text):
                    ask = read(text, at(18), code)
                    self.assertTrue(ask.when or ask.origin)
            home = read(re.sub(r"^\W+", "", w.MENU_HOME), at(18), code)
            self.assertEqual(home.dest, HOME)


if __name__ == "__main__":
    unittest.main()
