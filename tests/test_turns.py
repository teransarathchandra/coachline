import json, os, sys, tempfile, time, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import coach, stackinfo  # noqa: E402
import turns  # noqa: E402


def user(text, ts="2026-12-03T10:00:00.000Z", **kw):
    return dict({"type": "user", "origin": {"kind": "human"}, "message": {"role": "user", "content": text}, "timestamp": ts}, **kw)


def tool(name, stop="tool_use", **inp):
    return {"type": "assistant", "message": {"stop_reason": stop, "content": [{"type": "tool_use", "name": name, "input": inp}]}}


def say(text, stop="end_turn"):
    return {"type": "assistant", "message": {"stop_reason": stop, "content": [{"type": "text", "text": text}]}}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); c = self.cfg = self.tmp.name
        self.saved = (coach.CONFIG, coach.STATE)
        coach.CONFIG, coach.STATE = c, os.path.join(c, "coach")
        os.makedirs(coach.STATE)
        self.scratch = mock.patch.object(stackinfo, "_scratch_roots", lambda: [os.path.join(c, "scratch")]); self.scratch.start()
        self.path = os.path.join(c, "projects", "-w", "s1.jsonl")

    def tearDown(self):
        self.scratch.stop(); (coach.CONFIG, coach.STATE) = self.saved; self.tmp.cleanup()

    def write(self, rows, mode="w"):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, mode, encoding="utf-8") as f:
            for r in rows: f.write((r if isinstance(r, str) else json.dumps(r)) + "\n")


