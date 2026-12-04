import json, os, subprocess, sys, tempfile, time, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import coach, pane, stackinfo  # noqa: E402

FAKE = os.path.join(ROOT, "tests", "fake_claude.py").replace("\\", "/")
PY = sys.executable.replace("\\", "/")
ANSWER = "Goal: fix the login redirect\nDecisions: keep the cookie\nOpen items: none\nFiles touched: src/a.py\nNext step: run pytest"
SECRET = "sk-test1234567890abcdef1234"


def iso(ts):
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(ts))


class Handoff(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); c = self.cfg = self.tmp.name
        self.saved = (coach.CONFIG, coach.HIST, coach.STATE, coach.USER_CFG, coach.OFF, coach.HANDOFFS)
        coach.CONFIG, coach.HIST, coach.STATE = c, os.path.join(c, "history.jsonl"), os.path.join(c, "coach")
        coach.USER_CFG, coach.OFF = os.path.join(coach.STATE, "config.json"), os.path.join(coach.STATE, "llm-off.txt")
        coach.HANDOFFS = os.path.join(coach.STATE, "handoffs.jsonl")
        os.makedirs(coach.STATE)
        self.log = os.path.join(c, "sent.log")
        self.env = {"FAKE_LOG": self.log, "FAKE_JSON": ANSWER, "FAKE_MODE": "ok", "COACHLINE_CLAUDE": f'"{PY}" "{FAKE}"'}
        self.patch = mock.patch.dict(os.environ, self.env); self.patch.start()
        self.scratch = mock.patch.object(stackinfo, "_scratch_roots", lambda: [os.path.join(c, "scratch")]); self.scratch.start()
        self.now = time.time()

    def tearDown(self):
        self.scratch.stop(); self.patch.stop()
        (coach.CONFIG, coach.HIST, coach.STATE, coach.USER_CFG, coach.OFF, coach.HANDOFFS) = self.saved
        self.tmp.cleanup()

    # fixtures -------------------------------------------------------------------------------------------------------------------
    def transcript(self, session, turns, cwd="/w"):
        """turns: [(prompt, answer, [edited paths])]: one human row, then one assistant row with a text block and Edit calls."""
        d = os.path.join(self.cfg, "projects", "-w"); os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, session + ".jsonl"), "w", encoding="utf-8") as f:
            for i, (p, a, edits) in enumerate(turns):
                ts = self.now - 3600 + i
                f.write(json.dumps({"type": "user", "origin": {"kind": "human"}, "message": {"role": "user", "content": p},
                                    "timestamp": iso(ts), "cwd": cwd, "sessionId": session}) + "\n")
                blocks = [{"type": "tool_use", "name": "Edit", "input": {"file_path": e}} for e in edits]
                f.write(json.dumps({"type": "assistant", "message": {"content": blocks + ([{"type": "text", "text": a}] if a else [])},
                                    "timestamp": iso(ts + 0.5), "cwd": cwd, "sessionId": session}) + "\n")

    def history(self, rows):
        """rows: [(ts, project, text, session)] -> history.jsonl"""
        with open(coach.HIST, "a", encoding="utf-8") as f:
            for ts, proj, text, sess in rows:
                f.write(json.dumps({"display": text, "timestamp": int(ts * 1000), "project": proj, "sessionId": sess}) + "\n")

    def sent(self):
        try:
            with open(self.log, encoding="utf-8") as f: return f.read()
        except OSError: return ""

    def pane(self, *args):
        env = dict(os.environ, CLAUDE_CONFIG_DIR=self.cfg)
        r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "pane.py"), "--handoff", *args], capture_output=True, env=env)
        r.stdout, r.stderr = r.stdout.decode("ascii"), r.stderr.decode("utf-8", "replace")
        return r

    def app(self):
        app = os.path.join(self.cfg, "app"); os.makedirs(os.path.join(app, "src"), exist_ok=True)
        open(os.path.join(app, "pyproject.toml"), "w").close()
        return app

    # tests ----------------------------------------------------------------------------------------------------------------------
    def test_handoff_is_written_from_the_thread_and_saved(self):
        import handoff
        app = self.app(); a = os.path.join(app, "src", "a.py")
        self.transcript("s1", [("fix the login redirect after sign in", "Looked at it.", []),
                               ("keep the session cookie, change only the redirect", "Changed src/a.py.", [a]),
                               ("now tidy the tests for it please", "Done.", [])])
        rec = handoff.make("s1", "/w")
        self.assertEqual(rec["goal"], "fix the login redirect")
        self.assertEqual(os.path.realpath(rec["project"]), os.path.realpath(app))
        self.assertIs(rec["local"], False)
        self.assertEqual(handoff.records()[-1]["id"], rec["id"])
        for p in ("fix the login redirect after sign in", "keep the session cookie", "now tidy the tests"): self.assertIn(p, self.sent())
        self.assertIn("--model sonnet", self.sent())

    def test_handoff_carries_what_you_asked_that_was_never_seen(self):
        import handoff
        with open(coach.OFF, "w") as f: f.write("/w\n")
        self.transcript("s1", [("fix the redirect, then update the CHANGELOG and open a PR", "Done.", ["/w/src/a.py"])])
        rec = handoff.make("s1", "/w")
        self.assertIn("Not seen done in that session (from your own asks): update CHANGELOG; open a pull request.", rec["text"])
        self.transcript("s2", [("fix the redirect please, it loops after sign in", "Done.", ["/w/src/a.py"])])
        self.assertNotIn("Not seen done", handoff.make("s2", "/w")["text"])

    def test_handoff_in_a_private_project_never_reaches_claude(self):
        import handoff
        with open(coach.OFF, "w") as f: f.write("/w\n")
        self.transcript("s1", [("fix the login redirect after sign in", "ok", ["/w/src/a.py"])])
        rec = handoff.make("s1", "/w")
        self.assertIs(rec["local"], True)
        self.assertTrue(rec["text"].startswith("Goal: "))
        self.assertIn("Files touched:", rec["text"]); self.assertIn("[ASK: what is next]", rec["text"])
        self.assertEqual(self.sent(), "")

    def test_a_private_project_edited_in_the_thread_never_reaches_claude(self):
        import handoff
        secret, pub = os.path.join(self.cfg, "secret"), os.path.join(self.cfg, "pub")
        for d in (secret, pub): os.makedirs(d); open(os.path.join(d, "package.json"), "w").close()
        with open(coach.OFF, "w") as f: f.write("secret\n")
        edits = [os.path.join(secret, "billing.py")] + [os.path.join(pub, f"f{i}.ts") for i in range(3)]
        self.transcript("s1", [("change the acme billing rounding and the public site", "ok", edits)])
        rec = handoff.make("s1", "/w")
        self.assertIs(rec["local"], True)
        self.assertEqual(self.sent(), "")

    def test_handoff_redacts_secrets(self):
        import handoff
        self.transcript("s1", [(f"deploy with {SECRET} to staging now", "ok", [])])
        handoff.make("s1", "/w")
        with open(coach.HANDOFFS, encoding="utf-8") as f: self.assertNotIn("sk-test1234567890", f.read())
        self.assertNotIn("sk-test1234567890", self.sent())

    def test_handoff_input_is_bounded(self):
        import handoff
        self.transcript("s1", [(f"prompt number {i:03d} " + "p" * 2000, "a" * 2000, []) for i in range(300)])
        handoff.make("s1", "/w")
        body = self.sent().split("\n", 1)[1].rsplit("\n=====\n", 1)[0]
        self.assertLessEqual(len(body), 30000)
        self.assertIn("prompt number 299", body); self.assertNotIn("prompt number 000", body)

    def test_handoff_without_a_transcript_uses_history(self):
        import handoff
        self.history([(self.now - 60, "/w", "add the export button to the report page", "s9"),
                      (self.now - 30, "/w", "make it download a csv file named by date", "s9")])
        rec = handoff.make("s9", "/w")
        self.assertEqual(rec["session"], "s9")
        self.assertIn("add the export button", self.sent()); self.assertIn("download a csv file", self.sent())

    def test_failed_handoff_saves_nothing(self):
        import handoff
        self.transcript("s1", [("fix the login redirect after sign in", "ok", [])])
        with mock.patch.dict(os.environ, {"FAKE_MODE": "fail"}):
            with self.assertRaises(RuntimeError): handoff.make("s1", "/w")
            self.assertEqual(handoff.records(), [])
            r = self.pane("--session", "s1", "--project", "/w")
        self.assertEqual(r.returncode, 1); self.assertTrue(r.stderr.strip())
        with mock.patch.dict(os.environ, {"FAKE_JSON": "no goal here"}):
            with self.assertRaises(RuntimeError): handoff.make("s1", "/w")
        self.assertEqual(handoff.records(), [])

    def test_pane_handoff_picks_this_folders_newest_session(self):
        self.history([(self.now - 300, "/w", "the older task in this folder here", "old"),
                      (self.now - 200, "/w", "the newer task in this folder here", "new"),
                      (self.now - 100, "/x", "a task in another folder entirely", "other")])
        r = self.pane("--project", "/w")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["session"], "new")
        self.assertIn("the newer task", self.sent()); self.assertNotIn("the older task", self.sent())

    def test_old_handoffs_are_swept_after_30_days(self):
        import handoff
        with open(coach.HANDOFFS, "w", encoding="utf-8") as f:
            for i, age in enumerate((31, 1)):
                f.write(json.dumps({"id": str(i), "ts": self.now - age * 86400, "session": "s", "folder": "/w", "project": None,
                                    "goal": "g", "text": "Goal: g", "local": True}) + "\n")
        coach.sweep(self.now)
        self.assertEqual([r["id"] for r in handoff.records()], ["1"])

    def test_root_of_prefers_the_project_with_most_edits(self):
        one, two = os.path.join(self.cfg, "one"), os.path.join(self.cfg, "two")
        for d in (one, two): os.makedirs(os.path.join(d, "src")); open(os.path.join(d, "package.json"), "w").close()
        got = stackinfo.root_of([os.path.join(two, "src", "x.ts"), os.path.join(one, "src", "a.ts"), os.path.join(one, "b.ts")])
        self.assertEqual(os.path.realpath(got), os.path.realpath(one))
        scratch = os.path.join(self.cfg, "scratch", "p"); os.makedirs(scratch); open(os.path.join(scratch, "Makefile"), "w").close()
        self.assertIsNone(stackinfo.root_of([os.path.join(scratch, "f.txt")]))
        self.assertIsNone(stackinfo.root_of([]))


