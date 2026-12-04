"""The gate: which prompts Claude analyses (they lack something) and which it skips, with a one-word reason. Made-up prompts only
(tests/gate_cases.jsonl), never real history."""
import json, os, sys, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import coach  # noqa: E402

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "gate_cases.jsonl"), encoding="utf-8") as f:
    CASES = [json.loads(l) for l in f if l.strip()]


def fails(t):
    return [n for n, fn in coach.RULES if not fn(t, None)]


class Gate(unittest.TestCase):
    def test_cases(self):
        wrong = [(c["text"], c["reason"], coach.gate(c["text"], fails(c["text"]))[1]) for c in CASES
                 if coach.gate(c["text"], fails(c["text"]))[1] != c["reason"]]
        self.assertEqual(wrong, [])

    def test_every_reason_is_covered(self):
        self.assertEqual({c["reason"] for c in CASES}, set(coach.GATE_REASONS))

    def test_analyses_only_what_lacks_something(self):
        for c in CASES:
            self.assertEqual(coach.gate(c["text"], fails(c["text"]))[0], c["reason"] in ("complaint", "vague"), c["text"])

    def test_advisable_follows_gate(self):
        for c in CASES:
            self.assertEqual(coach.advisable(c["text"], fails(c["text"])), coach.gate(c["text"], fails(c["text"]))[0], c["text"])

    def test_a_failing_rule_analyses_a_clear_prompt(self):
        t = "Rename getUserById to findUser in src/users.ts and update its 3 callers"
        self.assertEqual(coach.gate(t, ["dont-touch"]), (True, "vague"))

    def test_gate_error_analyses(self):
        with mock.patch.object(coach, "vagueness", side_effect=RuntimeError("boom")):
            self.assertTrue(coach.advisable("something odd here", []))


if __name__ == "__main__":
    unittest.main()


# --- the decision log and the two numbers in /coach doctor ------------------------------------------------------------------------
import subprocess  # noqa: E402
from test_watch import Base as WatchBase, history, key_for, T0, VAGUE, SOLID  # noqa: E402
import watch  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOW = T0 / 1000 + 3600          # an hour after the fixture's first prompt


