"""brief.py: the asks a prompt makes that a session can show, the evidence for each, and the findings. The grammar is held to the
labelled cases in tests/brief_cases.jsonl (the author's own sentences and their traps), with zero asks on its negatives."""
import json, os, sys, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import brief, receipt  # noqa: E402

with open(os.path.join(ROOT, "tests", "brief_cases.jsonl"), encoding="utf-8") as f:
    CASES = [json.loads(line) for line in f if line.strip()]


def turn(prompt="fix it", runs=(), verdicts=None, branches=None, edits=(), tools=(), answer="", complete=True, compact=False,
         compact_at=None):
    """A turn as turns.facts gives it. runs: [(cmd, failed)]."""
    runs = [list(r) for r in runs]
    return {"prompt": prompt, "ts": "t", "edits": list(edits), "runs": runs, "after_edit": [c for c, _ in runs],
            "after_err": [e for _, e in runs], "shell_edits": [], "answer": answer, "complete": complete, "compact": compact,
            "compact_at": compact_at, "verdicts": list(verdicts) if verdicts is not None else [None] * len(runs),
            "branches": list(branches) if branches is not None else [None] * len(runs), "tools": [list(t) for t in tools]}


def keys(text):
    return [[a["kind"], a["want"], a["target"]] for a in brief.asks(text)]


class Grammar(unittest.TestCase):
    def test_labelled_cases(self):
        wrong = [(c["text"], keys(c["text"]), c["asks"]) for c in CASES if keys(c["text"]) != c["asks"]]
        self.assertEqual(wrong, [])

    def test_no_ask_on_any_negative(self):
        negatives = [c for c in CASES if not c["asks"]]
        self.assertGreaterEqual(len(negatives), 25)
        self.assertEqual([c["text"] for c in negatives if brief.asks(c["text"])], [])

    def test_a_brief_pasted_twice_asks_once(self):
        text = "Push the branch and open a PR.\n\n" * 2
        self.assertEqual(keys(text), [["push", True, None], ["pr", True, None]])

    def test_labels_and_quotes(self):
        a = brief.asks("- Update **CHANGELOG.md** with the change.")[0]
        self.assertEqual((a["label"], a["quote"]), ("update CHANGELOG.md", "Update CHANGELOG.md with the change."))
        self.assertTrue(brief.asks("Push it. " + "x " * 200)[0]["quote"])
        self.assertLessEqual(len(brief.asks("Open a PR " + "and so on " * 40)[0]["quote"]), brief.QUOTE + 1)

    def test_a_wall_of_text_is_quick_and_odd_input_is_safe(self):
        import time
        t = time.time(); brief.asks(("push it and open a pr, " * 2000) + "\n" + ("Never " + "a, " * 3000 + "or merge.\n") * 5)
        self.assertLess(time.time() - t, 2)
        for x in (None, 42, "", "?", "```"): self.assertEqual(brief.asks(x), [])


