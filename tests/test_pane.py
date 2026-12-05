import json, os, subprocess, sys, tempfile, time, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import coach, drafts, pane  # noqa: E402
from test_watch import history, T0, VAGUE, SOLID  # noqa: E402

NOTICE = "Claude analysis is on: prompts go redacted to your subscription, task topics to web search · /coach panel-ai off"


class FakeIO:
    def __init__(self): self.enhanced, self.reviews = [], 0
    def enhance(self, key): self.enhanced.append(key)
    def review(self): self.reviews += 1


class Tick(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); c = self.cfg = self.tmp.name
        self.saved = (coach.CONFIG, coach.HIST, coach.STATE, coach.USER_CFG, coach.ALIVE, coach.REWRITES, coach.LEARNED, coach.REVIEW_LOCK, coach.DRAFTS, coach.OUTCOMES)
        coach.CONFIG, coach.HIST, coach.STATE = c, os.path.join(c, "history.jsonl"), os.path.join(c, "coach")
        coach.USER_CFG, coach.ALIVE = os.path.join(coach.STATE, "config.json"), os.path.join(coach.STATE, "watch.alive")
        coach.REWRITES, coach.LEARNED = os.path.join(coach.STATE, "rewrites.jsonl"), os.path.join(coach.STATE, "learned.json")
        coach.REVIEW_LOCK = os.path.join(coach.STATE, "review.running")
        coach.DRAFTS = os.path.join(coach.STATE, "drafts.jsonl")
        coach.OUTCOMES = os.path.join(coach.STATE, "outcomes.jsonl")
        os.makedirs(coach.STATE)
        self.env = mock.patch.dict(os.environ, {"COACHLINE_PLATFORM": "Darwin"}); self.env.start()
        self.io = FakeIO()

    def tearDown(self):
        self.env.stop()
        (coach.CONFIG, coach.HIST, coach.STATE, coach.USER_CFG, coach.ALIVE, coach.REWRITES, coach.LEARNED, coach.REVIEW_LOCK, coach.DRAFTS, coach.OUTCOMES) = self.saved
        self.tmp.cleanup()

    def tick(self, session="s1", now=None):
        return pane.tick(session, width=80, io=self.io, now=now)

    def test_the_tick_carries_the_wasted_line(self):
        import wasted
        history(self.cfg, [("s1", "p", SOLID)])
        self.assertEqual(self.tick()["wasted"], wasted.line(coach.load_full(coach.HIST)))
        now = time.time()
        with open(coach.HIST, "w", encoding="utf-8") as f:
            f.write(json.dumps({"display": SOLID, "timestamp": str(int((now - 60) * 1000)), "project": "p", "sessionId": "s1"}) + "\n")
        coach.record_outcome("aborted", SOLID, now=now - 30)
        self.assertEqual(self.tick()["wasted"], "this week: 1 wasted turn")

    def test_the_claude_code_pane_shows_the_meter(self):
        history(self.cfg, [("s1", "p", SOLID)])
        head = self.tick()["entries"][0]["lines"][0]
        self.assertEqual(head[:3], ["prompt", "head", "Your prompt"])
        self.assertRegex(head[3], "[▰▱]{5}$")

    def test_the_library_outside_a_project_lists_every_project(self):
        history(self.cfg, [("s1", "p", SOLID)])
        home = os.path.join(self.cfg, "home"); os.makedirs(home)
        coach.write_json(os.path.join(coach.STATE, "library.json"), {"items": [{"id": "a1", "text": "add pagination to the orders table",
                         "project": "/elsewhere/shop", "stack": ["react"], "ts": 1, "uses": 0, "off": False}]})
        self.assertEqual([e["id"] for e in pane.tick("s1", width=80, io=self.io, project=home)["library"]], ["a1"])

    def score(self, draft):
        """pane.py --score, the draft on stdin as the pane module sends it."""
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")}     # as the pane module runs it
        env["CLAUDE_CONFIG_DIR"] = self.cfg
        r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "pane.py"), "--score"], input=draft.encode("utf-8"),
                           capture_output=True, env=env)
        r.stdout, r.stderr = r.stdout.decode("ascii"), r.stderr.decode("utf-8", "replace")
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_score_reads_the_draft_from_stdin(self):
        vague = self.score("fix it now please")
        self.assertIsNotNone(vague["hint"]); self.assertEqual(len(vague["meter"]), 5); self.assertEqual(vague["words"], 4)
        self.assertIsNone(self.score(SOLID)["hint"])
        self.assertEqual(self.score("x")["words"], 1)
        self.assertEqual(self.score(""), {"meter": None, "hint": None, "words": 0, "hold": False, "match": None, "mode": "off", "check": None})
        self.assertEqual(self.score("請求モジュールの税計算を地域ごとに見直して、拡張しにくいので読みやすく直してください")["words"], 1)   # UTF-8 in, whatever the code page

    def test_score_keeps_the_draft_off_disk(self):
        self.score("deploy with sk-test1234567890abcdef1234 now")
        for root, _dirs, files in os.walk(self.cfg):
            for name in files:
                with open(os.path.join(root, name), "rb") as f: self.assertNotIn(b"sk-test1234567890", f.read(), name)

    def test_score_carries_the_hold_setting(self):
        self.assertIs(self.score("fix it now please")["hold"], False)
        coach.set_setting("hold", True)
        self.assertIs(self.score("fix it now please")["hold"], True)

    def test_score_carries_the_hold_mode(self):
        self.assertEqual(self.score("fix it now please")["mode"], "off")
        coach.set_setting("hold", True)
        d = self.score("fix it now please"); self.assertEqual(d["mode"], "vague"); self.assertIs(d["hold"], True)
        coach.set_setting("hold", "rewrite")
        d = self.score("fix it now please"); self.assertEqual(d["mode"], "rewrite"); self.assertIs(d["hold"], False)
        coach.set_setting("hints", False)
        self.assertEqual(self.score("fix it now please")["mode"], "rewrite")             # known even with the hint off

    def test_rewrite_is_its_own_opt_in_and_only_a_private_project_falls_back(self):
        # panel AI off stops the automatic analysis only: hold rewrite is you asking for Claude on each prompt
        coach.set_setting("hold", "rewrite"); coach.set_setting("panel_ai", False)
        d = self.score("fix it now please"); self.assertEqual(d["mode"], "rewrite"); self.assertIs(d["hold"], False)
        saved = coach.OFF; coach.OFF = os.path.join(coach.STATE, "llm-off.txt")
        try:
            with open(coach.OFF, "w") as f: f.write("secret\n")
            self.assertEqual(pane.score("fix it now please", "/w/secret")["mode"], "vague")
            self.assertEqual(pane.score("fix it now please", "/w/open")["mode"], "rewrite")
        finally:
            coach.OFF = saved

    def test_the_pane_state_carries_the_hold_mode(self):
        history(self.cfg, [("s1", "p", SOLID)])
        self.assertEqual(self.tick()["hold"], "off")
        coach.set_setting("hold", "rewrite")
        self.assertEqual(self.tick()["hold"], "rewrite")

    def drafted(self, text, after, ts, session="s1"):
        """A rewrite made before send, as drafts.rewrite saves it."""
        with open(coach.DRAFTS, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": ts, "session": session, "text": text, "keys": [drafts.sha(text), drafts.sha(after)],
                                "advice": {"task": "bugfix", "tips": ["name the file"], "after": after}}) + "\n")

    def test_a_sent_rewritten_prompt_is_not_analysed_again(self):
        after = "Fix the login redirect in src/auth.ts so it returns to the page you came from"
        for sent in (after, VAGUE):
            with self.subTest(sent=sent):
                if os.path.exists(coach.DRAFTS): os.remove(coach.DRAFTS)
                self.drafted(VAGUE, after, T0 / 1000 - 5)
                history(self.cfg, [("s1", "p", sent)])
                e = self.tick()["entries"][-1]
                self.assertEqual(e["state"], "done"); self.assertTrue(e["after"].startswith(after))
                self.assertEqual(self.io.enhanced, [])

    def test_tick_shows_a_rewrite_not_sent_yet(self):
        after = "Fix the login redirect in src/auth.ts"
        history(self.cfg, [("s1", "p", SOLID)])
        self.drafted(VAGUE, after, T0 / 1000 + 10)
        self.drafted("another session's draft here", "not for s1", T0 / 1000 + 20, session="s2")
        u = self.tick()["unsent"]
        self.assertEqual(u["words"], "not sent yet"); self.assertEqual(u["state"], "unsent"); self.assertEqual(u["after"], after)
        self.assertTrue(any(after in l[2] for l in u["lines"]))
        history(self.cfg, [("s1", "p", SOLID), ("s1", "p", after)])          # sent 90 s later
        self.assertIsNone(self.tick()["unsent"])
        self.assertIsNone(self.tick(session="s3")["unsent"])

    def test_score_is_quiet_for_commands_and_with_hints_off(self):
        nothing = {"meter": None, "hint": None, "words": 0, "hold": False, "match": None, "mode": "off", "check": None}
        for draft in ("!git status --short now", "# always use pnpm here", "/model sonnet please now"):
            self.assertEqual(self.score(draft), nothing, draft)
        coach.set_setting("hints", False)
        self.assertEqual(self.score("fix it now please"), nothing)

    def test_it_returns_only_this_sessions_prompts_with_card_lines(self):
        history(self.cfg, [("s1", "p", VAGUE), ("s2", "p", SOLID)])
        st = self.tick()
        self.assertEqual(st["session"], "s1")
        self.assertEqual([e["text"] for e in st["entries"]], [VAGUE])
        lines = st["entries"][0]["lines"]
        self.assertEqual(lines[0][:3], ["prompt", "head", "Your prompt"])
        self.assertTrue(all(len(l) == 5 for l in lines))
        json.dumps(st)                                                     # it must be JSON-safe

    def transcript(self, sid, rows):
        d = os.path.join(self.cfg, "projects", "-w"); os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, sid + ".jsonl"), "w", encoding="utf-8") as f:
            for r in rows: f.write(json.dumps(r) + "\n")

    @staticmethod
    def desktop_row(text, at="2026-10-21T01:31:05.250Z", **over):
        """A prompt as the Claude desktop app records it: only in the transcript, its own context block first."""
        return {"type": "user", "entrypoint": "claude-desktop", "origin": {"kind": "human"}, "cwd": "/w", "sessionId": "d1", "timestamp": at,
                "message": {"role": "user", "content": [{"type": "text", "text": "<system-reminder>\nThe user started this session without choosing a "
                                                                                  "project folder.\n</system-reminder>"}, {"type": "text", "text": text}]},
                **over}

    def test_a_desktop_app_session_reads_its_prompts_from_its_transcript(self):
        history(self.cfg, [("s2", "p", SOLID)])                            # the app writes nothing to history.jsonl
        tool = {"type": "user", "origin": None, "timestamp": "2026-10-21T01:31:09Z", "message": {"content": [{"type": "tool_result", "content": "x"}]}}
        self.transcript("d1", [self.desktop_row(VAGUE), tool, self.desktop_row("ok", at="2026-10-21T01:32:00Z", isMeta=True)])
        st = self.tick("d1")
        self.assertEqual([e["text"] for e in st["entries"]], [VAGUE])     # yours, not the app's reminder, a tool result or a meta row
        self.tick("d1")
        rows = [r for r in coach.load_full(coach.HIST) if r[3] == "d1"]
        self.assertEqual([r[2] for r in rows], [VAGUE])                    # once, however often the pane asks
        self.assertEqual(rows[0][1], "/w")
        self.assertEqual(coach.prompt_key(rows[0][:3]), st["entries"][0]["key"])   # what the analysis looks the prompt up by

    def test_a_desktop_app_sessions_later_prompts_show_too(self):
        self.transcript("d1", [self.desktop_row(VAGUE)])
        self.assertEqual(len(self.tick("d1")["entries"]), 1)
        self.transcript("d1", [self.desktop_row(VAGUE), self.desktop_row(SOLID, at="2026-10-21T01:35:00Z")])
        self.assertEqual([e["text"] for e in self.tick("d1")["entries"]], [VAGUE, SOLID])

    def test_a_session_in_history_never_reads_its_transcript(self):
        history(self.cfg, [("d1", "p", VAGUE)])
        self.transcript("d1", [self.desktop_row(VAGUE)])
        self.assertEqual(len(self.tick("d1")["entries"]), 1)
        self.assertFalse(os.path.exists(os.path.join(coach.STATE, "prompts.jsonl")))

    def test_width_0_leaves_wrapping_to_the_pane(self):
        from test_watch import key_for, ADVICE
        tip = "Paste the exact error text, the HTTP status and the browser or server logs so Claude can reproduce the failure first."
        after = "Fix the bug where users cannot sign in: reproduce it, trace the login flow from the form to the session, and find the root cause."
        history(self.cfg, [("s1", "p", SOLID)])
        with open(coach.REWRITES, "w", encoding="utf-8") as f:
            f.write(json.dumps({"key": key_for(0, SOLID), "text": "AFTER: " + after, "advice": dict(ADVICE, tips=[tip], after=after)}) + "\n")
        texts = [l[2] for l in pane.tick("s1", width=0, io=self.io)["entries"][0]["lines"]]
        self.assertIn("• " + tip, texts)                                   # one line each: a side pane narrower than the
        self.assertIn(after, texts)                                        # conversation wraps them itself, once

    def test_a_new_session_with_no_prompts_is_empty(self):
        history(self.cfg, [("old", "p", VAGUE)])
        st = self.tick("brand-new")
        self.assertEqual(st["entries"], [])
        self.assertEqual(self.io.enhanced, [])

    def test_it_queues_the_newest_unanalysed_prompt_when_analysis_is_on(self):
        history(self.cfg, [("s1", "p", VAGUE)])
        st = self.tick()
        self.assertEqual(len(self.io.enhanced), 1)
        self.assertEqual(st["entries"][0]["state"], "pending")

    def test_a_second_tick_does_not_queue_the_same_prompt_again(self):
        history(self.cfg, [("s1", "p", VAGUE)])
        t = time.time()
        self.tick(now=t); self.tick(now=t + 3)
        self.assertEqual(len(self.io.enhanced), 1)

    def test_no_autopilot_while_a_standalone_panel_is_open(self):
        history(self.cfg, [("s1", "p", VAGUE)])
        open(coach.ALIVE, "w").close()
        self.tick()
        self.assertEqual(self.io.enhanced, [])

    def test_nothing_is_queued_when_the_user_turned_analysis_off(self):
        coach.set_setting("panel_ai", False)
        history(self.cfg, [("s1", "p", VAGUE)])
        st = self.tick()
        self.assertEqual(self.io.enhanced, []); self.assertFalse(st["ai"])

    def test_the_notice_shows_in_the_first_three_sessions_only(self):
        history(self.cfg, [("s1", "p", VAGUE)])
        for sid in ("a", "b", "c"):
            self.assertEqual(self.tick(sid)["notice"], NOTICE)
            self.assertEqual(self.tick(sid)["notice"], NOTICE)           # still shown on the next tick of the same session
        self.assertIsNone(self.tick("d")["notice"])

    def test_no_notice_once_the_user_chose(self):
        coach.set_setting("panel_ai", True)
        self.assertIsNone(self.tick()["notice"])

    def test_a_tick_already_running_for_this_session_queues_nothing(self):
        history(self.cfg, [("s1", "p", VAGUE)])
        open(pane.lock_path("s1"), "w").close()                           # another pane.py for s1 is mid-tick
        st = self.tick()
        self.assertEqual(self.io.enhanced, [])
        self.assertEqual([e["text"] for e in st["entries"]], [VAGUE])      # it still answers with the state

    def test_a_stale_lock_is_ignored(self):
        history(self.cfg, [("s1", "p", VAGUE)])
        open(pane.lock_path("s1"), "w").close(); os.utime(pane.lock_path("s1"), (0, 0))
        self.tick()
        self.assertEqual(len(self.io.enhanced), 1)
        self.assertFalse(os.path.exists(pane.lock_path("s1")))             # released after the tick

    def test_a_standalone_panel_on_another_session_does_not_stop_this_one(self):
        history(self.cfg, [("s1", "p", VAGUE)])
        open(coach.ALIVE, "w").close()
        with open(os.path.join(coach.STATE, "watch.session"), "w") as f: f.write("s2")
        self.tick()
        self.assertEqual(len(self.io.enhanced), 1)

    def test_a_standalone_panel_on_this_session_does_the_work(self):
        history(self.cfg, [("s1", "p", VAGUE)])
        open(coach.ALIVE, "w").close()
        with open(os.path.join(coach.STATE, "watch.session"), "w") as f: f.write("s1")
        self.tick()
        self.assertEqual(self.io.enhanced, [])

    def test_with_auto_open_off_nothing_is_sent_and_no_notice_is_used_up(self):
        coach.set_setting("auto_open_watch", False)
        history(self.cfg, [("s1", "p", VAGUE)])
        st = self.tick()
        self.assertEqual(self.io.enhanced, []); self.assertEqual(self.io.reviews, 0)
        self.assertIsNone(st["notice"])
        self.assertEqual(coach.setting("notice_sessions", []), [])

    def test_it_says_while_web_research_for_this_session_is_under_way(self):
        import discover
        history(self.cfg, [("s1", "p", VAGUE)])
        self.assertFalse(self.tick()["researching"])
        discover._mark("s1", pending=True)
        self.assertTrue(self.tick()["researching"])                        # the pane keeps checking until the finds come in
        self.assertFalse(self.tick("s2")["researching"])
        discover._mark("s1", done=True)
        self.assertFalse(self.tick()["researching"])

    def test_the_cli_prints_json(self):
        history(self.cfg, [("s1", "p", VAGUE)])
        coach.set_setting("panel_ai", False)                              # the subprocess must not spawn a real `claude`
        env = {**os.environ, "CLAUDE_CONFIG_DIR": self.cfg, "PYTHONIOENCODING": "utf-8"}
        r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "pane.py"), "--json", "--session", "s1", "--width", "60"],
                           capture_output=True, text=True, encoding="utf-8", env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["entries"][0]["text"], VAGUE)


    def write_rec(self, rec):
        with open(coach.REWRITES, "a", encoding="utf-8") as f: f.write(json.dumps(rec) + "\n")

    def test_web_suggestions_come_with_hide_and_use_actions(self):
        history(self.cfg, [("s1", "p", SOLID)])
        from test_watch import key_for, ADVICE
        self.write_rec({"key": key_for(0, SOLID), "text": "AFTER: x", "advice": ADVICE,
                        "discovery": [{"name": "GreatKit", "kind": "tool", "why": "w", "url": "https://x.example.com/g", "install": "", "stars": None, "pushed": None}]})
        st = self.tick()
        self.assertIn(["web", "itemacts", "", "", "item:x.example.com/g"], st["entries"][0]["lines"])
        self.assertIn("References (checked links from web research):", st["entries"][0]["after"])

    def test_mark_and_research_from_the_pane(self):
        import memory
        self.assertEqual(pane.main(["--mark", "dismissed", "x.example.com/g"]), 0)
        self.assertEqual(memory.statuses(), {"x.example.com/g": "dismissed"})
        self.assertEqual(pane.main(["--mark", "maybe", "x.example.com/g"]), 2)
        history(self.cfg, [("s1", "p", SOLID)])
        from test_watch import key_for, ADVICE
        key = key_for(0, SOLID)
        with mock.patch.object(coach, "spawn_research") as sr:
            self.assertEqual(pane.main(["--research", key, "--session", "s1"]), 1)          # not analysed yet: says why, sends nothing
            self.write_rec({"key": key, "text": "AFTER: x", "advice": ADVICE})
            self.assertEqual(pane.main(["--research", key, "--session", "s1"]), 0)
            coach.set_setting("research", False)
            self.assertEqual(pane.main(["--research", key]), 1)
        sr.assert_called_once_with(key)
        self.assertFalse(self.tick()["research"])

