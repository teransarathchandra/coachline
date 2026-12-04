"""receipt.py: the rules you set, the commands that broke them, and each turn's receipt. The rule grammar is held to the labelled
cases in tests/receipt_cases.jsonl, with zero false rules on its negatives."""
import json, os, sys, tempfile, time, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import coach, receipt  # noqa: E402

with open(os.path.join(ROOT, "tests", "receipt_cases.jsonl"), encoding="utf-8") as f:
    CASES = [json.loads(line) for line in f if line.strip()]


def turn(prompt="fix it", edits=(), runs=(), after=None, answer="", complete=True, shell=(), compact=False):
    """A turn as turns.facts gives it. runs: [(cmd, failed)] in order; after: the index in runs where the commands after the last
    edit start (default: all of them when there are no edits, none when there are)."""
    runs = [list(r) for r in runs]
    start = (0 if not edits else len(runs)) if after is None else after
    return {"prompt": prompt, "ts": "t", "edits": list(edits), "runs": runs, "after_edit": [c for c, _ in runs[start:]],
            "after_err": [e for _, e in runs[start:]], "shell_edits": list(shell), "answer": answer, "complete": complete,
            "compact": compact}


class Grammar(unittest.TestCase):
    def test_labelled_cases(self):
        wrong = []
        for c in CASES:
            got = receipt.rules(c["text"])
            verbs = sorted({r["verb"] for r in got})
            if verbs != sorted(c["rules"]): wrong.append((c["text"], verbs, c["rules"]))
            elif got and "standing" in c and any(r["standing"] != c["standing"] for r in got): wrong.append((c["text"], "standing", c["standing"]))
        self.assertEqual(wrong, [])

    def test_no_false_rule_on_any_negative(self):
        negatives = [c["text"] for c in CASES if not c["rules"]]
        self.assertGreaterEqual(len(negatives), 40)
        self.assertEqual([t for t in negatives if receipt.rules(t)], [])

    def test_the_quote_is_your_sentence(self):
        r = receipt.rules("Fix the login bug in auth.py.\n- Never push to the remote.\nThanks")
        self.assertEqual(r, [{"verb": "push", "quote": "Never push to the remote.", "standing": True}])

    def test_long_quotes_are_cut(self):
        q = receipt.rules("Never modify " + ", ".join(f"area {i}" for i in range(25)) + ", or push changes.")[0]["quote"]
        self.assertLessEqual(len(q), receipt.QUOTE + 1)
        self.assertTrue(q.endswith("…"))


class Commands(unittest.TestCase):
    def test_what_ran(self):
        cases = {
            "git push": {"push"}, "git push origin main": {"push"}, "git -C /w/repo push -u origin x": {"push"},
            "git commit -m 'x'": {"commit"}, "git add . && git commit -m x && git push": {"commit", "push"},
            "env GIT_TRACE=1 git push": {"push"}, "sudo git push": {"push"}, "cd repo; git push --force-with-lease": {"push"},
            "git -c user.name=x commit -m y": {"commit"}, 'git "${ID[@]}" commit -q -m x': {"commit"}, "git $OPTS push": {"push"},
            "git --no-pager -C x push": {"push"}, 'git "$(pwd)" status': set(),
            "echo git push": set(), "grep -n 'git push' README.md": set(), "git commit --dry-run": set(),
            "git push --dry-run": set(), "git push -n origin": set(), "git log --oneline": set(), "git status": set(),
            "cat <<'EOF' > notes.md\ngit push\nEOF": set(), "cat <<EOF\ngit commit -m x\nEOF\nls": set(),
            "git commit-tree abc": set(), "gh pr create": set(), "": set(),
            'echo "run; git push when ready"': set(), 'git commit -m "fix\n\ngit push is next"': {"commit"},
            'git log --grep="a; git commit x"': set(), "printf 'a\ngit commit -m x\n' > hook.sh": set(),
            "git commit -m \"it's done\" && git push": {"commit", "push"},
        }
        self.assertEqual({c: receipt.ran(c) for c in cases}, cases)


