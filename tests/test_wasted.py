"""Wasted turns: interrupted, corrected, unproven (from outcomes.jsonl) and re-explained (from history), counted per 7 days."""
import json, os, unittest
from unittest import mock

from test_state import Base
import coach, wasted

NOW, DAY = 1_800_000_000.0, 86400
P = "fix the checkout total so the discount applies before tax on every cart page"
CLOSE = "fix the checkout total so the discount applies before tax on each cart page"


class Wasted(Base):
    def setUp(self):
        super().setUp()
        self.saved_files = (coach.OUTCOMES, coach.HANDOFFS)
        coach.OUTCOMES = os.path.join(self.state, "outcomes.jsonl"); coach.HANDOFFS = os.path.join(self.state, "handoffs.jsonl")

    def tearDown(self):
        coach.OUTCOMES, coach.HANDOFFS = self.saved_files; super().tearDown()

    def again(self, first=(NOW - 3 * DAY, "/w", P, "s1"), then=(NOW - DAY, "/w", CLOSE, "s2")):
        return wasted.reexplained(sorted([first, then]), NOW - 7 * DAY, NOW)

    def out(self, kind, ts, n=1):
        for i in range(n): coach.record_outcome(kind, f"add the export button to the report page {ts} {i}", now=ts + i)

    def test_a_task_explained_again_in_a_new_session(self):
        self.assertEqual(self.again(), [NOW - DAY])
        self.assertEqual(self.again(then=(NOW - DAY, "/w", CLOSE, "s1")), [])                        # the same session: a follow-up

    def test_the_first_prompt_is_the_first_real_one(self):
        rows = [(NOW - 3 * DAY, "/w", P, "s1"), (NOW - DAY - 9, "/w", "/model opus", "s2"), (NOW - DAY - 5, "/w", "ok", "s2"),
                (NOW - DAY, "/w", CLOSE, "s2")]
        self.assertEqual(wasted.reexplained(rows, NOW - 7 * DAY, NOW), [NOW - DAY])
        rows[1] = (NOW - DAY - 9, "/w", "/resume", "s2")                                             # a resumed session: not new
        self.assertEqual(wasted.reexplained(rows, NOW - 7 * DAY, NOW), [])

    def test_each_prompt_is_split_into_words_once(self):
        import library
        rows = [(NOW - 6 * DAY + i * 600, "/w", f"rework the {w} module so the importer handles empty files and logs", f"s{i}")
                for i, w in enumerate("alpha beta gamma delta epsilon zeta theta iota kappa lambda mu nu xi omicron pi rho".split())]
        real, calls = library.words, []
        with mock.patch.object(library, "words", lambda t: calls.append(t) or real(t)):
            wasted.reexplained(rows, NOW - 7 * DAY, NOW)
        self.assertLessEqual(len(calls), 2 * len(rows))

    def test_not_re_explained(self):
        self.assertEqual(self.again(first=(NOW - 3 * DAY, "/w", "fix the checkout discount", "s1"),
                                    then=(NOW - DAY, "/w", "fix the checkout discount", "s2")), [])  # under 8 words
        self.assertEqual(self.again(then=(NOW - DAY, "/w", "/plan " + CLOSE, "s2")), [])              # a command
        self.assertEqual(self.again(then=(NOW - DAY, "/v", CLOSE, "s2")), [])                         # another folder
        self.assertEqual(self.again(first=(NOW - 9 * DAY, "/w", P, "s1")), [])                        # over 7 days before
        self.assertEqual(self.again(then=(NOW - DAY, "/w", "Goal: " + CLOSE, "s2")), [])             # started from Continue
        self.assertEqual(self.again(first=(NOW - 3 * DAY, "/w", "rename the logger module in the api package please now", "s1")), [])

    def test_a_handoff_or_a_library_prompt_is_not_re_explained(self):
        with open(coach.HANDOFFS, "w", encoding="utf-8") as f:
            f.write(json.dumps({"v": 1, "ts": NOW - 2 * DAY, "folder": "/w", "session": "s1", "text": P + " Done when the cart tests pass."}) + "\n")
        self.assertEqual(self.again(), [])                                                           # Continue, edited a little
        self.assertEqual(self.again(then=(NOW - DAY, "/v", CLOSE, "s2"), first=(NOW - 3 * DAY, "/v", P, "s1")), [NOW - DAY])  # /w's handoff
        os.remove(coach.HANDOFFS)
        coach.write_json(os.path.join(self.state, "library.json"), {"items": [{"id": "a", "project": "/w", "text": P, "uses": 3}]})
        self.assertEqual(self.again(), [])                                                           # a saved Library prompt

    def test_a_library_prompt_saved_under_older_redaction_is_not_re_explained(self):
        old = P + " in /Users/alice/shop/src/cart.ts"
        coach.write_json(os.path.join(self.state, "library.json"), {"items": [{"id": "a", "project": "/w", "text": old, "uses": 3}]})
        self.assertEqual(self.again(first=(NOW - 3 * DAY, "/w", old, "s1"), then=(NOW - DAY, "/w", old, "s2")), [])

    def test_count_each_kind_in_its_window(self):
        self.out("aborted", NOW - DAY); self.out("corrected", NOW - 2 * DAY); self.out("unproven", NOW - 3 * DAY)
        self.out("aborted", NOW - 8 * DAY)                                                           # last week
        rows = [(NOW - 3 * DAY, "/w", P, "s1"), (NOW - DAY, "/w", CLOSE, "s2"), (NOW - DAY + 5, "/w", "/clear", "s2"),
                (NOW - DAY + 9, "/w", "ok", "s2")]
        self.assertEqual(wasted.count(rows, NOW - 7 * DAY, NOW),
                         {"interrupted": 1, "corrected": 1, "unproven": 1, "reexplained": 1, "total": 4, "prompts": 2})
        self.assertEqual(wasted.count(rows, NOW - 14 * DAY, NOW - 7 * DAY)["interrupted"], 1)

    def week(self, start, n, session):
        return [(start + i * 60, "/w", f"add the export button number {i}", session) for i in range(n)]

    def test_the_line(self):
        rows = self.week(NOW - 13 * DAY, 10, "a") + self.week(NOW - 6 * DAY, 10, "b")
        self.assertIsNone(wasted.line(self.week(NOW - 13 * DAY, 10, "a"), NOW))                       # no prompts this week
        self.assertEqual(wasted.line(rows, NOW), "this week: 0 wasted turns")
        self.out("unproven", NOW - DAY)
        self.assertEqual(wasted.line(rows, NOW), "this week: 1 wasted turn")
        self.out("aborted", NOW - 10 * DAY, 5); self.out("aborted", NOW - 2 * DAY, 2)
        self.assertEqual(wasted.line(rows, NOW), "this week: 3 wasted turns")                        # oldest 0.19 outcome: 10 days
        self.out("corrected", NOW - 20 * DAY)
        self.assertEqual(wasted.line(rows, NOW), "this week: 3 wasted turns (−40%)")
        self.out("aborted", NOW - 3 * DAY, 2)
        self.assertEqual(wasted.line(rows, NOW), "this week: 5 wasted turns (no change)")
        self.out("aborted", NOW - 4 * DAY, 1)
        self.assertEqual(wasted.line(rows, NOW), "this week: 6 wasted turns (+20%)")
        self.assertEqual(wasted.line(self.week(NOW - 6 * DAY, 10, "b"), NOW), "this week: 6 wasted turns")  # no prompts last week

    def test_v1_outcomes_are_no_baseline(self):
        with open(coach.OUTCOMES, "w", encoding="utf-8") as f:
            f.write(json.dumps({"v": 1, "ts": NOW - 30 * DAY, "kind": "aborted", "vague": False, "cells": 3, "head": "x"}) + "\n")
        self.out("aborted", NOW - 10 * DAY); self.out("aborted", NOW - DAY)
        rows = self.week(NOW - 13 * DAY, 10, "a") + self.week(NOW - 6 * DAY, 10, "b")
        self.assertEqual(wasted.line(rows, NOW), "this week: 1 wasted turn")

    def test_weeks(self):
        self.out("aborted", NOW - DAY); self.out("aborted", NOW - 15 * DAY, 2)
        rows = self.week(NOW - 20 * DAY, 4, "a") + self.week(NOW - 6 * DAY, 10, "b")
        w = wasted.weeks(rows, 3, NOW)
        self.assertEqual([(x["start"], x["prompts"], x["interrupted"]) for x in w],
                         [(NOW - 7 * DAY, 10, 1), (NOW - 14 * DAY, 0, 0), (NOW - 21 * DAY, 4, 2)])

    def test_the_stats_table(self):
        import handoff
        self.assertEqual(wasted.table([], 8, NOW), ["no prompts in the last 8 weeks"])
        self.out("aborted", NOW - DAY); self.out("unproven", NOW - 2 * DAY); self.out("corrected", NOW - 15 * DAY)
        rows = self.week(NOW - 6 * DAY, 10, "b") + self.week(NOW - 20 * DAY, 4, "a")
        t = wasted.table(rows, 3, NOW)
        self.assertEqual(t[0], "Wasted turns per week, newest first (local only):")
        self.assertEqual(t[1:], [
            f"week of {handoff.day(NOW - 7 * DAY)}  prompts 10  wasted 2  interrupted 1  corrected 0  unproven 1  re-explained 0  rate 20%",
            f"week of {handoff.day(NOW - 14 * DAY)}  prompts 0  wasted 0  interrupted 0  corrected 0  unproven 0  re-explained 0  rate -",
            f"week of {handoff.day(NOW - 21 * DAY)}  prompts 4  wasted 1  interrupted 0  corrected 1  unproven 0  re-explained 0  rate 25%"])

    def test_coach_stats_prints_the_table(self):
        import subprocess, sys, time
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        cfg = os.path.dirname(self.state); hist = os.path.join(cfg, "history.jsonl")
        env = {**os.environ, "CLAUDE_CONFIG_DIR": cfg, "PYTHONIOENCODING": "utf-8"}
        run = lambda: subprocess.run([sys.executable, os.path.join(root, "scripts", "coach.py"), "--stats", "--history", hist],
                                     capture_output=True, env=env, text=True, encoding="utf-8")
        r = run(); self.assertEqual((r.returncode, r.stdout.strip()), (0, "no prompts in the last 8 weeks"), r.stderr)
        with open(hist, "w", encoding="utf-8") as f:
            f.write(json.dumps({"display": "add the export button to the report", "timestamp": str(int((time.time() - 3600) * 1000)),
                                "project": "/w", "sessionId": "s"}) + "\n")
        out = run().stdout.splitlines()
        self.assertEqual(len(out), 9)
        self.assertIn("prompts 1  wasted 0", out[1])


if __name__ == "__main__":
    unittest.main()