class Continue(unittest.TestCase):
    """What a new session shows: this folder's recent handoffs, the Tab suggestion, the offer for the last session."""
    def setUp(self):
        import test_pane
        self.base = test_pane.Tick("test_the_claude_code_pane_shows_the_meter"); self.base.setUp()
        self.cfg = self.base.cfg
        self.saved = coach.HANDOFFS; coach.HANDOFFS = os.path.join(coach.STATE, "handoffs.jsonl")
        self.now = time.time()

    def tearDown(self):
        coach.HANDOFFS = self.saved; self.base.tearDown()

    def save(self, *recs):
        with open(coach.HANDOFFS, "a", encoding="utf-8") as f:
            for i, (folder, age, session) in enumerate(recs):
                f.write(json.dumps({"id": f"h{i}", "ts": self.now - age, "session": session, "folder": folder, "project": None,
                                    "goal": f"goal {i}", "text": f"Goal: goal {i}", "local": False}) + "\n")

    def rows(self, *spec):
        """spec: (session, folder, n prompts, age in seconds of its last prompt) -> load_full rows, oldest first"""
        out = []
        for sess, folder, n, age in spec:
            out += [(self.now - age - (n - 1 - k) * 60, folder, f"prompt {k} of {sess} in the folder", sess) for k in range(n)]
        return sorted(out)

    def test_continue_lists_this_folders_recent_handoffs(self):
        import handoff
        self.save(("/w", 3600, "a"), ("/w", 2 * 86400, "b"), ("/w", 4 * 86400, "c"), ("/x", 60, "d"))
        self.assertEqual([r["session"] for r in handoff.recent("/w", self.now)], ["a", "b"])
        self.save(("/w", 100, "e"), ("/w", 200, "f"))
        self.assertEqual([r["session"] for r in handoff.recent("/w", self.now)], ["e", "f", "a"])

    def test_a_session_handed_off_twice_is_one_handoff(self):
        import handoff
        self.save(("/w", 600, "a"))
        with open(coach.HANDOFFS, "a", encoding="utf-8") as f:
            f.write(json.dumps({"id": "again", "ts": self.now - 60, "session": "a", "folder": "/w", "project": None,
                                "goal": "goal again", "text": "Goal: goal again", "local": False}) + "\n")
        self.assertEqual([r["id"] for r in handoff.recent("/w", self.now)], ["again"])
        self.assertEqual(handoff.suggestion("/w", self.now), "Goal: goal again")

    def test_tab_suggestion_only_for_one_fresh_handoff(self):
        import handoff
        self.save(("/w", 2 * 3600, "a"))
        self.assertEqual(handoff.suggestion("/w", self.now), "Goal: goal 0")
        self.assertIsNone(handoff.suggestion("/x", self.now))
        open(coach.HANDOFFS, "w").close(); self.save(("/w", 30 * 3600, "a"))
        self.assertIsNone(handoff.suggestion("/w", self.now))
        open(coach.HANDOFFS, "w").close(); self.save(("/w", 3600, "a"), ("/w", 7200, "b"))
        self.assertIsNone(handoff.suggestion("/w", self.now))

    def test_offer_is_the_last_session_without_a_handoff(self):
        import handoff
        rows = self.rows(("old", "/w", 9, 86400), ("a", "/w", 6, 3600), ("z", "/x", 9, 60))
        off = handoff.offer("b", "/w", rows)
        self.assertEqual((off["session"], off["prompts"]), ("a", 6)); self.assertRegex(off["date"], r"^\d{1,2} [A-Z][a-z]{2}$")
        self.assertIsNone(handoff.offer("b", "/w", self.rows(("a", "/w", 4, 3600))))
        self.assertIsNone(handoff.offer("a", "/w", self.rows(("a", "/w", 6, 3600))))
        self.save(("/w", 60, "a"))
        self.assertIsNone(handoff.offer("b", "/w", rows))

    def test_resumed_session_gets_no_handoff_state(self):
        self.save(("/w", 3600, "a"))
        fresh = pane.tick("new-session", width=80, io=self.base.io, project="/w")["handoffs"]
        self.assertEqual([c["goal"] for c in fresh["continue"]], ["goal 0"])
        self.assertEqual(fresh["suggest"], "Goal: goal 0")
        with open(coach.HIST, "w", encoding="utf-8") as f:
            f.write(json.dumps({"display": "fix the login redirect after sign in", "timestamp": int(self.now * 1000), "project": "/w",
                                "sessionId": "resumed"}) + "\n")
        self.assertIsNone(pane.tick("resumed", width=80, io=self.base.io, project="/w")["handoffs"])
        self.assertIsNone(pane.tick("new-session", width=80, io=self.base.io)["handoffs"])


if __name__ == "__main__":
    unittest.main()