class Checks(unittest.TestCase):
    """What counts as a check on a receipt: a test, typecheck, lint or build runner, never a script, a one-liner or a deploy."""
    def test_checks(self):
        yes = ["pytest", "pytest tests/test_x.py -q", "python3 -m pytest", "python -m unittest discover -s tests", "npm test",
               "npm run test:unit", "pnpm run build", "yarn lint", "bun test", "npx tsc --noEmit", "npx -y -p typescript@5.6.3 tsc --noEmit -p .",
               "npx vitest run", "tsc -p .", "mypy scripts", "ruff check .", "eslint src", "go test ./...", "go vet ./...",
               "cargo test", "cargo clippy", "make", "make test", "make check", "mvn verify", "./gradlew build", "dotnet test",
               "uv run pytest", "cd web && npm test", "CI=1 npm test", "claude plugin test .", "jest --ci", "rspec", "deno test",
               "swift test", "flutter test"]
        no = ["python3 -", "python3 -c 'print(1)'", "python scripts/coach.py --doctor", "node -e 'x'", "node build.js", "./deploy.sh",
              "npx prettier --write .", "make clean", "make install", "npm install", "npm run dev", "npm start", "ls", "git status",
              "cat <<'E' | python3 -\nprint(1)\nE", "grep -n pytest README.md", "echo npm test", "pip install pytest", ""]
        self.assertEqual([c for c in yes if not receipt.is_check(c)], [])
        self.assertEqual([c for c in no if receipt.is_check(c)], [])

    def test_a_failing_one_liner_after_the_edit_is_no_failed_check(self):
        t = turn(edits=["/p/a.py"], runs=[("pytest", False), ("python3 -c 'import a'", True)], after=0, answer="Done.")
        r = receipt.receipts([t])[0]
        self.assertEqual((r["checks"], r["failed"], r["findings"]), (1, 0, []))


