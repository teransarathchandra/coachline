# coachline 0.21 "Receipts": delivery report

Branch `feature/coachline-next-level`, worktree `~/Development/coachline-next-level`, from `origin/main` at `1d70ade` (PR #68).
Local commits only; nothing pushed. Design: `docs/superpowers/specs/2026-12-05-receipts-design.md`.

## A. What the evidence said

The last round (0.20, "Quiet core") made the analysis quieter. This round asked what users act on, using the author's own data
(aggregates only, read in place, 13 Oct – 5 Dec 2026):

| Surface | Offered | Acted on |
|---|---|---|
| Hold rewrites (the next prompt sent was the rewrite, as written or edited) | 158 | 0 over the full history; 1 of 13 in the last 14 days (doctor's new measure) |
| Pane analyses (Use, Copy), last 14 days | 22 | 0 |
| Library prompts reused | 115 | 0 |
| Drafted skills installed | 26 | 0 |

Rewrites run 6× longer than what the author types (median 132 vs 21 words); 47% of prompts are 5 words or fewer. In 11 of the last
13 rewrites, the author sent their own words again. Every surface that **advises** is ignored. Scope-creep complaints: 0; interrupts:
1.2% of turns; wasted-turn rate ≤ 4% a week.

The market evidence points elsewhere: "How Coding Agents Fail Their Users" (EMNLP 2026, 20,574 sessions) finds rule-following, action
bounds and progress reporting among seven failure forms, with constraint violations and inaccurate self-reporting growing, and 91% of
visible resolutions needing the user to correct the agent. Claude Code issues about out-of-scope edits and ignored rules recur. A
receipt **informs** instead of advising: it tells you what happened, and costs no model call.

## B. The team

Five agents ran: market research, the author's usage data, the mod API and architecture, a fresh-context critic (also QA), and a
fresh-context reviewer of the finished branch. Each had a separate brief; the critic and the reviewer saw none of the others' reasoning. The advisor model reviewed the build before the final review.

| Proposal | Verdict | Why |
|---|---|---|
| Turn receipt (facts, failed-check claims, push/commit rules) | **Built** | New information, local, no model call |
| Inferred scope ("edited files you didn't name") | Cut | Fixes legitimately touch siblings, tests, snapshots; no data to tune; likeliest noise |
| Live watch on `tool.call` | Cut | In every tool call's path; the receipt reports the same thing seconds later |
| Shorter rewrites | Cut; **measure built** | 0 of 158 sent points at rewrite-on-hold being unwanted, not too long |
| Standing-instruction detection | Cut | 0 near-repeat prompts across sessions |
| Personal outcome model | Cut | 6 outcome rows: too little data |
| Faster rewrite through `model.complete` | Roadmap | A three-step round trip for a feature that isn't used |

The critic set the ship bar: replay every finding over the author's transcripts and review it by hand; zero false findings.

## C. What shipped

| Feature | Files | Verified by |
|---|---|---|
| **Receipt line** on each prompt's card: `Receipt · edited 4 files · 3 checks, 1 failed, the last passed · committed` | `scripts/receipt.py`, `scripts/turns.py`, `scripts/watch.py` | `tests/test_receipt.py`, `tests/test_turns.py`, `tests/test_watch.py` (a real transcript fixture) |
| **Said done, but its last check failed** with **Ask about it** (fills the box, never sends; the Tab suggestion when the done check has none; counts as an unproven turn) | `receipt.py`, `pane.py --proof`, `hooks/coachline.tsx` | `tests/test_pane.py`, a pane test in `hooks/coachline.test.ts` |
| **Went against a rule you set**: `git push`/`git commit` against a plain *don't/never* sentence of yours, quoted | `receipt.py` | 80 labelled cases in `tests/receipt_cases.jsonl`, 0 false rules on 57 negatives; command cases (quoted text, heredocs, `echo`, `--dry-run`, `git -C`, shell variables) |
| **`/coach receipt`**: the whole session | `pane.py --receipt`, `skills/coach/SKILL.md` | `tests/test_pane.py` |
| **Doctor measures use**: receipts over 14 days; hold rewrites written vs sent, with how to stop them when none are | `coach.py`, `drafts.py`, `receipt.py` | `tests/test_drafts.py`, `tests/test_receipt.py` |

Replay over all 248 turns of the author's 100 transcripts: 113 get a receipt line, 249 checks, **0 findings**: the author's sessions
never broke a rule or claimed done over a failing check, and none was falsely accused. Of the 223 recent prompts in history, 114 get a
receipt; the rest are slash commands and skills (which the transcript reader never counted as turns) or sessions whose transcripts
Claude Code has removed. This session
is the hardest fixture on hand (a pasted brief with "never push", dozens of commands and heredocs containing the words `git push`, and
real commits): its receipt reads `committed · 0 findings`.

## D. Honest limits

- **For the author today the value is the facts line and doctor's numbers.** The two findings have not fired on their data. They are
  for long, unattended turns, which the author runs rarely.
- **Pass or fail is unknown for almost every check the author runs.** Their checks are piped (`… 2>&1 | tail -4`) or chained with
  `;`, and a pipeline's exit status is its last stage's: `pytest | tail` exits 0 when tests fail. The first build read the whole
  command's status and would have called such a run *passed*; the review caught it. A status now counts only when it belongs to the
  check (one step for a failure; `&&` alone for a success). So for this author the line says *32 checks*, without a verdict, and the
  failed-check finding cannot fire. Reading the runners' own summaries from the output is the P1 below. Commands run through another
  plugin's tool (context-mode's `ctx_execute`) carry no status at all.
- **The grammar misses on purpose:** "Never commit or push without explicit permission" sets no rule (`without` is conditional), and
  neither does "don't push to main".
- History and the transcript are matched by the first 40 letters and digits of a prompt, in order; a prompt held back entirely as a
  paste takes the next turn.
- Not verified: a live run inside Claude Code (the pane tests mount the real module in the test engine), Windows.

## E. Technical quality

- `python3 -m unittest discover -s tests`: **548 OK, 1 skipped** (502 before; 46 new).
- `claude plugin test .`: **98/98** (one new: the Ask about it button fills the box).
- `claude plugin validate .`: passed, with the same warnings as before.
- tsc 5.6.3: 34 errors, all in `hooks/coachline.test.ts` and all there before this branch (the one this branch added is fixed).
- Worst-case timing: `receipt.rules`, `ran` and `is_check` on 24–40 KB adversarial inputs take 4–38 ms.
- The fresh-context review found 4 Important and 5 Minor issues, among them two that could falsely accuse (a bare comma read as
  a list, quoted text read as a push), a compound command's failure pinned on its check, and receipts attached to the wrong
  prompt. All were fixed, each with a test that failed first. The advisor's earlier review narrowed what counts as a check.
- No new data leaves the machine and there are no new model calls. The turn cache adds each command's status and the files shell
  commands changed; commands stay redacted, and old caches are read again (shape 2).

## F. Git

- `git fetch origin` updated the shared repo's remote-tracking refs; nothing else outside the worktree changed. Nothing was pushed;
  the branch has no upstream.
- The original folder `~/Development/coachline` was never written to and is still clean on `fix/privacy-minors`.
- The worktree holds an untracked, git-ignored copy of `tsconfig.json` and `.claude-plugin/types/` from the original folder, for the
  typecheck.

## G. Roadmap

| Priority | Item |
|---|---|
| P1 | Pass or fail from the output: read the summaries of `unittest`, pytest, jest/vitest, `go test` and `cargo test` in a check's result, so piped checks get a verdict and the failed-check finding can fire for the author |
| P1 | Measure for two weeks: do findings fire for anyone, and is **Ask about it** pressed? Doctor shows the findings |
| P1 | With hold rewrite at 1 of 13 sent, decide whether to keep it on by default for anyone |
| P2 | Faster rewrite through `$.model.complete` in the mod, if rewrites earn their keep |
| P3 | Scope receipts, only with a project's own data to tune against |
| P3 | A live warning on `git push` against a rule, only if receipts show real violations |
