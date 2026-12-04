import json, os, subprocess, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import coach, drafts  # noqa: E402

FAKE = os.path.join(ROOT, "tests", "fake_claude.py").replace("\\", "/")
PY = sys.executable.replace("\\", "/")
AFTER = "Add a dark mode toggle to src/settings.tsx. [ASK: which themes]"
ANSWER = json.dumps({"task": "feature", "summary": "dark mode", "tips": ["name the file"], "after": AFTER})
DRAFT = "add a dark mode toggle to the settings page"


class Drafts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); c = self.cfg = self.tmp.name
        self.saved = (coach.CONFIG, coach.HIST, coach.STATE, coach.USER_CFG, coach.DRAFTS, coach.OFF)
        coach.CONFIG, coach.HIST, coach.STATE = c, os.path.join(c, "history.jsonl"), os.path.join(c, "coach")
        coach.USER_CFG, coach.DRAFTS = os.path.join(coach.STATE, "config.json"), os.path.join(coach.STATE, "drafts.jsonl")
        coach.OFF = os.path.join(coach.STATE, "llm-off.txt")
        os.makedirs(coach.STATE)
        coach.set_setting("hold", "rewrite")
        self.log = os.path.join(c, "sent.log")

    def tearDown(self):
        (coach.CONFIG, coach.HIST, coach.STATE, coach.USER_CFG, coach.DRAFTS, coach.OFF) = self.saved
        self.tmp.cleanup()

    def rewrite(self, draft, project="/w", mode="ok", answer=ANSWER, cwd=None, codepage=None):
        """pane.py --rewrite, the draft on stdin as the pane module sends it."""
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")}
        if codepage: env["PYTHONIOENCODING"] = codepage          # a Windows console's code page, on every platform
        env.update(CLAUDE_CONFIG_DIR=self.cfg, COACHLINE_CLAUDE=f'"{PY}" "{FAKE}"', FAKE_LOG=self.log, FAKE_JSON=answer, FAKE_MODE=mode)
        where = ["--project", project] if project else []
        r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "pane.py"), "--rewrite", "--session", "s1", *where],
                           input=draft.encode("utf-8"), capture_output=True, env=env, cwd=cwd)
        r.stdout, r.stderr = r.stdout.decode("ascii"), r.stderr.decode("utf-8", "replace")
        return r

    def sent(self):
        try:
            with open(self.log, encoding="utf-8") as f: return f.read()
        except OSError: return ""

    def test_rewrite_returns_the_enhanced_prompt_and_saves_it(self):
        r = self.rewrite(DRAFT)
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json.loads(r.stdout)
        self.assertEqual(d["after"], AFTER); self.assertEqual(d["advice"]["after"], AFTER)
        self.assertEqual(drafts.lookup(DRAFT)["after"], AFTER)
        self.assertEqual(drafts.lookup("  " + AFTER + "\n")["after"], AFTER)
        self.assertIsNone(drafts.lookup("something else"))

    def jest(self):
        d = os.path.join(self.cfg, "web"); os.makedirs(d)
        with open(os.path.join(d, "package.json"), "w") as f: json.dump({"scripts": {"test": "jest"}}, f)
        return d

    def test_the_better_prompt_says_how_to_check(self):
        line = "Done when `npm test` passes: show me its output."
        r = self.rewrite(DRAFT, project=self.jest())
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("HOW THIS PROJECT IS CHECKED: " + line, self.sent())
        self.assertEqual(json.loads(r.stdout)["after"], AFTER + "\n\n" + line)        # Claude left it out: added
        self.assertEqual(drafts.lookup(DRAFT)["after"], AFTER + "\n\n" + line)

    def test_a_better_prompt_that_names_the_check_is_kept(self):
        named = "Add a dark mode toggle to src/settings.tsx; run npm test."
        r = self.rewrite(DRAFT, project=self.jest(), answer=json.dumps({"task": "feature", "after": named}))
        self.assertEqual(json.loads(r.stdout)["after"], named)

    def test_a_draft_that_says_how_to_check_gets_no_check(self):
        r = self.rewrite(DRAFT + " until the tests pass", project=self.jest())
        self.assertNotIn("HOW THIS PROJECT IS CHECKED", self.sent())
        self.assertEqual(json.loads(r.stdout)["after"], AFTER)

    def test_no_check_known_asks_for_one_without_adding_it(self):
        r = self.rewrite(DRAFT, project=os.path.join(self.cfg, "empty"))
        self.assertIn("HOW THIS PROJECT IS CHECKED: Done when: show me the command output that proves it works [ASK: how to check].", self.sent())
        self.assertEqual(json.loads(r.stdout)["after"], AFTER)

    def test_rewrite_keeps_unicode_and_newlines(self):
        draft = "請求モジュールの税計算を地域ごとに見直して\nsecond line here please"
        r = self.rewrite(draft, codepage="cp1252")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(draft, self.sent())
        self.assertEqual(json.loads(r.stdout)["after"], AFTER)

    def test_rewrite_never_reaches_claude_when_off(self):
        coach.set_setting("hold", False)
        self.assertEqual(self.rewrite(DRAFT).returncode, 1)
        coach.set_setting("hold", "rewrite")
        with open(coach.OFF, "w") as f: f.write("secret\n")
        r = self.rewrite(DRAFT, project="/w/secret")
        self.assertEqual(r.returncode, 1); self.assertIn("rewrite is off here", r.stderr)
        self.assertEqual(self.sent(), "")

    def test_rewrite_works_with_the_automatic_analysis_off(self):
        coach.set_setting("hold", "rewrite"); coach.set_setting("panel_ai", False)
        r = self.rewrite(DRAFT)
        self.assertEqual(r.returncode, 0, r.stderr); self.assertEqual(json.loads(r.stdout)["after"], AFTER)

    def test_rewrite_without_a_project_checks_the_folder_it_runs_in(self):
        with open(coach.OFF, "w") as f: f.write("secret\n")
        private = os.path.join(self.cfg, "secret"); os.makedirs(private)
        self.assertEqual(self.rewrite(DRAFT, project=None, cwd=private).returncode, 1)
        self.assertEqual(self.sent(), "")

    def test_rewrite_fits_the_60_second_cap_even_with_its_retry(self):
        import advisor
        seen = {}
        def advise(text, fails, timeout=120, model=None, context=(), check=None):
            seen["timeout"] = timeout; return {"after": AFTER}
        with mock.patch.object(advisor, "advise", advise):
            drafts.rewrite(DRAFT, "s1", "/w")
        self.assertLessEqual(seen["timeout"] * 2, 58)

    def test_the_record_is_stamped_when_the_rewrite_starts(self):
        import advisor
        clock = iter([100.0, 200.0, 300.0])
        slow = lambda *a, **k: (next(clock), {"after": AFTER})[1]               # Claude takes a while: the clock moves on
        with mock.patch.object(advisor, "advise", slow), mock.patch.object(drafts.time, "time", lambda: next(clock)):
            drafts.rewrite(DRAFT, "s1", "/w")
        self.assertEqual(drafts.pending("s1", None)["ts"], 100.0)

    def test_a_rewrite_already_sent_is_not_pending(self):
        with open(coach.DRAFTS, "w", encoding="utf-8") as f:
            f.write(json.dumps({"ts": 100.0, "session": "s1", "text": DRAFT, "keys": [drafts.sha(DRAFT), drafts.sha(AFTER)],
                                "advice": {"after": AFTER}}) + "\n")
        self.assertIsNone(drafts.pending("s1", 50.0, sent=[DRAFT]))
        self.assertIsNone(drafts.pending("s1", 50.0, sent=[AFTER + "\n"]))
        self.assertIsNotNone(drafts.pending("s1", 50.0, sent=["something else"]))

    def test_rewrite_keeps_secrets_out_of_the_store(self):
        self.assertEqual(self.rewrite("deploy with sk-test1234567890abcdef1234 to staging now").returncode, 0)
        for root, _dirs, files in os.walk(self.cfg):
            for name in files:
                if name == "sent.log": continue
                with open(os.path.join(root, name), "rb") as f: self.assertNotIn(b"sk-test1234567890", f.read(), name)

    def test_rewrite_failure_exits_1(self):
        for mode, answer in (("fail", ANSWER), ("ok", "{}")):
            r = self.rewrite(DRAFT, mode=mode, answer=answer)
            self.assertEqual(r.returncode, 1, mode); self.assertTrue(r.stderr.strip(), mode)
        self.assertEqual(self.rewrite("   ").returncode, 1)
        self.assertFalse(os.path.exists(coach.DRAFTS))

    def test_pending_until_the_next_prompt_is_sent(self):
        with open(coach.DRAFTS, "w", encoding="utf-8") as f:
            f.write(json.dumps({"ts": 100.0, "session": "s1", "text": DRAFT, "keys": [drafts.sha(DRAFT), drafts.sha(AFTER)],
                                "advice": {"after": AFTER}}) + "\n")
        self.assertEqual(drafts.pending("s1", 50.0)["text"], DRAFT)
        self.assertEqual(drafts.pending("s1", None)["text"], DRAFT)
        self.assertIsNone(drafts.pending("s1", 150.0))
        self.assertIsNone(drafts.pending("s2", None))