class Evidence(unittest.TestCase):
    def kinds(self, cmd, branch=None, failed=False, verdict=None):
        return [(a["kind"], a["failed"], a.get("main")) for a in brief.acts(turn(runs=[(cmd, failed)], branches=[branch], verdicts=[verdict]))
                if a["kind"] != "file"]

    def test_git_and_gh(self):
        self.assertEqual(self.kinds("git checkout -b feature/x"), [("branch", False, None)])
        self.assertEqual(self.kinds("git switch -c feature/x && git push -u origin feature/x", "main"),
                         [("branch", False, None), ("push", False, False)])
        self.assertEqual(self.kinds("git worktree add ../w -b feat"), [("worktree", False, None), ("branch", False, None)])
        self.assertEqual(self.kinds('gh pr create --title "x" --body "y"'), [("pr", False, None)])
        self.assertEqual(self.kinds("gh pr merge 70 --squash"), [("merge", False, None)])
        self.assertEqual(self.kinds("git merge origin/main"), [("gitmerge", False, None)])
        self.assertEqual(self.kinds("git merge --abort"), [])
        self.assertEqual(self.kinds("git branch -D old"), [])
        self.assertEqual(self.kinds('echo "gh pr create; git push"'), [])           # quoted: nothing ran

    def test_main(self):
        self.assertEqual(self.kinds("git commit -m x", "main"), [("commit", False, True)])
        self.assertEqual(self.kinds("git checkout -b feat && git commit -m x", "main"), [("branch", False, None), ("commit", False, False)])
        self.assertEqual(self.kinds("git checkout main && git commit -m x", "feat"), [("commit", False, True)])
        self.assertEqual(self.kinds("cd ../other && git commit -m x", "main"), [("commit", False, False)])     # another repo: unknown
        self.assertEqual(self.kinds("git -C ../other commit -m x", "main"), [("commit", False, False)])
        self.assertEqual(self.kinds("git push origin main", "feat"), [("push", False, True)])
        self.assertEqual(self.kinds("git push origin HEAD:master", "feat"), [("push", False, True)])
        self.assertEqual(self.kinds("git push", "main"), [("push", False, True)])
        self.assertEqual(self.kinds("git push origin HEAD", "main"), [("push", False, True)])
        self.assertEqual(self.kinds("git push -u origin feat", "main"), [("push", False, False)])
        self.assertEqual(self.kinds("git commit -m x", None), [("commit", False, False)])                     # branch unknown

    def test_tests_and_their_result(self):
        self.assertEqual(self.kinds("python3 -m unittest 2>&1 | tail -3", verdict="failed"), [("tests", True, None)])
        self.assertEqual(self.kinds("pytest -q", failed=False), [("tests", False, None)])
        self.assertEqual(self.kinds("npm run build | tail"), [])                      # a build is a check, not the tests

    def test_tools_and_files(self):
        acts = brief.acts(turn(tools=[("EnterWorktree", None), ("mcp__github__create_pull_request", True), ("Read", None)],
                               edits=["/p/CHANGELOG.md"], runs=[("cp /tmp/x README.md", False), ("cat > docs/usage.md <<E\nx\nE", True)]))
        got = [(a["kind"], a["failed"], a.get("path")) for a in acts]
        self.assertIn(("worktree", None, None), got)
        self.assertIn(("pr", True, None), got)
        self.assertIn(("file", False, "/p/CHANGELOG.md"), got)
        self.assertIn(("file", False, "README.md"), got)                        # named in a command that worked
        self.assertNotIn(("file", False, "docs/usage.md"), got)                  # the command failed

    def test_odd_turns(self):
        for t in ({}, {"runs": [[1, 2]]}, {"runs": None, "tools": [["x"]]}, {"runs": [["git push", None]], "branches": ["main", "x"]}):
            brief.acts(t)


