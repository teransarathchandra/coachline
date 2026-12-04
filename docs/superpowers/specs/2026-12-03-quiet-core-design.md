# coachline 0.20 "Quiet core": design

## Intent and why

coachline's heaviest user (the author, who uses it daily) has **panel AI turned off**. The reason given: noise. So the core
feature, Claude's per-prompt analysis, helps no one right now. This release makes the analysis something you leave on, and closes the
privacy gaps an audit found. It does not add another surface or another card.

Evidence (the author's last 30 days, counted locally; counts only, no prompt text):

- 204 typed prompts (slash commands aside). Today's gate, `coach.advisable` (a rule fails, or 6+ words), sends **109 (53%)** to Claude.
- It is backwards: only 12 of 105 short prompts are sent, though 62 of them score vague; about 48 long prompts with nothing missing
  are all sent. Long, clear prompts get advice they do not need; that is the likely noise.
- The Library holds 113 prompts and **none was ever reused**. The pane shows the Library and its matches only when a project is known
  (`pane.py:121`, `pane.py:150`, `watch.py:243`); 69% of prompts are sent from the home folder, where it is always empty.
- Patterns are 7 weeks stale only because `/coach review` runs from the autopilot, which needs panel AI on.

Success: **fewer wasted turns, measured locally**, read as two numbers in `/coach doctor` after two weeks with panel AI on:
**acted on** (Use or Copy of the analysis) on at least 1 in 3 analysed prompts, and **missed** on fewer than 1 in 10 skipped prompts.

## Goals

1. **Quiet core.** A fixed, tested gate decides which prompts Claude analyses: about 1 in 4 typed prompts, chosen because they lack
   something, not because they are long. Each decision is logged with its reason; Use and Copy are counted; doctor shows the two
   numbers above.
2. **Privacy hardening.** Redaction covers the secret formats it misses today; coachline's files are private to the user; drafted
   skill files cannot gain frontmatter keys from model output.
3. **Library at home.** With no project, the Library and its match draw on every project's saved prompts (minus `llm-off.txt` ones).

## Non-goals

- Changing hold or hold rewrite (it keeps working from the hint as now; using the gate there is a later step).
- Desktop app, editor or Windows parity; the pane's keyboard access; `NO_COLOR` and light-theme colours in the pane (0.20 roadmap).
- Turning corrections into CLAUDE.md rules: the author's 22 correction-like prompts in 30 days share no theme, so there is nothing to
  learn a rule from yet.
- A cache for history reads (0.6 ms to read it), splitting `coach.py`/`watch.py`, schema migrations.
- Changing `scripts/turns.py` (0.19 PR 2's file, in progress elsewhere).

## Anti-goals (failures even if it works)

- A gate that skips the short complaints that cost turns ("still not working", "it's broken again").
- Any new `claude -p` call, any new data leaving the machine, or prompt text in the new log.
- Turning panel AI on for the user, or changing the default for anyone: the user turns it on (`/coach panel-ai on`).
- A slower Enter, turn or pane refresh.
- `chmod` on a file that is not coachline's own (Claude Code's `settings.json` is written through the same `write_json`).

## Constraints

- Principles unchanged: local only, no API key, Python standard library, Claude only through the user's own `claude -p`.
- Python ≥ 3.9; CI on Ubuntu, macOS, Windows. Checks after every change: `python3 -m unittest discover -s tests`,
  `claude plugin test .`, `claude plugin validate .`, tsc as `HANDOFF.md` describes.
- Built on `feature/coachline-next-generation`, a worktree branched from 0.19 PR 2's tip (`e6550e6`). PR 2 is still being built in
  the main folder and edits `pane.py`, `watch.py`, `coachline.tsx`, `types/index.d.ts`, `turns.py`, `handoff.py`, `advisor.py`,
  `drafts.py`. Touch those as little as possible, in small hunks, so a rebase onto the finished PR 2 is easy.
- Tests use made-up prompts only, never real history (as `tests/test_vague.py` says).
- Local commits only; nothing pushed.

## Approaches

**Quiet core**
- **A. Tighten `coach.advisable` with fixed rules (chosen).** One function every surface already calls (`watch.py:259` builds each
  entry's `advisable`; the autopilot and the "queued" status read it), so the terminal pane, desktop, editors and `/coach watch` all
  change together, and the change lives in `coach.py`, which PR 2 barely touches.
- B. A gate in the pane module: duplicates the logic per surface and lands in PR 2's hottest file.
- C. A gate that learns from what you act on: there is no outcome data to learn from (5 lines in `outcomes.jsonl`).

**Library**
- **A. All projects when there is no project (chosen).** Small, in `library.py` plus two call sites; tests whether the Library has value.
- B. Offer a saved prompt proactively as a Tab suggestion: more noise, and unjustified while reuse is 0.

**Privacy**: one way (extend the patterns, set modes at the two write helpers, sanitise the drafted frontmatter).

## Decided (by the person)

### 1 · The gate

`coach.gate(text, fails) -> (analyse: bool, reason: str)`; `advisable(text, fails)` returns `gate(...)[0]`. In order, first match wins:

| Check | Result | Reason word |
|---|---|---|
| a complaint word in the body (still, not working, doesn't work, broken, again, wrong, failed, error) | analyse | `complaint` |
| a bare slash command (a built-in, or `/name` with no text after it) | skip | `command` |
| a reply from a closed list (yes, no, ok, sure, continue, go ahead, do it, proceed, merge it, commit, push, thanks…), alone or with a few words | skip | `reply` |
| a paste with no instruction around it | skip; the local hint already says to say what to do with it | `paste` |
| a rule fails, or vagueness ≥ T | analyse | `vague` |
| otherwise | skip | `clear` |

- T and which rules count are tuned so the author's last 30 days give **20–30% analysed** (measured once, locally; the number goes in
  the report, never the prompts).
- If the gate raises, it analyses (the old behaviour).
- No rule reads the transcript (that would depend on PR 2's `turns.py`).
- A skipped card says why in one word (`clear`, `reply`, `command`, `paste`) where it says "queued for analysis" today, and keeps
  Analyse, which still works on any prompt.

### 2 · The decision log and the two numbers

- `~/.claude/coach/gate.jsonl`, one line per decision and per action, never prompt text:
  `{"v":1,"ts","key","event":"analyse|skip","reason"}` and `{"v":1,"ts","key","event":"use|copy"}`. `key` is
  `coach.prompt_key` (timestamp + 12 hex of a hash). A decision is written once per key.
- Use and Copy in the pane, and Copy in `/coach watch`, record their event (`pane.py --acted KEY use|copy`).
- **Missed**: a skipped prompt followed, within the next 2 prompts of the same session, by a complaint or a correction (the existing
  correction phrases). Computed when doctor runs, from `history.jsonl` and the log; nothing on the hot path.
- `/coach doctor` prints, for the last 14 days: prompts, analysed (n, %), acted on (n of analysed), skipped, missed (n of skipped).
- The log keeps its newest 5,000 lines, is removed by `/coach forget all`, and is described in `docs/privacy.md`.

### 3 · Privacy

- New redaction patterns, each with tests that it is replaced and that ordinary prose next to it is not: PEM private-key blocks,
  credentials in URLs (`scheme://user:pass@host`), `github_pat_…`, Google `AIza…`, `npm_…`, `Authorization:` followed by any token,
  quoted values after a `…key`/`…secret`/`…token` name, and home paths (`/Users/<name>/`, `/home/<name>/`, `C:\Users\<name>\` → `~/`).
- coachline's own files are created `0600` and `~/.claude/coach/` is `0700` (POSIX only; Windows unchanged): in `append_line`, in
  `write_json` **only for paths under the state folder**, and in the writers that bypass both (`drafts.jsonl`, `prompts.jsonl`,
  `review-*.md`, drafted skills). Existing files are tightened once at session start, in the sweep that already runs there.
- `review.py`: a drafted skill's `name` is a slug and its `description` one line with no YAML-breaking characters before it is
  written to `SKILL.md` frontmatter.

### 4 · Library at home

- `library.entries(None)`, `library.match(draft, None)`: every saved prompt not marked off and not from a project in `llm-off.txt`,
  ranked as now. With a project, unchanged.
- `pane.py` (`tick`, `score`) and `watch.py` stop requiring a project for the Library and the match.
- Reuse is counted as now (`library.used`).

### 5 · Reported, not fixed

- `turns-<session>.json` (PR 2) stores raw prompts, answers and commands unredacted: must be fixed in PR 2 before it merges (it
  can call the stronger `redact`).
- `outcomes.jsonl` has 5 lines in 7 weeks, all "aborted": find out why and report it, since PR 3's wasted-turn evidence reads it.

## Settled after the builder check (Claude's calls; listed for the person to check)

1. **When a decision is logged, and what "analysed" means.** `advisable` is read on every state build, so the gate itself never
   writes. The autopilot logs the decision for a prompt the first time that prompt is the newest entry it looks at, and only while
   panel AI is on: no burst for old prompts in a resumed session, no log while AI is off. In doctor, **analysed** means an analysis
   finished (the key has advice in `rewrites.jsonl`); a prompt the gate passed but the autopilot never reached counts as neither.
2. **Hold rewrites are not in the acted-on ratio.** They happen before send, are not gated (hold is unchanged), and have no
   history key yet. Doctor shows them on their own line (count from `drafts.jsonl`); `gate.jsonl` has no `rewrite` event. The
   ratio is Use or Copy of the analysis card over analysed.
3. **Which buttons count.** Only the analysis card's Use and Copy (the pane entry already carries `key`, `types/index.d.ts:4`), and
   Copy in `/coach watch`. Library Use keeps counting through `library.used`; handoff buttons are not counted.
4. **Tuning.** Claude measures the rate once on the author's 30 days with a throwaway script outside the repo (reading was agreed;
   only the percentage is recorded). The table's order stays; the word lists, T and which rules count may change to reach 20–30%.
   Pasted contents are not in the prompt text the gate sees (`body()` strips paste markers), so a log's "error" never triggers
   `complaint`. If no setting reaches the range, report the closest and the trade-off rather than add rules.
5. **Missed.** Prompts come from `coach.load_full` (history plus the desktop and editor prompts in `prompts.jsonl`), grouped by
   session. A miss is a skipped prompt followed within the next 2 prompts by `coach.is_correction` or a `complaint`-reason prompt.
6. **Modes apply under `coach.STATE` only.** Never to `settings.json` or anything else outside it, at write time or in the sweep.
7. The tsc command is the one in the main folder's `HANDOFF.md` (git-excluded, so not in this worktree).

## The builder's calls (proposed by Claude, not objected to)

- The reply list, complaint words and paste test live in `coach.py` beside the rules, as compiled regexes.
- New labelled cases go in `tests/gate_cases.jsonl` (made-up prompts with the expected reason), alongside the existing
  `vague_cases.jsonl`, which must keep passing.
- Use/Copy events reach Python with one fire-and-forget `pane.py --acted` call from the pane; a failure there is ignored.
- `/coach doctor`'s new lines sit after the switches it prints today.
- `docs/usage.md`: one short paragraph on what gets analysed and why, and a line that the key table is for `/coach watch` and the
  Windows panel (the pane uses buttons). CHANGELOG `## Unreleased` entries. README unchanged.

## Left to the builder

- Exact regexes, T, and which failing rules count, within the 20–30% target and the labelled cases.
- How `gate.jsonl` dedupes decisions per key (read the keys already logged; the file is small).
- Test structure per module, following the existing `tests/test_*.py` style.