class Log(WatchBase):
    def lines(self):
        try:
            with open(coach.gate_path(), encoding="utf-8") as f: return [json.loads(l) for l in f if l.strip()]
        except OSError: return []

    def test_decision_logged_once(self):
        self.assertTrue(coach.log_decision("k1", False, "clear"))
        self.assertFalse(coach.log_decision("k1", False, "clear"))
        self.assertEqual([{k: d[k] for k in ("v", "key", "event", "reason")} for d in self.lines()],
                         [{"v": 1, "key": "k1", "event": "skip", "reason": "clear"}])

    def test_no_prompt_text(self):
        history(self.cfg, [("s", "p", "handle the zebrafish import carefully")])
        self.write_json("config.json", {"panel_ai": True})
        watch.autopilot(watch.build(self.path), watch.new_ui(), type("IO", (), {"enhance": staticmethod(lambda k: None), "review": staticmethod(lambda: None)})())
        with open(coach.gate_path(), encoding="utf-8") as f: self.assertNotIn("zebrafish", f.read())

    def autopilot(self, ai):
        history(self.cfg, [("s", "p", VAGUE + " A"), ("s", "p", "fix it"), ("s", "p", SOLID)])
        self.write_json("config.json", {"panel_ai": ai})
        io = type("IO", (), {"enhance": staticmethod(lambda k: None), "review": staticmethod(lambda: None)})()
        watch.autopilot(watch.build(self.path), watch.new_ui(), io)

    def test_autopilot_logs_newest_only_with_ai(self):
        self.autopilot(True)
        self.assertEqual([(d["key"], d["event"], d["reason"]) for d in self.lines()], [(key_for(2, SOLID), "skip", "clear")])

    def test_autopilot_logs_nothing_with_ai_off(self):
        self.autopilot(False)
        self.assertEqual(self.lines(), [])

    def test_a_skipped_card_says_why(self):
        history(self.cfg, [("s", "p", "ok go ahead")]); self.write_json("config.json", {"panel_ai": True})
        st = watch.build(self.path)
        self.assertEqual(watch.status(st["entries"][-1], st, watch.new_ui())[-1], "skipped: reply")

    def stats_fixture(self):
        texts = ["merge it", "no, I meant the header", VAGUE, SOLID]
        history(self.cfg, [("s", "p", t) for t in texts])
        keys = [key_for(i, t) for i, t in enumerate(texts)]
        coach.log_decision(keys[0], False, "reply"); coach.log_decision(keys[2], True, "vague"); coach.log_decision(keys[3], False, "clear")
        os.makedirs(coach.STATE, exist_ok=True)
        with open(coach.REWRITES, "w", encoding="utf-8") as f: f.write(json.dumps({"key": keys[2], "advice": {"after": "x"}}) + "\n")
        coach.log_acted(keys[2], "copy")
        return keys

    def test_stats(self):
        self.stats_fixture()
        s = coach.gate_stats(now=NOW)
        self.assertEqual({k: s[k] for k in ("prompts", "analysed", "acted", "skipped", "missed")},
                         {"prompts": 4, "analysed": 1, "acted": 1, "skipped": 2, "missed": 1})   # "merge it", then "no, I meant…"

    def test_stats_window(self):
        self.stats_fixture()
        self.assertEqual(coach.gate_stats(now=NOW + 30 * 86400)["prompts"], 0)

    def test_corrupt_line(self):
        self.stats_fixture()
        with open(coach.gate_path(), "a", encoding="utf-8") as f: f.write('{"v": 1, "key": "half')
        self.assertEqual(coach.gate_stats(now=NOW)["acted"], 1)

    def test_acted_rejects_unknown_events(self):
        with self.assertRaises(ValueError): coach.log_acted("k", "send")

    def test_pane_acted(self):
        env = {**os.environ, "CLAUDE_CONFIG_DIR": self.cfg}
        ok = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "pane.py"), "--acted", "k9", "copy"], env=env, capture_output=True)
        bad = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "pane.py"), "--acted", "k9", "send"], env=env, capture_output=True)
        self.assertEqual((ok.returncode, bad.returncode), (0, 2))
        self.assertEqual([(d["key"], d["event"]) for d in self.lines()], [("k9", "copy")])

    def test_watch_copy_logs(self):
        history(self.cfg, [("s", "p", VAGUE)])
        with open(os.path.join(self.cfg, "coach", "rewrites.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps({"key": key_for(0, VAGUE), "advice": {"after": "better"}}) + "\n")
        st = watch.build(self.path); ui = watch.new_ui()
        watch.handle(ui, st, "copy", type("IO", (), {"copy": staticmethod(lambda t: "pbcopy")})())
        self.assertEqual([(d["key"], d["event"]) for d in self.lines()], [(key_for(0, VAGUE), "copy")])

    def test_sweep_keeps_newest(self):
        with mock.patch.object(coach, "GATE_KEEP", 2):
            for k in ("a", "b", "c"): coach.log_decision(k, True, "vague")
            coach.sweep()
        self.assertEqual([d["key"] for d in self.lines()], ["b", "c"])

    def test_a_broken_byte_in_the_log_breaks_nothing(self):    # review: UnicodeDecodeError on every refresh, sweep aborted
        os.makedirs(coach.STATE, exist_ok=True)
        with open(coach.gate_path(), "wb") as f: f.write(b'{"v": 1, "key": "\xff"}\n')
        self.assertTrue(coach.log_decision("k2", True, "vague"))
        self.assertEqual(coach.gate_stats(now=NOW)["prompts"], 0)
        coach.sweep()

    def test_forget_all_removes_log(self):
        coach.log_decision("k", True, "vague"); coach.forget("all")
        self.assertFalse(os.path.exists(coach.gate_path()))

    def test_doctor_prints_the_numbers(self):
        self.stats_fixture()
        self.assertEqual(coach.gate_line(coach.gate_stats(now=NOW)),
                         "quiet core, last 14 days: 4 prompts · 1 analysed (25%) · acted on 1 of 1 · 2 skipped · 1 missed · 0 hold rewrites")
