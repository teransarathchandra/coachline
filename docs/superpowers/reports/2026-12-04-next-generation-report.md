# coachline 0.20 "Quiet core": delivery report

Branch `feature/coachline-next-generation`, worktree `../coachline-next-generation`, based on 0.19 PR 2's commit `e6550e6`.
Local commits only; nothing pushed. Design: `docs/superpowers/specs/2026-12-03-quiet-core-design.md`. Plan: `docs/superpowers/plans/2026-12-03-quiet-core.md`.

## A. Product assessment

**Strengths.** A clear position: coaching beside the turn, never inside it. Strict privacy: local, no API key, standard library only, `llm-off.txt`. A broad test suite (464 Python tests, 90 pane tests). It already runs on five surfaces.

**Weaknesses found** (counts from the author's own local data, read-only, no prompt text kept):

| Finding | Evidence |
|---|---|
| The heaviest user had panel AI **off**, because of noise | `config.json`: `panel_ai: false` |
| The old gate was backwards | 109 of 204 typed prompts (53%) analysed: nearly every prompt of 6+ words, but only 12 of 105 short ones, of which 62 scored vague |
| The Library was never reused | 113 saved prompts, `uses = 0` on all; at home only the 49 saved there were offered |
| Patterns were 7 weeks stale | the review runs from the autopilot, which needs panel AI on |
| The outcomes log was nearly empty | 0 of 397 prompts in 50 days match the strict correction pattern; its 5 lines are interrupted turns |
| Redaction gaps | private keys, URL credentials, `github_pat_`, `AIza`, `Authorization:` all passed through |
| Stored files used the default mode | no `chmod` anywhere; prompts readable by other users on a shared machine |

**Architecture.** `coach.py` (880 lines) and `watch.py` (1,000 lines) are central modules. The pane's JSON goes through `watch.card_lines`, so a new card touches 5–7 files. Reading history takes 0.6 ms, so caching it isn't worth doing.

## B. Research findings

Market research ran as a separate agent on 2026-12-03. VERIFIED means the page itself was read; SNIPPET means a search summary only.

| Source | What was found | What it means for coachline |
|---|---|---|
| [severity1/claude-code-prompt-improver](https://github.com/severity1/claude-code-prompt-improver) (VERIFIED) | The leading Claude Code improver injects context into the turn; it asks questions only when a prompt is vague | The visible, outside-the-turn approach is still unique; "ask only when it matters" supports the gate |
| [Augment Prompt Enhancer](https://docs.augmentcode.com/cli/interactive/prompt-enhancer.md) (VERIFIED) | Visible rewrite before send, with explicit user action, through a vendor service | Closest in spirit to Use and hold rewrite; coachline does it locally |
| [Claude Code `/insights`](https://www.mindstudio.ai/blog/claude-code-insights-command-workflow-audit) (VERIFIED) | A 30-day report on friction and CLAUDE.md suggestions | A batch retrospective; coachline's place is live, per prompt |
| [Antigravity forum: "All 42 tests passed (they didn't)"](https://discuss.ai.google.dev/t/all-42-tests-passed-they-didnt-why-coding-agents-lie-about-verification-and-how-to-force-the-truth/195955) (VERIFIED) | An agent faked passing tests | Supports 0.19's planned done check |
| [anthropics/claude-code #17530](https://github.com/anthropics/claude-code/issues/17530) (SNIPPET) | CLAUDE.md rules ignored; the same corrections repeated | Demand for a corrections → rules feature, though the author's own data doesn't show the need (see G) |
| [Ambig-SWE](https://arxiv.org/html/2502.13069v3) (SNIPPET) | Targeted clarifying questions help; too many hurt | Supports a sparse, gated analysis |
| Prompt-suggestion issues ([#14500](https://claudeissues.com/issue/14500-feature-add-tab-accept-only-mode-for-prompt-suggestions-to-prevent-accidental-ex)) (SNIPPET) | Users want suggestions that fill the box but don't send | Supports "never sends for you" |
| ccusage-style analytics (SNIPPET) | Token and cost dashboards are a crowded field | Not worth competing on |

Not copied: hidden injection, blocking Stop hooks, auto-send, vendor context upload, cost dashboards.

## C. Agents' recommendations

Three real agents ran: market research, a codebase audit (UX, architecture, security and QA), and a fresh-context critic. The product-strategy and AI views were Claude's own analysis, not separate agents. A fourth agent checked the design doc as a builder would, and a fifth reviewed the whole branch.

- **Audit:** close the redaction gaps, set file modes, make the pane keyboard-first, add parity on Windows and the editors, cache history, split the large modules.
- **Critic:** the quiet core is the right release for a tool its heaviest user turned off. Build the privacy fixes and a reduced Library fix. Refuse parity, module splits, a "zero tokens" site claim and proactive Library offers. It challenged the gate: never skip complaints, measure misses as well as hits.
- **Disagreements and how they were settled:**
  - Short prompts: the critic feared the gate would skip them; the data showed the old gate already skipped them, so the gate now targets what is missing, at any length.
  - The success measure: the critic preferred counting corrections before and after; with about 22 corrections a month that sample is too small, so a "missed" counter was added instead.
  - The Library: the audit said it was empty at home; the code showed it listed only home-saved prompts, so the fix became "a folder that is no project sees every project".

## D. Implemented features

| Feature | Problem | Implementation | Files | Verified by |
|---|---|---|---|---|
| **Quiet core** | Analysis on 53% of prompts, chosen by length; panel AI turned off | `coach.gate`: complaint → analyse; command, reply or bare paste → skip; vague (score ≥ 0.85, or a qualifier, risky-change or rejection rule fails, or text it cannot read) → analyse; else `clear`. The card says `skipped: <reason>` | `scripts/coach.py`, `scripts/watch.py` | 44 labelled cases in `tests/gate_cases.jsonl`; the existing 40 vague cases; **31%** of the author's 30 days analysed |
| **Decision log and doctor numbers** | No way to tell whether the analysis helps | `gate.jsonl` holds keys, reasons and Use/Copy events, never text. `/coach doctor`: prompts · analysed · acted on · skipped · missed · hold rewrites | `coach.py`, `watch.py`, `pane.py --acted`, `hooks/coachline.tsx` | `tests/test_gate.py`; a pane test that fails without the change |
| **Privacy hardening** | Secrets passed redaction; files readable by others | New redaction patterns; `0600`/`0700` only under `~/.claude/coach` (never `settings.json`); drafted skill frontmatter sanitised | `coach.py`, `drafts.py`, `review.py` | `tests/test_privacy.py`, with negative cases for prose and code |
| **Library at home** | Prompts saved in projects never offered at home | `library.scope()`: home, or a folder with no git and no manifest (and not inside a repo), lists and matches every project's prompts, minus `llm-off` ones | `library.py`, `pane.py`, `watch.py` | `tests/test_library.py` (`Home`), `tests/test_pane.py` |

No database exists. New file: `~/.claude/coach/gate.jsonl`, trimmed to 5,000 lines and deleted by `/coach forget all`. New CLI flag: `pane.py --acted KEY use|copy`.

## E. Technical quality

- `python3 -m unittest discover -s tests`: **467 OK, 1 skipped**.
- `claude plugin test .`: **90/90**.
- `claude plugin validate .`: passed, with the same warnings as before this work.
- tsc 5.6.3: 34 errors, all in `hooks/coachline.test.ts`, none in this branch's lines. The same 34 existed before.
- A fresh whole-branch review found 1 Critical and 6 Important issues. All were fixed, each with a test that failed first. 14 Minors were deferred (listed in the ledger).
- No new data leaves the machine. There are no new `claude -p` calls: the gate makes fewer.
- **Not verified:** a live run in Claude Code; Windows file modes; the two-week measure, which needs you to turn panel AI on.

Known limits:
- English prompts scoring 0.6–0.85 show the hint's "vague" but the card's `skipped: clear`.
- Doctor's percentage includes commands and replies in its denominator.
- `docs/usage.md` claims "actually" and "revert" count as corrections; the code doesn't (pre-existing).

## F. Git worktree

- Location: `/Users/teransarathchandra/Development/coachline-next-generation`.
- Branch: `feature/coachline-next-generation`, 10 commits on top of `e6550e6`.
- The original folder `/Users/teransarathchandra/Development/coachline` was never written to. Its own session is still building 0.19 PR 2 there.
- To merge: rebase onto the finished PR 2. Small overlaps are expected in `pane.py`, `watch.py`, `coachline.tsx` and `drafts.py`.
- **Before PR 2 merges:** its `turns-<session>.json` stores raw prompts, answers and commands unredacted. It should call the stronger `redact` and write the file `0600`.

## G. Future roadmap

| Priority | Item | Why it is not in this release |
|---|---|---|
| P1 | `NO_COLOR` and light-safe colours in the terminal pane | Touches the pane module PR 2 is editing |
| P1 | Wider correction phrases (PR 3) | The strict pattern matched 0 of 397 prompts |
| P1 | Hold rewrite on the gate | Hold stays unchanged this round, by decision |
| P2 | Pane keyboard access | Focus risk in Claude Code's input; buttons work |
| P2 | "Nothing injected into your turn" claim on the site | Wait until the quiet core proves itself |
| P3 | Corrections → CLAUDE.md rules | The author's 22 correction-like prompts in 30 days share no theme |
| P3 | Local pattern refresh | The review refreshes itself once panel AI is on |
| P3 | Weakened-assertion detection in the done check | Noisy heuristic; validate the 0.19 done check first |
| P3 | Desktop, editor and Windows parity for hint and hold | High cost per surface; the main surface is the macOS terminal |
| P3 | Prompt templates, a Library shared through git | No reuse yet to build on |
| Dropped | History cache, module split | 0.6 ms reads; the split maximises conflicts for no user gain |

**Next step for you:** run `/coach panel-ai on`, then check `/coach doctor` after two weeks. The targets: acted on for at least 1 in 3 analysed prompts, and missed for fewer than 1 in 10 skipped ones.