class Read(Base):
    def test_a_turn_its_edits_commands_answer_and_end(self):
        self.write([user("fix a"), tool("Bash", command="ls"), tool("Edit", file_path="/p/a.py"), tool("Bash", command="pytest"),
                    say("Fixed."), user("next", ts="2026-12-03T10:05:00.000Z"), tool("Bash", command="make")])
        t = turns.read("s1")
        self.assertEqual([x["prompt"] for x in t], ["fix a", "next"])
        self.assertEqual(t[0]["edits"], ["/p/a.py"])
        self.assertEqual(t[0]["after_edit"], ["pytest"])          # ls ran before the last edit
        self.assertEqual(t[0]["answer"], "Fixed.")
        self.assertTrue(t[0]["complete"])
        self.assertEqual(t[0]["ts"], "2026-12-03T10:00:00.000Z")
        self.assertFalse(t[1]["complete"])                          # its last record asked for a tool: still running
        self.assertEqual(t[1]["after_edit"], ["make"])              # no edits: every command

    def test_verdicts_branches_and_other_tools(self):
        def call(cid, name, branch=None, **inp):
            r = {"type": "assistant", "message": {"stop_reason": "tool_use", "content": [{"type": "tool_use", "id": cid, "name": name, "input": inp}]}}
            if branch: r["gitBranch"] = branch
            return r

        def result(cid, text, err=None):
            b = {"type": "tool_result", "tool_use_id": cid, "content": [{"type": "text", "text": text}]}
            if err is not None: b["is_error"] = err
            return {"type": "user", "message": {"role": "user", "content": [b]}}
        self.write([user("go"), call("a", "Bash", "main", command="python3 -m unittest 2>&1 | tail -3"),
                    result("a", "Ran 3 tests in 0.1s\n\nFAILED (failures=1)\n", False),
                    call("b", "EnterWorktree", "main", label="x"), result("b", "ok"),
                    call("c", "Bash", "feat/x", command="git commit -m x"), result("c", "1 file changed"),
                    call("d", "mcp__github__create_pull_request", title="t"), result("d", "denied", True),
                    call("e", "Bash", None, command="npm test"), say("Done.")])
        t = turns.read("s1")[0]
        self.assertEqual(t["verdicts"], ["failed", None, None])     # the output is read, never kept: only its verdict
        self.assertEqual(t["branches"], ["main", "feat/x", None])
        self.assertEqual(t["tools"], [["EnterWorktree", None], ["mcp__github__create_pull_request", True]])
        self.assertNotIn("FAILED", json.dumps(t))

    def test_turn_duration_ends_a_turn(self):
        self.write([user("go"), say("Working on it.", stop=None), {"type": "system", "subtype": "turn_duration"}])
        self.assertTrue(turns.read("s1")[0]["complete"])

    def test_edit_tools_sidechains_and_shells(self):
        self.write([user("go"), tool("MultiEdit", file_path="/p/a.py"), tool("Write", file_path="/p/b.py"),
                    tool("NotebookEdit", notebook_path="/p/n.ipynb"),
                    dict(tool("Edit", file_path="/p/side.py"), isSidechain=True), dict(user("sub prompt"), isSidechain=True),
                    tool("mcp__plugin_context-mode_context-mode__ctx_execute", language="shell", code="npm test"),
                    tool("mcp__plugin_context-mode_context-mode__ctx_execute", language="python", code="print(1)"),
                    tool("PowerShell", command="go test ./..."),
                    tool("mcp__x__ctx_batch", commands=["cargo test", {"command": "make"}, {"label": "x"}]),
                    say("Done.")])
        t = turns.read("s1")
        self.assertEqual(len(t), 1)
        self.assertEqual(t[0]["edits"], ["/p/a.py", "/p/b.py", "/p/n.ipynb"])
        self.assertEqual(t[0]["after_edit"], ["npm test", "go test ./...", "cargo test", "make"])

    def test_each_commands_failure_shell_edits_and_compactions(self):
        def run(cid, command):
            return {"type": "assistant", "message": {"stop_reason": "tool_use", "content": [
                {"type": "tool_use", "id": cid, "name": "Bash", "input": {"command": command}}]}}

        def result(cid, err=None, **extra):
            b = {"type": "tool_result", "tool_use_id": cid, "content": "x"}
            if err is not None: b["is_error"] = err
            return dict({"type": "user", "message": {"role": "user", "content": [b]}}, **extra)
        self.write([user("go"), run("a", "pytest"), result("a", True), tool("Edit", file_path="/p/a.py"),
                    run("b", "pytest"), result("b", False), run("c", "sed -i s/x/y/ b.json"),
                    result("c", None, toolUseResult={"bashEditDiff": {"changedFiles": ["/p/b.json", 7], "files": []}}),
                    run("d", "git push"), say("Done."),
                    {"type": "system", "subtype": "compact_boundary"}, user("next", ts="2026-12-03T10:05:00.000Z"), say("ok")])
        t = turns.read("s1")
        self.assertEqual(t[0]["runs"], [["pytest", True], ["pytest", False], ["sed -i s/x/y/ b.json", None], ["git push", None]])
        self.assertEqual(t[0]["after_edit"], ["pytest", "sed -i s/x/y/ b.json", "git push"])
        self.assertEqual(t[0]["after_err"], [False, None, None])
        self.assertEqual(t[0]["shell_edits"], ["/p/b.json"])
        self.assertEqual(t[0]["edits"], ["/p/a.py"])                 # the done check's edits stay the edit tools'
        self.assertEqual((t[0]["compact"], t[1]["compact"]), (False, True))

    def test_declined_calls_failed_edits_late_results_and_compactions_inside_a_turn(self):
        def call(cid, name, **inp):
            return {"type": "assistant", "message": {"stop_reason": "tool_use", "content": [{"type": "tool_use", "id": cid, "name": name, "input": inp}]}}

        def result(cid, err, content="x", **extra):
            return dict({"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": cid, "is_error": err,
                                                                                    "content": content}]}}, **extra)
        no = "The user doesn't want to proceed with this tool use. The tool use was rejected."
        self.write([user("go"), call("a", "Bash", command="npm test"), result("a", True, [{"type": "text", "text": no}]),
                    call("e1", "Edit", file_path="/p/a.py"), result("e1", True, "String to replace not found"),
                    call("e2", "Edit", file_path="/p/b.py"), result("e2", False),
                    call("b", "Bash", command="pytest"), result("b", True), call("s", "Bash", command="sed -i x b"),
                    result("s", False, toolUseResult={"bashEditDiff": {"changedFiles": ["/p/b.py"]}}),
                    {"type": "system", "subtype": "compact_boundary"}, call("c", "Bash", command="git push"),
                    user("next", ts="2026-12-03T10:05:00.000Z"), result("c", True)])
        t = turns.read("s1")[0]
        self.assertEqual(t["runs"], [["npm test", None], ["pytest", True], ["sed -i x b", False], ["git push", True]])   # declined: no result
        self.assertEqual(t["failed_edits"], ["/p/a.py"])
        self.assertEqual((t["shell_edit_at"], t["compact_at"]), (2, 3))
        self.assertEqual(t["shell_edits"], ["/p/b.py"])

    def test_a_result_for_another_turns_call_is_ignored(self):
        self.write([user("go"), {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "zz", "is_error": True}]}},
                    say("ok")])
        self.assertEqual(turns.read("s1")[0]["runs"], [])

    def test_odd_rows_and_no_transcript(self):
        self.assertEqual(turns.read("nope"), [])
        self.write(["{not json", json.dumps([1]), json.dumps({"type": "assistant", "message": "x"}), json.dumps(user("go")),
                    json.dumps({"type": "assistant", "message": {"content": [7, {"type": "tool_use", "name": "Edit", "input": None}]}}),
                    json.dumps(say("ok"))])
        t = turns.read("s1")
        self.assertEqual([(x["prompt"], x["edits"], x["answer"]) for x in t], [("go", [], "ok")])