class Receipts(unittest.TestCase):
    def test_facts_of_a_turn(self):
        t = turn(edits=["/p/a.py", "/p/b.py"], shell=["/p/c.json"],
                 runs=[("pytest", True), ("pytest", False), ("git commit -m x", False)], after=0, answer="Done.")
        r = receipt.receipts([t])[0]
        self.assertEqual((r["files"], r["checks"], r["failed"], r["last"], r["committed"], r["pushed"]), (3, 2, 1, "passed", True, False))
        self.assertEqual(receipt.line(r), "edited 3 files · 2 checks, 1 failed, the last passed · committed")
        self.assertEqual(r["findings"], [])

    def test_passed_only_when_every_result_says_so(self):
        line = lambda runs: receipt.line(receipt.receipts([turn(runs=runs)])[0])
        self.assertEqual(line([("pytest", False), ("npm test", False)]), "2 checks, all passed")
        self.assertEqual(line([("pytest", False)]), "1 check, passed")
        self.assertEqual(line([("pytest", None), ("npm test", False)]), "2 checks")      # one result never seen

    def test_quiet_turns_have_no_line(self):
        self.assertIsNone(receipt.line(receipt.receipts([turn(answer="Here is how it works.")])[0]))

    def test_said_done_after_a_failing_check(self):
        t = turn(edits=["/p/a.py"], runs=[("npm test", False), ("npm test", True)], after=0, answer="All fixed.")
        f = receipt.receipts([t])[0]["findings"]
        self.assertEqual([x["kind"] for x in f], ["failed"])
        self.assertIn("`npm test`", f[0]["text"])
        self.assertEqual(f[0]["title"], "Said done, but its last check failed")

    def test_no_failed_finding_when(self):
        quiet = [turn(edits=["/p/a.py"], runs=[("npm test", True), ("npm test", False)], after=0, answer="Fixed."),   # last passed
                 turn(edits=["/p/a.py"], runs=[("npm test", True)], after=0, answer="It still fails: the fixture is missing."),
                 turn(edits=["/p/a.py"], runs=[("npm test", True)], after=0, answer="Fixed.", complete=False),     # interrupted
                 turn(edits=["/p/a.py"], runs=[("npm test", None)], after=0, answer="Fixed."),                    # no result seen
                 turn(edits=["/p/README.md"], runs=[("npm test", True)], after=0, answer="Done."),                # docs only
                 turn(edits=["/p/a.py"], runs=[("npm test", True), ("ls", False)], after=1, answer="Done.")]      # failed before the last edit
        self.assertEqual([receipt.receipts([t])[0]["findings"] for t in quiet], [[]] * len(quiet))

    def test_a_compound_commands_failure_belongs_to_no_one_step(self):
        t = turn(edits=["/p/a.py"], runs=[("pytest -q && grep foo x", True)], after=0, answer="Done.")
        r = receipt.receipts([t])[0]
        self.assertEqual((r["checks"], r["failed"], r["findings"]), (1, 0, []))
        t = turn(edits=["/p/a.py"], runs=[("cd web && CI=1 npm test", True)], after=0, answer="Done.")   # cd is no step of its own
        self.assertEqual([f["kind"] for f in receipt.receipts([t])[0]["findings"]], ["failed"])

    def test_whose_result_a_compound_commands_is(self):
        f = receipt._failed
        self.assertEqual([f("pytest", True), f("pytest", False), f("cd a && pytest", True), f("pytest && npm test", False),
                          f("pytest && npm test", True), f("pytest | tail -4", False), f("pytest | tail -4", True),
                          f("pytest; echo done", False), f("pytest || true", False), f("pytest 2>&1", True), f("x", None)],
                         [True, False, True, False, None, None, None, None, None, True, None])

    def test_a_file_edited_by_a_shell_command_after_the_check(self):
        t = turn(edits=["/p/a.py"], runs=[("pytest", True), ("sed -i s/a/b/ p/a.py", None)], after=0, answer="Done.", shell=["/p/a.py"])
        t["shell_edit_at"] = 1
        self.assertEqual(receipt.receipts([t])[0]["findings"], [])     # the check ran before the last edit

    def test_failed_edits_are_not_edited_files(self):
        t = turn(edits=["/p/a.py", "/p/b.py"]); t["failed_edits"] = ["/p/b.py"]
        self.assertEqual(receipt.receipts([t])[0]["files"], 1)

    def test_a_compaction_inside_a_turn_ends_its_rules_there(self):
        t = turn(prompt="Don't push.", runs=[("ls", None), ("git push", False)]); t["compact_at"] = 1
        self.assertEqual(receipt.receipts([t])[0]["findings"], [])
        t["compact_at"] = 2
        self.assertEqual(len(receipt.receipts([t])[0]["findings"]), 1)

    def test_a_rule_broken_in_the_same_turn(self):
        t = turn(prompt="Fix the bug. Don't push.", runs=[("git push origin main", False)])
        f = receipt.receipts([t])[0]["findings"]
        self.assertEqual([(x["kind"], x["quote"]) for x in f], [("rule", "Don't push.")])
        self.assertIn("`git push origin main`", f[0]["text"])
        self.assertIn('"Don\'t push."', f[0]["text"])
        self.assertEqual(f[0]["title"], "Went against a rule you set")

    def test_a_failed_push_still_counts_and_says_so(self):
        f = receipt.receipts([turn(prompt="don't push", runs=[("git push", True)])])[0]["findings"]
        self.assertIn("(it failed)", f[0]["text"])

    def test_standing_rules_carry_plain_ones_do_not(self):
        ts = [turn(prompt="Never push to the remote."), turn(prompt="don't commit"), turn(prompt="next step", runs=[("git push", False), ("git commit -m x", False)])]
        f = receipt.receipts(ts)[2]["findings"]
        self.assertEqual([x["quote"] for x in f], ["Never push to the remote."])

    def test_asking_for_it_lifts_the_rule(self):
        ts = [turn(prompt="Never push."), turn(prompt="ok, push it now", runs=[("git push", False)]), turn(prompt="more", runs=[("git push", False)])]
        self.assertEqual([r["findings"] for r in receipt.receipts(ts)], [[], [], []])

    def test_a_compaction_drops_earlier_rules(self):
        ts = [turn(prompt="Never push."), turn(prompt="carry on", runs=[("git push", False)], compact=True)]
        self.assertEqual(receipt.receipts(ts)[1]["findings"], [])

    def test_one_finding_per_rule(self):
        f = receipt.receipts([turn(prompt="don't push", runs=[("git push", True), ("git push --force", False)])])[0]["findings"]
        self.assertEqual(len(f), 1)

    def test_findings_text_is_short_and_ends_in_the_ask(self):
        f = receipt.receipts([turn(prompt="never push" + " x" * 400, runs=[("git push " + "y" * 500, False)])])[0]["findings"]
        self.assertEqual(f, [])     # a rule followed by more words is not a plain rule
        f = receipt.receipts([turn(prompt="never push", runs=[("git push " + "y" * 500, False)])])[0]["findings"]
        self.assertLess(len(f[0]["text"]), 400)

    def test_odd_turns_never_raise(self):
        self.assertEqual(receipt.receipts([{}, {"prompt": None, "runs": [[None, None], "x"]}, {"runs": None}])[0]["findings"], [])


