import json, os, subprocess, sys, tempfile, unittest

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

    def rewrite(self, draft, project="/w", mode="ok", answer=ANSWER):
        """pane.py --rewrite, the draft on stdin as the pane module sends it."""
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")}
        env.update(CLAUDE_CONFIG_DIR=self.cfg, COACHLINE_CLAUDE=f'"{PY}" "{FAKE}"', FAKE_LOG=self.log, FAKE_JSON=answer, FAKE_MODE=mode)
        r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "pane.py"), "--rewrite", "--session", "s1", "--project", project],
                           input=draft.encode("utf-8"), capture_output=True, env=env)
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

    def test_rewrite_keeps_unicode_and_newlines(self):
        draft = "請求モジュールの税計算を地域ごとに見直して\nsecond line here please"
        r = self.rewrite(draft)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(draft, self.sent())
        self.assertEqual(json.loads(r.stdout)["after"], AFTER)

    def test_rewrite_never_reaches_claude_when_off(self):
        coach.set_setting("hold", False)
        self.assertEqual(self.rewrite(DRAFT).returncode, 1)
        coach.set_setting("hold", "rewrite"); coach.set_setting("panel_ai", False)
        r = self.rewrite(DRAFT)
        self.assertEqual(r.returncode, 1); self.assertIn("rewrite is off here", r.stderr)
        coach.set_setting("panel_ai", True)
        with open(coach.OFF, "w") as f: f.write("secret\n")
        self.assertEqual(self.rewrite(DRAFT, project="/w/secret").returncode, 1)
        self.assertEqual(self.sent(), "")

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


if __name__ == "__main__":
    unittest.main()