class Used(unittest.TestCase):
    """drafts.used: how many hold rewrites of the last days were sent, as written or edited (doctor's evidence line)."""
    setUp, tearDown = Drafts.setUp, Drafts.tearDown
    NOW = 1_800_000_000.0

    def draft(self, ts, session, after):
        coach.append_line(coach.DRAFTS, json.dumps({"ts": ts, "session": session, "text": "x", "keys": [drafts.sha("x"), drafts.sha(after)],
                                                    "advice": {"after": after}}))

    def test_written_and_sent(self):
        long = "Rework the tax calculation in src/invoice/tax.py so each region has its own rule, then run pytest tests/test_tax.py."
        self.draft(self.NOW - 600, "s1", long)                             # sent as written
        self.draft(self.NOW - 500, "s2", long)                             # sent edited
        self.draft(self.NOW - 400, "s3", long)                             # the person sent their own words
        self.draft(self.NOW - 300, "s4", long)                             # nothing sent after it
        self.draft(self.NOW - 20 * 86400, "s5", long)                      # too old
        hist = [(self.NOW - 590, "/w", long, "s1"), (self.NOW - 490, "/w", long.replace("then run", "and afterwards run"), "s2"),
                (self.NOW - 390, "/w", "keep going", "s3"), (self.NOW - 20 * 86400 + 5, "/w", long, "s5")]
        self.assertEqual(drafts.used(hist, now=self.NOW), {"written": 4, "sent": 2})

    def test_a_sent_prompt_long_after_is_not_the_rewrite(self):
        self.draft(self.NOW - 7200, "s1", "Fix the parser in src/p.py")
        self.assertEqual(drafts.used([(self.NOW - 10, "/w", "Fix the parser in src/p.py", "s1")], now=self.NOW), {"written": 1, "sent": 0})

    def test_the_doctor_line(self):
        self.assertIsNone(drafts.used_line({"written": 0, "sent": 0}))
        self.assertEqual(drafts.used_line({"written": 3, "sent": 1}), "hold rewrites, last 14 days: 3 written \u00b7 1 sent")
        line = drafts.used_line({"written": 13, "sent": 0})
        self.assertTrue(line.startswith("hold rewrites, last 14 days: 13 written \u00b7 0 sent \u00b7 none used: "))
        self.assertIn("--hold off", line)


if __name__ == "__main__":
    unittest.main()