class Facts(Base):
    def test_cached_until_the_transcript_changes(self):
        self.write([user("go"), tool("Edit", file_path="/p/a.py"), say("Done.")])
        real, calls = turns.read, []
        with mock.patch.object(turns, "read", lambda s: calls.append(s) or real(s)):
            a = turns.facts("s1"); b = turns.facts("s1")
            self.assertEqual(len(calls), 1); self.assertEqual(a, b)
            self.assertEqual(a["files"], ["/p/a.py"])
            time.sleep(0.01); self.write([user("more", ts="2026-12-03T11:00:00.000Z")], mode="a")
            self.assertEqual(len(turns.facts("s1")["turns"]), 2); self.assertEqual(len(calls), 2)

    def test_cached_never_reads_the_transcript(self):
        self.assertIsNone(turns.cached("s1"))
        self.write([user("go"), tool("Edit", file_path="/p/a.py"), say("Done.")])
        turns.facts("s1")
        self.write([user("more", ts="2026-12-03T11:00:00.000Z")], mode="a")
        with mock.patch.object(turns, "read", side_effect=AssertionError("read the transcript")):
            self.assertEqual(turns.cached("s1")["files"], ["/p/a.py"])     # stale, as it is

    SECRET = "postgres://bob:hunter2@db/app"
    TOKEN = "github_pat_11ABCDEFG0123456789_abcdefghijklmnopqrstuvwxyz"

    def test_the_cache_and_the_facts_hold_no_secrets(self):
        self.write([user(f"connect to {self.SECRET}"), tool("Bash", command=f"GH={self.TOKEN} gh pr list"),
                    tool("Edit", file_path="/Users/alice/p/a.py"), tool("Bash", command=f"psql {self.SECRET}"),
                    say(f"Fixed: it uses {self.SECRET} now.")])
        miss, hit = turns.facts("s1"), turns.facts("s1")
        with open(os.path.join(coach.STATE, "turns-s1.json"), encoding="utf-8") as f: stored = f.read()
        for text in (stored, json.dumps(miss), json.dumps(hit)):
            self.assertNotIn("hunter2", text); self.assertNotIn("abcdefghijklmnopqrstuvwxyz", text)
        self.assertEqual(miss, hit)
        t = miss["turns"][0]
        self.assertTrue(t["prompt"].startswith("connect to ")); self.assertTrue(t["answer"].startswith("Fixed: "))
        self.assertEqual(miss["files"], ["/Users/alice/p/a.py"])       # paths find the project; they are not secrets

    @unittest.skipIf(os.name == "nt", "file modes are POSIX")
    def test_the_cache_is_private(self):
        self.write([user("go"), say("Done.")])
        old = os.umask(0o022)
        try: turns.facts("s1")
        finally: os.umask(old)
        self.assertEqual(os.stat(os.path.join(coach.STATE, "turns-s1.json")).st_mode & 0o777, 0o600)

    def test_a_cache_written_before_redaction_is_read_again(self):
        self.write([user(f"connect to {self.SECRET}"), say("Done.")])
        key = [[self.path, os.path.getsize(self.path), os.stat(self.path).st_mtime_ns]]
        with open(os.path.join(coach.STATE, "turns-s1.json"), "w", encoding="utf-8") as f:
            json.dump({"turns": [{"prompt": f"connect to {self.SECRET}", "ts": "", "edits": [], "after_edit": [], "answer": "Done.",
                                  "complete": True}], "files": [], "key": key}, f)
        self.assertNotIn("hunter2", json.dumps(turns.facts("s1")))

    def test_every_command_is_redacted_too(self):
        self.write([user("go"), tool("Bash", command=f"psql {self.SECRET}"), tool("Edit", file_path="/p/a.py"), say("Done.")])
        t = turns.facts("s1")["turns"][0]
        self.assertEqual(len(t["runs"]), 1)
        self.assertNotIn("hunter2", json.dumps(t))

    def test_a_cache_of_the_older_shape_is_read_again(self):
        self.write([user("go"), tool("Bash", command="pytest"), say("Done.")])
        key = [[self.path, os.path.getsize(self.path), os.stat(self.path).st_mtime_ns]]
        with open(os.path.join(coach.STATE, "turns-s1.json"), "w", encoding="utf-8") as f:     # 0.20: redacted, no runs
            json.dump({"turns": [{"prompt": "go", "ts": "", "edits": [], "after_edit": ["pytest"], "answer": "Done.", "complete": True}],
                       "files": [], "key": key, "redacted": True}, f)
        self.assertIsNone(turns.cached("s1"))
        self.assertEqual(turns.facts("s1")["turns"][0]["runs"], [["pytest", None]])
        self.assertNotIn("hunter2", json.dumps(turns.cached("s1")))

    def test_sweep_removes_caches_written_before_redaction(self):
        old, new = (os.path.join(coach.STATE, f"turns-{n}.json") for n in ("raw", "new"))
        with open(old, "w") as f: json.dump({"turns": [{"prompt": self.SECRET}], "files": []}, f)
        self.write([user("go"), say("Done.")]); turns.facts("s1"); os.replace(os.path.join(coach.STATE, "turns-s1.json"), new)
        coach.sweep()
        self.assertFalse(os.path.exists(old)); self.assertTrue(os.path.exists(new))

    def test_sweep_removes_stale_turn_caches(self):
        p = os.path.join(coach.STATE, "turns-old.json")
        with open(p, "w") as f: f.write("{}")
        old = time.time() - (coach.STALE_DAYS + 1) * 86400; os.utime(p, (old, old))
        coach.sweep()
        self.assertFalse(os.path.exists(p))