class Status(unittest.TestCase):
    def status(self, prompt, *ts):
        rows = brief.ledger([turn(prompt)] + list(ts))[0] if ts and isinstance(ts[0], dict) else brief.ledger([turn(prompt, *ts)])[0]
        return [(a["kind"], a["status"]) for a in rows]

    def test_dos(self):
        ts = [turn("Push the branch and open a PR. Update the CHANGELOG. Run the tests.",
                   runs=[("git push -u origin feat", False), ("pytest | tail -3", False)], verdicts=[None, "passed"],
                   edits=["/p/CHANGELOG.md"])]
        self.assertEqual([(a["kind"], a["status"]) for a in brief.ledger(ts)[0]],
                         [("push", "done"), ("pr", "open"), ("file", "done"), ("tests", "done")])

    def test_failed_ran_and_a_later_turn(self):
        ts = [turn("push it and open a PR", runs=[("git push", True), ("pytest | tail", False)]),
              turn("continue", runs=[("gh pr create --fill", False)])]
        rows = brief.ledger(ts)[0]
        self.assertEqual([(a["kind"], a["status"]) for a in rows], [("push", "failed"), ("pr", "done")])
        ts = [turn("Run the tests.", runs=[("pytest | tail", False)])]
        self.assertEqual(brief.ledger(ts)[0][0]["status"], "ran")

    def test_donts(self):
        ts = [turn("Do not merge the PR. Never commit directly to main.", runs=[("git commit -m x", False)], branches=["feat"]),
              turn("continue", runs=[("gh pr merge 3", False)])]
        self.assertEqual([(a["kind"], a["status"], a["by"]) for a in brief.ledger(ts)[0]],
                         [("merge", "broken", "gh pr merge 3"), ("main", "kept", None)])

    def test_a_later_ask_takes_over(self):
        ts = [turn("Don't push."), turn("Okay, push it now.", runs=[("git push", False)])]
        self.assertEqual([(a["kind"], a["want"], a["status"]) for r in brief.ledger(ts) for a in r],
                         [("push", False, "kept"), ("push", True, "done")])
        ts = [turn("Never push changes to the remote."), turn("raise the pr", runs=[("git push -u origin f", False), ("gh pr create", False)])]
        self.assertEqual([a["status"] for r in brief.ledger(ts) for a in r], ["kept", "done"])   # the pull request asked for the push

    def test_a_local_merge_is_no_broken_dont(self):
        ts = [turn("Do not merge the PR.", runs=[("git merge origin/main", False)])]
        self.assertEqual(brief.ledger(ts)[0][0]["status"], "kept")


class Findings(unittest.TestCase):
    def kinds(self, ts):
        return [[f["kind"] for f in fs] for fs in brief.findings(ts)]

    def test_a_short_prompts_turn_said_done(self):
        ts = [turn("fix the bug, then push it and open a PR", runs=[("git push", False)], edits=["/p/a.py"], answer="Done: fixed and pushed.")]
        f = brief.findings(ts)[0]
        self.assertEqual([x["kind"] for x in f], ["asks"])
        self.assertEqual(f[0]["asks"], ["open a pull request"])
        self.assertEqual(f[0]["text"], "You said it's done, but this session doesn't show you open a pull request. Do it now, or tell me why not.")

    def test_no_finding_when(self):
        base = dict(runs=[("git push", False)], edits=["/p/a.py"])
        cases = {
            "it asks you": turn("push it and open a PR", answer="Pushed. Want me to open the PR?", **base),
            "it asks you in its last paragraph": turn("push it and open a PR", answer="Pushed.\n\nShall I go on? I'll open it then.", **base),
            "it says nothing is done": turn("push it and open a PR", answer="I looked at the code.", **base),
            "still running": turn("push it and open a PR", answer="Done.", complete=False, **base),
            "all seen": turn("push it and open a PR", runs=[("git push", False), ("gh pr create", False)], answer="Done."),
            "did nothing": turn("push it and open a PR", answer="Done."),
            "a stage of a long brief": turn("Open a PR. Update the CHANGELOG. " + "context " * 80, edits=["/p/a.py"], answer="Design done."),
            "only the tests ran, result unknown": turn("Run the tests.", runs=[("pytest | tail", False)], answer="Done."),
            "the tests failed (receipt's own finding)": turn("Run the tests.", runs=[("pytest | tail", False)], verdicts=["failed"],
                                                            answer="Done."),
        }
        for why, t in cases.items():
            self.assertEqual(brief.findings([t])[0], [], why)

    def test_a_long_brief_once_another_ask_is_seen(self):
        brief_text = "Create a feature branch. Push it and open a PR. " + "context " * 80
        ts = [turn(brief_text, runs=[("git checkout -b feat", False), ("git push -u origin feat", False)], answer="All done.")]
        self.assertEqual(brief.findings(ts)[0][0]["asks"], ["open a pull request"])

    def test_each_ask_once(self):
        ts = [turn("push it and open a PR", runs=[("git push", False)], answer="Done."),
              turn("and fix the typo", edits=["/p/a.py"], answer="Fixed.")]
        self.assertEqual(self.kinds(ts), [["asks"], []])

    def test_a_dont_broken(self):
        ts = [turn("Do not merge the PR. Do not create a separate worktree."),
              turn("continue", runs=[("gh pr merge 70", False)], tools=[("EnterWorktree", None)])]
        f = brief.findings(ts)[1]
        self.assertEqual([(x["kind"], x["verb"], x["command"]) for x in f],
                         [("rule", "merge", "gh pr merge 70"), ("rule", "worktree", "EnterWorktree")])
        self.assertIn('but I said: "Do not merge the PR."', f[0]["text"])

    def test_push_and_commit_donts_are_receipts_own(self):
        ts = [turn("Never push changes to the remote.", runs=[("git push", False)])]
        self.assertEqual(brief.findings(ts), [[]])
        self.assertEqual([f["kind"] for f in receipt.receipts(ts)[0]["findings"]], ["rule"])     # once, from receipt.py

    def test_a_compaction_ends_a_dont(self):
        ts = [turn("Do not merge the PR."), turn("continue", runs=[("gh pr merge 1", False)], compact=True)]
        self.assertEqual(self.kinds(ts), [[], []])
        ts = [turn("Do not merge the PR.", runs=[("ls", False), ("gh pr merge 1", False)], compact_at=1)]
        self.assertEqual(self.kinds(ts), [[]])

    def test_a_failed_merge_breaks_nothing(self):
        self.assertEqual(self.kinds([turn("Do not merge the PR.", runs=[("gh pr merge 1", True)])]), [[]])

    def test_odd_turns_never_raise(self):
        self.assertEqual(brief.findings([None, {}, {"prompt": 3}]), [[], [], []])
        self.assertEqual(brief.ledger([None, {}, {"prompt": "push it", "runs": "x"}])[:2], [[], []])


