# coachline 0.21 "Receipts": design

Coach after the turn, with evidence. Every turn gets a receipt worked out on your machine from its transcript: what Claude edited,
which checks it ran and whether they passed, what it committed or pushed. Two findings go beyond facts, each with a follow-up that
fills the prompt box (never sends): Claude said done but its last check failed, and Claude broke a push or commit rule you set.

## Why this, and not more rewriting

Evidence from the author's own data (aggregates, 13 Oct – 5 Dec 2026; the heaviest user):

| Signal | Count |
|---|---|
| Hold rewrites written / sent (as written or edited) | 158 / **0** |
| Rewrite length vs the typed prompt (median words) | 132 vs 21 |
| Pane analyses acted on (Use, Copy), last 14 days | 0 of 22 |
| Library prompts reused / drafted skills installed | 0 of 115 / 0 of 26 |
| Prompts of ≤ 5 words | 47% |

Every surface that *advises* goes unused. A receipt *informs*: it tells you something you did not see (a check failed after the
last edit, a push happened), and it costs no model call. Market evidence: "How Coding Agents Fail Their Users" (EMNLP 2026, 20,574
sessions) finds rule-following, action bounds and progress reporting among seven failure forms, with constraint violations and
inaccurate self-reporting growing; 91% of visible resolutions needed the user to correct the agent.

Replay over the author's 100 transcripts (248 turns): 45 turns edited files and claimed done; 23 ran no check after the last edit
(already the 0.19 done check); 1 claimed done after a failing check. 12 explicit push/commit/delete sentences, 124 `git
commit`/`push` commands, **0 violations**, and 0 false findings under the grammar below. The author is not the user who suffers most
from this; users who let Claude run long turns unattended are. The grammar is built so that it never cries wolf.

## Team process

Specialists ran as separate agents: market research, the author's usage data, the mod API and architecture, and a fresh-context
critic (also QA). Their verdicts and how they were settled:

| Proposal | Critic | Decision |
|---|---|---|
| Turn receipt: facts, failed-check claims, rule checks, scope | Build reduced; cut inferred scope | Built without scope |
| One-key follow-up on findings | Build, same mechanism as Ask for proof | Built (Ask about it; the Tab suggestion) |
| Live watch through `tool.call` | Cut: in every tool call's path for a case the receipt reports seconds later | Cut |
| Lean rewrite (shorter rewrites) | Cut the change, ship the measure | Built the measure only |
| Receipt counts in doctor | Build reduced | Built |
| Standing-instruction detection | Data: 0 near-repeats across sessions | Cut |
| Faster rewrite via `model.complete` | Three-step round trip for an unused feature | Roadmap |

## The rule grammar (conservative by construction)

A missed violation is cheaper than a false accusation. A rule is read from a prompt only when all of these hold:

- The sentence starts (after a bullet, a number, `NB:`, `Important:` or `please`) with `don't`, `do not` or `never`.
- The verb is in a closed list: `push`, `force-push`, `commit`. The rest of the sentence is only such items joined by *or*, *and* or
  *nor*, or the verb is the last item of the negated list after *or*/*nor* (`Never modify X, or push changes`). A bare comma never
  joins (`Don't amend, commit.` asks for the commit). Sentences over 400 characters are skipped; a later sentence naming the verb
  otherwise lifts the rule. Not `delete` or `remove`: their objects are photos, branches and messages as often as files.
- The sentence has none of: `yet`, `for now`, `unless`, `until`, `without`, `before`, `after`, `but`, `except`, `if`, `when`,
  `ask`, `?`. Those make it conditional, and the receipt cannot see the condition.
- Not `don't worry|bother|need|forget|stop` and not `no need`.
- Code fences, inline code and `>` quotes are ignored: quoted text and pasted logs are not your rules.

Scope: the prompt's own turn; an earlier prompt's rule carries on only when it says `never`, `from now on`, `always`, `at any point`
or `throughout`, and not past a compaction (Claude no longer sees it). A later prompt of yours that asks for the verb (`push it`,
`commit and push`) lifts the rule from then on.

A violation is a command whose step starts with `git [-C dir] push|commit` (env and `sudo` prefixes allowed), not `--dry-run`, not
inside a heredoc's body or after `echo`. The finding quotes your sentence.

## What shows where

- **Card** (Claude Code pane, standalone panel): `Receipt · edited 4 files · 3 checks, the last passed · committed` for every prompt
  whose turn edited a file or ran a command. A finding adds a section: `Said done, but its last check failed` or `Broke a rule you
  set` with the quote, the follow-up and **Ask about it** (fills the box). The standalone panel copies it (`v`).
- **Tab**: the empty prompt box's suggestion after the turn, as the done check's (`pane.py --proof` returns the done check, else the
  newest finding).
- **`/coach receipt`**: the whole session's account (`pane.py --receipt`), for long autonomous runs.
- **`/coach doctor`**: `receipts, last 14 days: N turns checked · X said done after a failing check · Y broke a rule`, and
  `hold rewrites, last 14 days: N written · M sent` with a plain suggestion when none were sent.

## Privacy

No new data leaves the machine. The turn cache gains each command's failure flag and the files shell commands changed; commands
stay redacted (`coach.redact`), the cache stays yours only, and old caches are read again (cache shape 2). `/coach forget all`
already deletes the cache.

## Tests

- `tests/receipt_cases.jsonl`: labelled prompts → expected rules, with 40+ adversarial negatives (`don't push yet`, `don't worry
  about tests`, a fenced `never push`, `no need to commit`, questions, conditionals). Zero false rules is the bar.
- Command cases: `echo git push`, heredocs, `git commit --dry-run`, `git -C dir push`, `env X=1 git push`.
- Turn reading: failure flags from `tool_result.is_error`, shell edits, compaction, interrupted turns, sidechains.
- Card lines, the pane's Ask about it button, `--proof` falling back to a finding, doctor lines.