class Project(Base):
    def test_most_edited_project_else_the_folder(self):
        a, b = os.path.join(self.cfg, "A"), os.path.join(self.cfg, "B")
        for d in (a, b): os.makedirs(d); open(os.path.join(d, "package.json"), "w").close()
        f = {"files": [os.path.join(a, "x.ts"), os.path.join(b, "y.ts"), os.path.join(a, "z.ts")]}
        self.assertEqual(turns.project(f, b), os.path.realpath(a))
        self.assertEqual(turns.project({"files": []}, b), os.path.realpath(b))
        self.assertEqual(turns.project(None, os.path.join(b, "src")), os.path.realpath(b))
        self.assertIsNone(turns.project(None, os.path.expanduser("~")))
        self.assertIsNone(turns.project(None, None))


class Proof(Base):
    def setUp(self):
        super().setUp()
        self.web = os.path.join(self.cfg, "web"); os.makedirs(self.web)
        with open(os.path.join(self.web, "package.json"), "w") as f: json.dump({"scripts": {"test": "jest"}}, f)
        self.a = os.path.join(self.web, "a.js")

    def turn(self, *rows, answer="Fixed: the parser handles empty input now.", stop="end_turn"):
        self.write([user("fix the parser")] + list(rows) + ([say(answer, stop=stop)] if answer is not None else []))
        return turns.proof("s1", self.web)

    def test_edited_said_done_ran_nothing(self):
        self.assertEqual(self.turn(tool("Edit", file_path=self.a)),
                         {"key": "2026-12-03T10:00:00.000Z", "text": "Prove it works: run `npm test` and show me the output.",
                          "check": "npm test", "prompt": "fix the parser"})

    def test_no_check_known_asks_how(self):
        self.write([user("fix it"), tool("Edit", file_path="/nowhere/x.js"), say("Done.")])
        self.assertEqual(turns.proof("s1", None)["text"], "Prove it works: show me the command output that proves it [ASK: how to check].")

    def test_quiet_when_any_condition_fails(self):
        self.assertIsNone(self.turn(tool("Edit", file_path=self.a), tool("Bash", command="cd web && npm test")))
        self.assertIsNone(self.turn(tool("Edit", file_path=self.a), tool("Bash", command="pytest -q")))      # a runner, not the check
        self.assertIsNone(self.turn(tool("Edit", file_path=self.a),
                                    tool("mcp__plugin_context-mode_context-mode__ctx_execute", language="shell", code="npm test")))
        self.assertIsNone(self.turn(tool("Bash", command="ls")))                                           # no edits
        self.assertIsNone(self.turn(tool("Edit", file_path=self.a), answer="I couldn't find the cause."))
        self.assertIsNone(self.turn(tool("Edit", file_path=self.a), answer="Fixed.", stop="tool_use"))     # still running
        self.assertIsNone(self.turn(tool("Edit", file_path=os.path.join(self.web, "notes.md"))))           # docs only
        self.assertIsNone(self.turn(tool("Write", file_path=os.path.join(self.cfg, "scratch", "t.py"))))   # scratch only

    def test_only_the_last_turn(self):
        self.write([user("fix"), tool("Edit", file_path=self.a), say("Fixed."), user("thanks", ts="2026-12-03T10:09:00.000Z"),
                    say("You're welcome.")])
        self.assertIsNone(turns.proof("s1", self.web))

    def test_the_events_answer_wins_over_the_transcript(self):
        self.turn(tool("Edit", file_path=self.a), answer=None)          # the final record is not on disk yet
        self.assertIsNone(turns.proof("s1", self.web))
        self.assertEqual(turns.proof("s1", self.web, answer="All set: it works now.")["check"], "npm test")
        self.assertIsNone(turns.proof("s1", self.web, answer="Fixed.", aborted=True))

    def test_claims(self):
        for t in ("Done.", "Fixed the redirect.", "I implemented the export.", "It works now.", "The page is working now.",
                  "That should work now.", "All set.", "Resolved: the cache is cleared.", "Finished the migration."):
            self.assertTrue(turns.claims(t), t)
        self.assertTrue(turns.claims("I couldn't run the tests, but the fix is done."))
        for t in ("This is not done yet.", "The redirect isn't fixed.", "I couldn't find the cause.", "Here is the plan.",
                  "Nothing is done yet.", "Not all tests are done.", "This is not yet fully done.", "When you're done, run it.",
                  "Once you are done, restart it.", "Fixed-step lane added."):
            self.assertFalse(turns.claims(t), t)

    def test_runs(self):
        for c in ("npm test", "pnpm run build", "yarn typecheck", "npx tsc --noEmit", "pytest", "python3 -m unittest discover -s tests",
                  "go test ./...", "cargo build", "make", "claude plugin test .", "python3 scripts/pane.py --json", "node dist/cli.js",
                  "cd web && npm test", "FOO=1 npm run test:unit", "./run_tests.sh",
                  "bash scripts/verify.sh --all", "sh scripts/test.sh", "pnpm exec vitest run tests/tokens.test.ts",
                  "pnpm --filter web test", "npm --prefix web test", "uv run pytest", "poetry run pytest -q", "bundle exec rspec",
                  "swift test", "flutter test", "py -m pytest", "python3 - <<'EOF'\nimport x\nEOF", "dart test", "phpunit"):
            self.assertTrue(turns.ran(c), c)
        for c in ("ls", "cat a.py", "git status", "grep -n make x.py", "echo npm test", "npm i", "pnpm add vitest", "npm install"):
            self.assertFalse(turns.ran(c), c)
        self.assertTrue(turns.ran("just verify", "just verify"))           # the project's own check, whatever it is


if __name__ == "__main__":
    unittest.main()