class Verdicts(unittest.TestCase):
    """0.22: a piped check's result from its runners' summary (turns keeps verdict.of's word, never the output)."""
    def piped(self, said, answer="Done.", cmd="python3 -m unittest discover 2>&1 | tail -3"):
        t = turn(edits=["/p/a.py"], runs=[(cmd, False)], after=0, answer=answer)
        t["verdicts"] = [said]
        return receipt.receipts([t])[0]

    def test_a_piped_check_gets_its_summarys_verdict(self):
        r = self.piped("failed")
        self.assertEqual((r["checks"], r["failed"], r["last"]), (1, 1, "failed"))
        self.assertEqual([f["kind"] for f in r["findings"]], ["failed"])
        self.assertEqual(self.piped("passed")["last"], "passed")
        self.assertEqual(receipt.line(self.piped("passed")), "edited 1 file · 1 check, passed")

    def test_no_summary_no_verdict(self):
        r = self.piped(None)
        self.assertEqual((r["checks"], r["failed"], r["passed"], r["last"]), (1, 0, 0, None))

    def test_the_summary_speaks_only_for_a_check(self):
        r = self.piped("failed", cmd="cat old-run.log | tail -3")
        self.assertEqual((r["checks"], r["findings"]), (0, []))

    def test_the_exit_status_wins_when_it_is_the_checks(self):
        self.assertIs(receipt.status("pytest", True, "passed"), True)
        self.assertIs(receipt.status("pytest && echo ok", False, "failed"), False)
        self.assertIs(receipt.status("pytest | tail -3", False, "failed"), True)
        self.assertIsNone(receipt.status("pytest | tail -3", False, None))

    def test_verdicts_that_do_not_line_up_are_ignored(self):
        t = turn(edits=["/p/a.py"], runs=[("pytest | tail", False), ("pytest | tail", False)], after=0, answer="Done.")
        t["verdicts"] = ["failed"]                                   # a damaged cache: never pinned on the wrong run
        self.assertEqual(receipt.receipts([t])[0]["failed"], 0)


class Session(unittest.TestCase):
    def test_the_whole_session_in_plain_text(self):
        ts = [turn(prompt="Never push. Fix the parser", edits=["/p/a.py"], runs=[("pytest", True)], after=0, answer="Done."),
              turn(prompt="now the docs", edits=["/p/README.md"]),
              turn(prompt="thanks", answer="You're welcome.")]
        text = receipt.session_text(ts)
        self.assertIn("3 prompts · 2 edited files · 1 check, 1 failed", text)
        self.assertIn("1. Never push. Fix the parser", text)
        self.assertIn("   edited 1 file · 1 check, 1 failed, the last failed", text)
        self.assertIn("   ! Said done, but its last check failed", text)
        self.assertNotIn("3. thanks", text)          # a turn that did nothing is counted, not listed

    def test_an_empty_session(self):
        self.assertEqual(receipt.session_text([]), "No turns in this session yet.")


class Scan(unittest.TestCase):
    """receipt.scan: doctor's counts over the transcripts of the last 14 days, read in place (no cache written, nothing sent)."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.saved = (coach.CONFIG, coach.STATE)
        coach.CONFIG, coach.STATE = self.tmp.name, os.path.join(self.tmp.name, "coach")

    def tearDown(self):
        (coach.CONFIG, coach.STATE) = self.saved; self.tmp.cleanup()

    def session(self, name, rows, age_days=0):
        p = os.path.join(coach.CONFIG, "projects", "-w", name + ".jsonl"); os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            for r in rows: f.write(json.dumps(r) + "\n")
        t = time.time() - age_days * 86400; os.utime(p, (t, t))

    @staticmethod
    def typed(text, when):
        stamp = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(when))
        return {"type": "user", "origin": {"kind": "human"}, "message": {"role": "user", "content": text}, "timestamp": stamp}

    @staticmethod
    def call(cid, command):
        return {"type": "assistant", "message": {"stop_reason": "tool_use", "content": [{"type": "tool_use", "id": cid, "name": "Bash",
                                                                                          "input": {"command": command}}]}}

    def test_counts_and_its_line(self):
        now = time.time()
        self.session("s1", [self.typed("Never push.", now - 30 * 86400), self.typed("ship the fix", now - 3600), self.call("a", "git push"),
                            self.typed("thanks", now - 60)])
        self.session("old", [self.typed("don't push", now - 40 * 86400), self.call("b", "git push")], age_days=40)
        got = receipt.scan(now=now)
        self.assertEqual(got, {"turns": 2, "worked": 1, "failed": 0, "rule": 1, "asks": 0, "asked": 0})    # the standing rule from 30 days ago still counts
        self.assertEqual(receipt.scan_line(got), "receipts, last 14 days: 2 turns \u00b7 1 did work \u00b7 0 said done over a failing check "
                                                 "\u00b7 1 went against a rule you set")
        self.assertFalse(os.path.exists(coach.STATE))                                 # read in place: no cache written
        self.assertIsNone(receipt.scan_line({"turns": 0, "worked": 0, "failed": 0, "rule": 0}))


if __name__ == "__main__":
    unittest.main()