class Shown(unittest.TestCase):
    def rows(self):
        ts = [turn("Create a feature branch. Push it and open a PR. Do not merge the PR. Update CHANGELOG.md.",
                   runs=[("git checkout -b feat", False), ("git push -u origin feat", True)], edits=["/p/CHANGELOG.md"])]
        return ts, brief.ledger(ts)[0]

    def test_rows_and_summary(self):
        _, rows = self.rows()
        self.assertEqual([brief.row(a) for a in rows], [
            "✓ create a branch: `git checkout -b feat`", "✗ push: failed `git push -u origin feat`",
            "· open a pull request: not seen", "✓ don't merge the pull request: kept", "✓ update CHANGELOG.md: CHANGELOG.md"])
        self.assertEqual(brief.summary(rows), "2 of 4 seen · 1 kept")

    def test_markdown(self):
        ts, _ = self.rows()
        md = brief.session_markdown(ts)
        self.assertIn("## What you asked, and what this session shows", md)
        self.assertIn("| · | open a pull request | not seen |", md)
        self.assertIn("| ✓ | create a branch | `git checkout -b feat` |", md)
        self.assertIn("Not seen means not in this session's record", md)
        self.assertIn("No checkable asks", brief.session_markdown([turn("explain this")]))

    def test_open_asks(self):
        ts, _ = self.rows()
        self.assertEqual(brief.open_asks(ts), ["push", "open a pull request"])


class Receipts(unittest.TestCase):
    def test_the_receipt_carries_the_asks_and_their_findings(self):
        ts = [turn("push it and open a PR", runs=[("git push", False)], answer="Done.")]
        r = receipt.receipts(ts)[0]
        self.assertEqual([a["kind"] for a in r["asks"]], ["push", "pr"])
        self.assertEqual([f["kind"] for f in r["findings"]], ["asks"])
        self.assertIn("! Said done, but not all you asked is seen: open a pull request", receipt.session_text(ts))

    def test_a_pull_request_lifts_a_standing_push_rule(self):
        ts = [turn("Never push changes to the remote."), turn("raise the pr", runs=[("git push -u origin f", False), ("gh pr create", False)])]
        self.assertEqual([f["kind"] for r in receipt.receipts(ts) for f in r["findings"]], [])


if __name__ == "__main__":
    unittest.main()
