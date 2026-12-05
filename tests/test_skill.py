"""The /coach skill: the autocomplete hint and the help table say what the skill can do."""
import os
import re
import unittest

SKILL = os.path.join(os.path.dirname(__file__), "..", "skills", "coach", "SKILL.md")


def read():
    with open(SKILL, encoding="utf-8") as f:
        return f.read()


def first_word(cmd):
    """`/coach hold on` -> `hold`; `/coach` -> ``."""
    parts = cmd.split()
    return parts[1] if len(parts) > 1 else ""


class Skill(unittest.TestCase):
    def setUp(self):
        self.text = read()
        head, self.body = self.text.split("\n---\n", 1)
        self.front = dict(re.findall(r"^([\w-]+): (.*)$", head, re.M))
        self.bullets = re.findall(r"^- `(/coach[^`]*)`", self.body, re.M)
        table = self.body.split("## Commands", 1)[1]
        self.rows = [c.replace("\\|", "|") for c in re.findall(r"^\| `(/coach[^`]*)` \|", table, re.M)]

    def test_hint_shows_in_the_slash_menu(self):
        hint = self.front.get("argument-hint", "").strip('"')
        self.assertTrue(hint.startswith("[help"), hint)
        words = {w.strip(" []…") for w in hint.split("|")} - {""}
        known = {first_word(b) for b in self.bullets}
        self.assertLessEqual(words, known)                    # the hint names only real commands

    def test_every_command_is_in_the_help_table(self):
        for b in self.bullets:                                # `/coach hold rewrite` needs a `hold` row that says `rewrite`
            parts = b.split()
            rows = [r for r in self.rows if first_word(r) == first_word(b)]
            self.assertTrue(rows, b)
            if len(parts) > 2:
                self.assertTrue(any(set(parts[2].split("|")) <= set(r.split()[2].split("|")) for r in rows if len(r.split()) > 2), b)

    def test_every_row_is_a_command(self):
        known = {first_word(b) for b in self.bullets}
        for r in self.rows:
            self.assertIn(first_word(r), known, r)

    def test_help_runs_nothing(self):
        line = next(l for l in self.body.splitlines() if l.startswith("- `/coach help`"))
        self.assertIn("run nothing", line)
        self.assertIn("not listed", line)                     # an unknown option shows the list too


if __name__ == "__main__":
    unittest.main()