class ProveIt(unittest.TestCase):
    """The project's check while drafting: under the box (score) and in the pane (the tick)."""
    def setUp(self):
        Tick.setUp(self)
        import stackinfo
        self.scratch = mock.patch.object(stackinfo, "_scratch_roots", lambda: [os.path.join(self.cfg, "scratch")]); self.scratch.start()

    def tearDown(self):
        self.scratch.stop(); Tick.tearDown(self)

    DRAFT = "fix the parser for empty input"

    def project(self, name, files):
        d = os.path.join(self.cfg, name)
        for f, text in files.items():
            os.makedirs(os.path.dirname(os.path.join(d, f)), exist_ok=True)
            with open(os.path.join(d, f), "w", encoding="utf-8") as fh: fh.write(text)
        return d

    def transcript(self, session, edits, mode="w"):
        d = os.path.join(self.cfg, "projects", "-w"); os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, session + ".jsonl"), mode, encoding="utf-8") as f:
            f.write(json.dumps({"type": "user", "origin": {"kind": "human"}, "message": {"role": "user", "content": "go"},
                                "timestamp": "2026-12-03T10:00:00.000Z"}) + "\n")
            f.write(json.dumps({"type": "assistant", "message": {"stop_reason": "end_turn", "content":
                                [{"type": "tool_use", "name": "Edit", "input": {"file_path": e}} for e in edits]}}) + "\n")

    def setUpProjects(self):
        self.js = self.project("web", {"package.json": json.dumps({"scripts": {"test": "jest"}})})
        self.mk = self.project("tool", {"Makefile": "test:\n\t./t\n"})

    def test_score_names_the_check_of_the_edited_project(self):
        import turns
        self.setUpProjects(); self.transcript("s1", [os.path.join(self.js, "a.js")]); turns.facts("s1")
        self.assertEqual(pane.score(self.DRAFT, None, "s1")["check"], "npm test")

    def test_score_is_quiet_when_the_draft_already_says_how_to_check(self):
        self.setUpProjects()
        for d in (self.DRAFT + ", then run npm test", self.DRAFT + " until the tests pass", self.DRAFT + " and make sure it builds",
                  "!ls -la here", "/clear", "fix it"):
            self.assertIsNone(pane.score(d, self.js)["check"], d)

    def test_score_never_reads_the_transcript(self):
        import turns
        self.setUpProjects()
        self.transcript("s1", [os.path.join(self.mk, "m.c")]); turns.facts("s1")
        self.transcript("s1", [os.path.join(self.js, "a.js")] * 3, mode="a")       # grew since: the cache is stale
        with mock.patch.object(turns, "read", side_effect=AssertionError("read the transcript")):
            self.assertEqual(pane.score(self.DRAFT, self.js, "s1")["check"], "make test")     # the cache's project
            self.assertEqual(pane.score(self.DRAFT, self.js, "s2")["check"], "npm test")      # no cache: the folder's

    def test_tick_carries_the_check_and_its_line(self):
        self.setUpProjects(); self.transcript("s1", [os.path.join(self.js, "a.js")])
        history(self.cfg, [("s1", self.js, SOLID)])
        self.assertEqual(pane.tick("s1", width=80, io=self.io, project=self.js)["check"],
                         {"command": "npm test", "line": "Done when `npm test` passes: show me its output."})
        home = pane.tick("s9", width=80, io=self.io, project=os.path.expanduser("~"))["check"]
        self.assertIsNone(home["command"]); self.assertIn("[ASK: how to check]", home["line"])


