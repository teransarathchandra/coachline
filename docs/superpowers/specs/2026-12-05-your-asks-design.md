# coachline 0.22 "Your asks": design

Date: 2026-12-05. Branch `feature/coachline-brief-ledger`, from `main` at `1c3d2e0` (PR #69).

## The question

0.21 made each turn's card say what the turn **did** (the receipt). The question for this round: what new capability makes
coachline matter in the way people now work with Claude Code: long turns, parallel sessions, briefs pasted in and the work left to
run. The constraint carried from 0.21: every surface that *advises* went unused (0 of 158 hold rewrites sent, 0 of 22 pane analyses
acted on, 0 of 115 Library prompts reused, 0 of 26 drafted skills installed), so a new feature must **inform**.

## Evidence

The author's own sessions, 13 Oct – 5 Dec 2026, read in place (aggregates only):

| Measure | Value |
|---|---|
| Transcripts, prompts, projects (60 days) | 101, 310, 11 |
| Turn length, p50 / p75 / p90 | 1.3 / 6.1 / 21 minutes; 33 turns ran over 15 minutes |
| Time before the next prompt after a turn ends, p90 | 41 minutes (the author steps away) |
| 10-minute windows with Claude active in ≥ 2 sessions at once | 63 of 254 (25%) |
| Checks run (test, typecheck, lint, build) / with a known result | 258 / **0**: they are piped (`… \| tail -4`), so the exit status is tail's |
| Checks whose output holds a runner's summary | 136 of 254 read directly (unittest, pytest, go, bun), 2 hidden behind context-mode pointers |
| Brief-like prompts (≥ 3 list items or long with requirements) | 10 of 426, and they start the longest sessions |
| The author's sentences that ask for git or PR work | 30 distinct, from "raise the pr" to "Do not merge the PR." |

The market (searched 2026-12-05):

| Source | Finding | What it means here |
|---|---|---|
| [Agent View in Claude Code](https://code.claude.com/docs/en/agent-view) (May 2026) | One screen for background sessions: running, waiting for input, done | "Which session needs me" is solved natively. A coachline dashboard would duplicate it |
| [The skeptics of Agent View](https://dev.to/pickuma/claude-code-agent-view-why-developers-arent-sold-on-anthropics-new-cli-dashboard-4h4f) | Token spend scales with sessions; review attention does not | The scarce thing is checking the work, not finding the session |
| ["My AI agent said done. It skipped an entire acceptance criterion"](https://dev.to/t3chn/my-ai-agent-said-done-it-skipped-an-entire-acceptance-criterion-46f9), [aident.ai: verify the work](https://aident.ai/blog/verify-ai-coding-agent-tests-pass), [Cursor forum: should an agent mark its own task complete?](https://forum.cursor.com/t/should-a-coding-agent-be-allowed-to-mark-its-own-task-complete/168557) | "Done" is a claim; check it against the acceptance criteria with independent evidence | No dominant tool; most proposals are gate agents or CI contracts that the user must set up |
| "How Coding Agents Fail Their Users" (EMNLP 2026, cited in 0.21) | Rule-following, action bounds and progress reporting among the failure forms; 91% of resolutions need the user to correct the agent | Inaccurate self-reporting is the gap a local, evidence-only check can close |

## Options weighed

| Option | Verdict | Why |
|---|---|---|
| **Your asks**: the checkable asks of a prompt, held against the session's record; a finding when "done" leaves some unseen | **Built** | New information no other tool gives, from the user's own words, local, no model call, fits "inform" |
| **Pass or fail from the output** (0.21's P1) | **Built** | Without it the tests ask and the failed-check finding cannot speak for this author: 0 of 258 checks had a result |
| Multi-session dashboard | Cut | Agent View does it natively |
| A model reading the brief into acceptance criteria and judging each | Cut | An LLM judge of "done" can't meet the zero-false-finding bar, costs a call per turn, and sends the brief out |
| Running the check for the user | Cut | Principle 2: nothing is run or sent for you |
| Provenance notes in git (which prompt made which commit) | Cut | The author strips tool attribution from their commits on purpose |
| Inferred scope ("edited files you didn't name") | Still cut | 0.21's reasons stand: no data to tune against |

## Design

- `verdict.py`: the last summary line of each runner it knows, in the output's last 6,000 characters; any failing runner fails the
  run. Whole summary lines only (`FAILED (failures=2)`, `=== 2 failed, 10 passed in 1.2s ===`, ` 97 pass` / ` 0 fail`), never a word in a
  log; no typecheck or lint output, so standing type errors never become a failed check.
- `turns.py` (cache shape 3): per command, the verdict word, and the `gitBranch` Claude Code wrote on the call's record; the turn's
  other tool calls with their failure. The output is read where it lies and never kept.
- `receipt.status`: a check's own exit status when it is the check's, else the runners' verdict.
- `brief.py`:
  - **Grammar**: sentences of what you typed, fenced code, `>` quotes and headings left out. A sentence is split into clauses
    (`,` `;` `and` `or` `then` `but`); a clause must open with a catalogue verb phrase. A clause that opens with don't/never turns it
    and every clause after it into don'ts. A conditional or hedge holds what follows it; a question is read only as a polite request
    (`can you push it?`). Push and commit don'ts are receipt.py's own rules, reused.
  - **Evidence**: `git checkout -b`/`switch -c`/`branch X`, `git worktree add`, `EnterWorktree`, `gh pr create|merge`, an MCP
    server's create or merge pull request tool, `git push`/`commit` (receipt.ran), the tests' last run with its result, files edited, or
    named in a command that worked. A commit is on main by the call's `gitBranch`, or a checkout earlier in the same command; after `cd`
    or `git -C` the branch is unknown and nothing is said. A local `git merge` never breaks *don't merge*.
  - **Windows**: an ask holds for every later turn, until a prompt asks the same thing again either way; a PR ask also asks for its push
    and commit.
  - **Findings**: *Said done, but not all you asked is seen* needs a completed turn that claims done (turns.claims), whose answer's
    last paragraph asks nothing, which did work, and either is a short prompt's own turn (≤ 60 words) or comes after another ask of the
    same prompt was seen by a real write; each ask is reported once. *Went against a rule you set* for merge, worktree and main, never
    after a compaction (as 0.21's rules).
- **Surfaces**: the card's *Your asks* section (facts, no button), the findings through the receipt's existing Ask about it and Tab
  suggestion, `/coach brief` as markdown for a pull request, the handoff's last line, doctor's count.

## Ship bar

As 0.21: replay every finding over the author's transcripts and review each by hand; zero false findings; every status that says
*not seen* or *broken* checked against the transcript.
