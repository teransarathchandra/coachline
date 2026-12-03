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


if __name__ == "__main__":
    unittest.main()