class DoneCheck(unittest.TestCase):
    setUp, tearDown = ProveIt.setUp, ProveIt.tearDown
    project, transcript = ProveIt.project, ProveIt.transcript

    def proof(self, stdin, *extra):
        """pane.py --proof in-process (the temp folder is a scratch root only this process can patch), the event on stdin."""
        import contextlib, io
        out = io.StringIO()
        with mock.patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO(stdin.encode("utf-8")))), contextlib.redirect_stdout(out):
            self.assertEqual(pane.main(["--proof", "--session", "s1", *extra]), 0)
        return json.loads(out.getvalue())

    def test_tick_and_proof_agree(self):
        import turns
        js = self.project("web", {"package.json": json.dumps({"scripts": {"test": "jest"}})})
        self.transcript("s1", [os.path.join(js, "a.js")])               # edited; no answer on disk yet
        history(self.cfg, [("s1", js, SOLID)])
        self.assertIsNone(pane.tick("s1", width=80, io=self.io, project=js)["proof"])
        want = turns.proof("s1", js, answer="Fixed.")
        self.assertEqual(want["check"], "npm test")
        self.assertEqual(self.proof(json.dumps({"answer": "Fixed.", "aborted": False}), "--project", js), want)
        self.assertIsNone(self.proof(json.dumps({"answer": "Fixed.", "aborted": True}), "--project", js))
        self.assertIsNone(self.proof("not json", "--project", js))
        with open(os.path.join(self.cfg, "projects", "-w", "s1.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "assistant", "message": {"stop_reason": "end_turn", "content": [{"type": "text", "text": "Fixed."}]}}) + "\n")
        t = pane.tick("s1", width=80, io=self.io, project=js)
        self.assertEqual(t["proof"], want)
        self.assertEqual([l for l in t["entries"][-1]["lines"] if l[4] == "proof"], [["info", "task", want["text"], "", "proof"]])
        self.assertEqual(self.proof("", "--project", js), want)          # empty stdin: from the transcript

    def test_a_done_check_records_one_unproven_turn(self):
        js = self.project("web", {"package.json": json.dumps({"scripts": {"test": "jest"}})})
        d = os.path.join(self.cfg, "projects", "-w"); os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "s1.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "user", "origin": {"kind": "human"}, "message": {"role": "user",
                                "content": "fix the parser for empty input"}, "timestamp": "2026-12-03T10:00:00.000Z"}) + "\n")
            f.write(json.dumps({"type": "assistant", "message": {"stop_reason": "end_turn", "content":
                                [{"type": "tool_use", "name": "Edit", "input": {"file_path": os.path.join(js, "a.js")}}]}}) + "\n")
        done = json.dumps({"answer": "Fixed.", "aborted": False})
        self.assertEqual(self.proof(done, "--project", js)["prompt"], "fix the parser for empty input")
        self.proof(done, "--project", js)                                # asked again (a retry, a reload): still one
        self.assertIsNone(self.proof(json.dumps({"answer": "Fixed.", "aborted": True}), "--project", js))
        rows = coach.outcomes(1)
        self.assertEqual([(r["kind"], r["key"], r["head"]) for r in rows], [("unproven", "2026-12-03T10:00:00.000Z", "fix the parser for")])

    def rows(self, rows):
        d = os.path.join(self.cfg, "projects", "-w"); os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "s1.jsonl"), "w", encoding="utf-8") as f:
            for r in rows: f.write(json.dumps(r) + "\n")

    @staticmethod
    def call(cid, name, **inp):
        return {"type": "assistant", "message": {"stop_reason": "tool_use", "content": [{"type": "tool_use", "id": cid, "name": name, "input": inp}]}}

    @staticmethod
    def result(cid, err):
        return {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": cid, "is_error": err}]}}

    def typed(self, text):
        return {"type": "user", "origin": {"kind": "human"}, "message": {"role": "user", "content": text}, "timestamp": "2026-12-03T10:00:00.000Z"}

    def test_with_no_done_check_the_tab_gets_the_turns_finding(self):
        js = self.project("web", {"package.json": json.dumps({"scripts": {"test": "jest"}})})
        self.rows([self.typed("fix the parser. Never push."), self.call("a", "Edit", file_path=os.path.join(js, "a.js")),
                   self.call("b", "Bash", command="npm test"), self.result("b", True), self.call("c", "Bash", command="git push"),
                   self.result("c", False)])
        got = self.proof(json.dumps({"answer": "All fixed.", "aborted": False}), "--project", js)
        self.assertEqual(got["text"].split(",")[0], "Your last check")            # the failed check comes first
        self.assertEqual((got["key"], got["check"], got["prompt"]), ("2026-12-03T10:00:00.000Z:failed", None, "fix the parser. Never push."))
        self.assertEqual([r["kind"] for r in coach.outcomes(1)], ["unproven"])     # said done over a failing check: a wasted turn
        stopped = self.proof(json.dumps({"answer": "All fixed.", "aborted": True}), "--project", js)
        self.assertTrue(stopped["text"].startswith("You ran `git push`"))          # stopped: no claim, but the push happened

    def test_a_clean_turn_gives_null(self):
        self.rows([self.typed("explain the parser"), self.call("a", "Bash", command="git log"), self.result("a", False)])
        self.assertIsNone(self.proof(json.dumps({"answer": "It reads tokens.", "aborted": False})))

    def test_the_session_receipt(self):
        import contextlib, io
        self.rows([self.typed("fix the parser. Never push."), self.call("c", "Bash", command="git push"), self.result("c", False)])
        out = io.StringIO()
        with contextlib.redirect_stdout(out): self.assertEqual(pane.main(["--receipt", "--session", "s1"]), 0)
        self.assertIn("Receipt of this session: 1 prompt", out.getvalue())
        self.assertIn("! Went against a rule you set", out.getvalue())
        out = io.StringIO()
        with contextlib.redirect_stdout(out): self.assertEqual(pane.main(["--receipt", "--session", "nope"]), 0)
        self.assertEqual(out.getvalue().strip(), "No turns in this session yet.")


    def test_the_session_brief(self):
        import contextlib, io
        self.rows([self.typed("fix the parser, push it and open a PR. Do not merge the PR."), self.call("c", "Bash", command="git push"),
                   self.result("c", False)])
        out = io.StringIO()
        with contextlib.redirect_stdout(out): self.assertEqual(pane.main(["--brief", "--session", "s1"]), 0)
        self.assertIn("| \u2713 | push | `git push` |", out.getvalue())
        self.assertIn("| \u00b7 | open a pull request | not seen |", out.getvalue())
        self.assertIn("| \u2713 | don't merge the pull request | kept |", out.getvalue())
        out = io.StringIO()
        with contextlib.redirect_stdout(out): self.assertEqual(pane.main(["--brief", "--session", "nope"]), 0)
        self.assertIn("No checkable asks", out.getvalue())

    def test_an_unseen_ask_is_the_turns_follow_up(self):
        self.rows([self.typed("push it and open a PR"), self.call("c", "Bash", command="git push"), self.result("c", False)])
        got = self.proof(json.dumps({"answer": "Done, pushed.", "aborted": False}))
        self.assertEqual(got["kind"], "asks")
        self.assertIn("doesn't show you open a pull request", got["text"])


class Actions(unittest.TestCase):
    def test_enhance_starts_one_background_analysis(self):
        with mock.patch.object(coach, "spawn_key") as spawn, mock.patch("sys.stdout"):
            self.assertEqual(pane.main(["--enhance", "123.0:abc"]), 0)
        spawn.assert_called_once_with("123.0:abc")

    def test_analyse_with_a_session_marks_the_prompt_as_sent(self):
        with tempfile.TemporaryDirectory() as d:
            saved = coach.STATE; coach.STATE = d
            try:
                with mock.patch.object(coach, "spawn_key"), mock.patch("sys.stdout"):
                    self.assertEqual(pane.main(["--enhance", "123.0:abc", "--session", "s1"]), 0)
                ui = pane.load_ui("s1")
            finally:
                coach.STATE = saved
        self.assertIn("123.0:abc", ui["pending"]); self.assertIn("123.0:abc", ui["tried"])

    def test_install_reports_what_happened(self):
        with mock.patch.object(pane.review, "install_skill", return_value=(False, "no draft at x; run the review first")):
            with mock.patch("sys.stdout") as out:
                self.assertEqual(pane.main(["--install", "write-commit"]), 1)
        self.assertIn("no draft", "".join(c.args[0] for c in out.write.call_args_list))

    def test_no_arguments_is_an_error_not_a_crash(self):
        with mock.patch("sys.stdout"):
            self.assertEqual(pane.main([]), 2)


if __name__ == "__main__":
    unittest.main()
