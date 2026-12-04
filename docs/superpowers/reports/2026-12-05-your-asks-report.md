# coachline 0.22 "Your asks": delivery report

Branch `feature/coachline-brief-ledger`, from `main` at `1c3d2e0` (PR #69), in the main folder (no worktree, as the brief asked).
Design and evidence: `docs/superpowers/specs/2026-12-05-your-asks-design.md`.

## A. What the evidence said

- **People now hand work over and walk away.** The author's turns run 21 minutes at p90, 33 ran over 15 minutes, and the next prompt
  comes 41 minutes after a turn ends at p90. In a quarter of active 10-minute windows Claude was working in two or more sessions.
- **"Which session needs me" is solved; "did it do what I asked" is not.** Claude Code's Agent View (May 2026) shows running,
  waiting and done sessions. Practitioners writing about agents that say *done* and skip an acceptance criterion propose gate agents
  or CI contracts; none reads the user's own words and checks them locally.
- **The receipt couldn't say pass or fail for this author.** 0 of 258 checks had a result: they are piped, so the exit status is tail's.
  The runner's summary that tail keeps was there in 136 of them.
- **Advice goes unused** (0.21): so this round only informs, with no model call.

## B. How the work was done

| Role | Who | Output |
|---|---|---|
| Usage research | Claude, scripts over the author's transcripts (aggregates only) | Turn lengths, gaps, concurrency, check results, the 30 git/PR sentences the author actually writes |
| Market research | Claude, web search | Agent View; the "done is a claim" literature; no local tool checks asks |
| Strategy check | Advisor model, before any code | Confirmed the direction; flagged context-mode hiding output, standing tsc errors, the `runs` shape, wording "not seen", this session as a fixture |
| Build and replay | Claude | Two modules, integration, 58 new tests (57 Python, 1 pane), replays after each change |
| Fresh-context review | A separate reviewer agent, read-only, saw only the diff and the brief | See E |

Disagreements and how they were settled:

- *Fleet dashboard vs. asks*: the dashboard was the obvious "next level"; Agent View already ships it, so it was cut.
- *An LLM reading the brief* would catch more asks; it can't meet the zero-false-finding bar and would send the brief out. The grammar
  reads less, on purpose, and says *not seen*, never *not done*.
- *The finding on long briefs*: the first replay flagged two briefs worked in stages ("I'll write the plan next, and come back for your
  approval"). The fix was not a phrase list but a rule about progress: on a long prompt the finding speaks only after another of its
  asks is seen by a real write, and never when the answer's last paragraph asks something.

## C. What shipped

| Feature | Files | Verified by |
|---|---|---|
| **Pass or fail from the output**: the runners' summaries (unittest, pytest, bun/`claude plugin test`, jest, vitest, mocha, go, cargo, rspec); only the word is kept | `scripts/verdict.py`, `scripts/turns.py`, `scripts/receipt.py` | `tests/test_verdict.py`, `tests/test_turns.py`, `tests/test_receipt.py` |
| **Your asks** on each prompt's card: done / failed / ran / only named / not seen / kept / broken, with the command or file | `scripts/brief.py`, `scripts/watch.py` | `tests/test_brief.py`, 81 labelled cases in `tests/brief_cases.jsonl` (36 negatives), `tests/test_watch.py`, a pane test on every surface |
| **Said done, but not all you asked is seen**, with Ask about it and the Tab suggestion | `brief.py`, `receipt.py`, `pane.py --proof` | `tests/test_brief.py`, `tests/test_pane.py` |
| **Went against a rule you set** for merge, worktree, commit or push to main | `brief.py` | `tests/test_brief.py` |
| **`/coach brief`**: markdown for a pull request | `pane.py --brief`, `skills/coach/SKILL.md` | `tests/test_pane.py` |
| **Handoff carries what was never seen** | `scripts/handoff.py` | `tests/test_handoff.py` |
| Fix: a PR ask lifts an earlier don't-push rule | `receipt.py` | `tests/test_brief.py` |

## D. Replay over the author's sessions

All 34 sessions with a transcript, 253 turns (`turns.read`, nothing written or sent):

| Measure | Before | After |
|---|---|---|
| Checks with a known result | 0 of 258 | 187 of 276 (109 passed, 78 failed); the count grows with this session's own runs |
| Turns with checkable asks | (none read) | 17, with 27 asks: 15 done, 1 ran, 1 only named, 7 kept, 3 not seen |
| Findings | 1 (a push after "raise the pr", counted against an earlier "never push") | **0** |

Every *not seen*, *broken* and finding was checked by hand against its transcript: the 3 *not seen* are a pull request that one
session only planned (its `gh pr create` is inside a plan file it wrote) and this session's push and pull request before they were done.
The grammar read 25 distinct asks from the author's history, all correct.

## E. Fresh-context review

A separate agent reviewed the four commits read-only, with the zero-false-finding bar as its brief, and probed the scripts with its own
inputs. Its verdict: *not shippable* as it stood. Six Important and seven Minor issues; every Important one is fixed, each with a test:

| Issue | Fix |
|---|---|
| A don't ran on past a comma: "Don't worry, merge it" read as *don't merge*, "Don't commit to main, use a worktree" as *no worktree*, so doing as asked was a broken rule | A don't carries only across *or*/*nor*; after it, a clause joined otherwise is read neither way; idioms (*don't worry*, *no problem*) forbid nothing; *don't forget to* asks |
| `gh pr merge --help` broke *don't merge* | `--help`, `-h` and dry runs are no evidence |
| *Run the tests* said not seen after `make check` or `./run_tests.sh` | Any check, test script or runner summary counts; only a runner speaks for the result |
| "Create a branch protection rule" read as a branch ask | What may follow *a branch* is limited (`for this…`, `off main`, `called x`) |
| Not seen of work done: `gh api …/pulls`, a push to `HEAD:new`, `EnterWorktree`'s branch; and `cat README.md` shown as done | All three count; a file only named is *only named*, a file written by a redirect, `tee`, `sed -i`, `cp` or `mv` is done |
| `findings()` was quadratic: 16 s on 300 turns × 60 commands | One pass per ask gives its status after every turn; that case now takes 0.26 s (a test holds it under 3 s), real sessions ≤ 56 ms |

Minor ones fixed: a subshell, `--git-dir`, `GIT_DIR=` and `git switch -` make the branch unknown; a tags-only push is no push to main;
*manually*, *in a separate terminal* and *I'll* hold an ask; the verdict patterns are linear on blank-heavy output; the turn cache keeps
only the tool names the brief reads; a tried-and-failed ask says so. Left as they are: a failure in the first of two runner calls in one
command, followed by a pass, reads as passed (a miss, never a false finding); a don't's quote is its whole sentence.

The reviewer confirmed no crash under fuzzing, the verdicts and branches line up with their commands even when results arrive late,
old caches are re-read, nothing unredacted is cached, and no finding is doubled with receipt.py's own rules.

The advisor model's last pass found two more false statuses, both fixed with tests: `tail -5 test.log` read as a passing test run
(tail's exit status), and `GH_TOKEN=$(gh auth token) gh pr create` read as nothing (the assignment hid the step).

Final checks: `python3 -m unittest discover -s tests` 605 OK, 1 skipped; `claude plugin test .` 99/99; `claude plugin validate .`
passed with the same warnings as main; tsc 5.6.3: 34 errors, all in `hooks/coachline.test.ts` and all on main before.

## F. Honest limits

- The grammar reads English and a fixed catalogue. "Keep all changes isolated to the dedicated feature branch" and "Include a
  meaningful PR description" are left to you. On the author's history, 17 of 253 turns asked for something checkable.
- *Not seen* is about this session's record. A push you made yourself in another terminal, or a PR opened through a tool whose name
  does not say so, would not show; the card and `/coach brief` say so.
- A file counts as touched when a command that worked names it; a `cat README.md` would satisfy *update the README*. This leans away from
  false *not seen* on purpose.
- The branch comes from the transcript's `gitBranch` for each call; Claude Code writes it, but it is not a public format. After `cd` or
  `git -C`, nothing is said about main.
- Not verified: a live run in the desktop app or an editor (the pane tests mount the real module on each surface), Windows.

## G. Roadmap

| Priority | Item |
|---|---|
| P1 | Measure for two weeks: how often asks are read, how often the finding fires, and whether Ask about it is pressed (doctor shows the counts) |
| P2 | More evidence kinds: a version bump, a tag or release, a deploy command, "add tests" against test files edited |
| P2 | Asks across sessions: a handoff's unseen asks re-checked in the session that continues it |
| P3 | The asks of a pasted spec's checklist (`- [ ]` items), each with the check that proves it, when a project's own data shows it is wanted |
