# coachline 0.20 "Quiet core": delivery report

Branch `feature/coachline-next-generation`, worktree `../coachline-next-generation`, rebased onto `main` at `50ff498` (0.19 PR 2 merged as #63).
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

- `python3 -m unittest discover -s tests`: **478 OK, 1 skipped** (after the rebase onto `main`).
- `claude plugin test .`: **94/94**.
- `claude plugin validate .`: passed, with the same warnings as before this work.
- tsc 5.6.3: 34 errors, all in `hooks/coachline.test.ts`, none in this branch's lines. The same 34 existed before.
- A fresh whole-branch review found 1 Critical and 6 Important issues. All were fixed, each with a test that failed first. 14 Minors were deferred (listed in the ledger).
- No new data leaves the machine. There are no new `claude -p` calls: the gate makes fewer.
- **Not verified:** a live run in Claude Code; Windows file modes; the two-week measure, which needs you to turn panel AI on.
- **The "missed" number undercounts.** Replaying the gate over the last 30 days gives 5 misses among 94 skipped prompts (5%), all found through complaint words. The correction phrases match none of the author's prompts, so a skipped prompt followed by a correction is never counted. Read "missed" as a lower bound until PR 3 widens the phrases.

Known limits:
- English prompts scoring 0.6–0.85 show the hint's "vague" but the card's `skipped: clear`.
- Doctor's percentage includes commands and replies in its denominator.
- `docs/usage.md` claims "actually" and "revert" count as corrections; the code doesn't (pre-existing).

## F. Git worktree

- Location: `~/Development/coachline-next-generation`.
- Branch: `feature/coachline-next-generation`, 10 commits on top of `main` (`50ff498`), already rebased.
  - Two conflicts, both resolved by keeping both sides: `pane.py` (`--proof` and `--acted`) and `docs/usage.md` (Prove it and the gate paragraph).
- The original folder `~/Development/coachline` was never written to. Only this branch's ref moved. That folder is now on `feat/wasted-turn-evidence`, where another session is building PR 3.
- The commit "wip: gate decision log…" says one test still fails. It was fixed in the next commit, "test: Use and Copy of an analysis are counted in the pane".
- **A gap in `main`:** PR 2 merged with `turns-<session>.json` storing raw prompts, answers and commands, unredacted. This branch's session-start sweep makes the file `0600`, but its content stays raw, and new files keep the default mode until that sweep. Fix it in `turns.py`, likely in PR 3, which reads turn data: call `coach.redact` and `coach.private`. Per the decision for this round, this branch doesn't touch `turns.py`.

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

## Rulings made during the build

1. **The gate's threshold.** T = 0.85, counting the qualifier, risky-change and rejection rules, gives 31%, one point over the 20–30% target. Without the qualifier rule it would be 29%, but "handle this carefully and make it good…" would be skipped. Cost if wrong: about 2% more analyses.
2. **Done-when and evidence rules no longer trigger analysis.** Their fix already shows on the card. Cost if wrong: long prompts lacking a done criterion get no advice from Claude.
3. **A bare "fail" is not a complaint word** (only fails, failed, failing). Cost if wrong: such prompts are judged by vagueness instead.
4. **Existing tests updated for the new gate.** A one-liner test was renamed, and a motion fixture uses a vague prompt. No behaviour cost.
5. **The gate's safe wrapper is `coach.gate_verdict`**, because `coach.verdict` already existed.
6. **The skipped reason shows only on prompts that have a card** (3+ words). Shorter prompts never had one.
7. **"No project" means `library.scope()` returns None**: the home folder, or a folder with no git and no manifest and not inside a repo. Cost if wrong: a project with neither is treated as home and lists every project's prompts.
8. **Two Library tests changed** to the new rule (no project → every project's prompts). A check that another project sees only its own was added.
9. **English prompts scoring 0.6–0.85** show the hint's "vague" but `skipped: clear` on the card. T was tuned to the agreed band. Cost if wrong: mildly vague prompts go without Claude's advice; they keep the hint and Analyse.

## Deferred minors from the final review

1. `REPLY` swallows short instructions ("great, now make it faster").
2. The `Authorization:` rule eats prose and paths ("Authorization: middleware/permissions.ts should…").
3. A private-key header with no END line drops the rest of the prompt.
4. PGP private key blocks are not redacted.
5. A password containing `@` leaks its tail in URL credentials.
6. The decision log's dedupe also matches Use/Copy lines, so a decision after an early Copy isn't logged.
7. Doctor's analysed % counts commands and replies in its denominator, so it reads lower than 31%.
8. `skipped: clear` can appear on a card that lists a failing rule's local fix.
9. The Library at home reads `llm-off.txt` once per project (about 6.6 ms at 500 items in 30 projects), twice per refresh.
10. The new redaction patterns add to the existing quadratic worst case on 20,000-character runs of word characters.
11. A drafted skill description like `true`, `no` or `123` isn't quoted as a YAML string. No key injection is possible.
12. `coach.draft()` writes `SKILL.md` without `private()` until the next sweep.
13. A new install's state folder is `0755` until the first session-start sweep.
14. A saved prompt with a home path redacted under the old rules is suggested again right after Use.
