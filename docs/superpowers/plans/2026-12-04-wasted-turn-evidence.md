# Wasted-turn evidence Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Count wasted turns by the 0.19 definition and show the trend, so 0.19 can show it cut them: one pane line
("this week: 3 wasted turns (−40%)") and a weekly table in a new `/coach stats`.

**Architecture:** Four kinds of wasted turn, each from where it is already known: interrupted and corrected from
`outcomes.jsonl` (the correction detector widened), unproven recorded by `pane.py --proof` when the done check speaks, and
re-explained worked out from `history.jsonl` when counted. A new `scripts/wasted.py` counts them per window and per prompt; the
tick returns its line, the pane draws it, and `coach.py --stats` prints the weeks.

**Tech Stack:** Python 3.9+ stdlib; the TSX pane module.

**Spec:** `docs/superpowers/specs/2026-12-02-proof-and-handoff-design.md`, section "3 · Wasted-turn evidence" and the builder's calls
"Re-explained" (both), "Evidence sources".

## Global Constraints

- Local only; nothing new leaves the machine. Outcome lines keep the redacted 4-word head, never the prompt.
- A wasted turn is: a turn you interrupted; a follow-up saying the last answer missed (the correction detector widened to "you
  didn't understand", "that's not what I…", "still not working" and the like); a turn that claimed done without proof (the done
  check's condition); a new session that re-explains a task from an earlier one.
- Re-explained: a session's first prompt of 8+ words, not a command, that closely matches (`library` Jaccard ≥ `library.MATCH`) a
  prompt of another session in the same folder within the 7 days before, when the session did not start from Continue and the prompt
  is not a close match of a saved Library prompt.
- Count per rolling 7 days, compared with the 7 days before as a rate per prompt ("−40%"); no comparison before there are two weeks
  of 0.19 data (the old definition is not a baseline). `OUTCOME_DAYS` (90) covers the trend.
- Python ≥ 3.9; CI on Ubuntu, macOS, Windows. No Claude attribution in commits; author
  `Teran Sarathchandra <75656120+teransarathchandra@users.noreply.github.com>`.

## Review Focus

1. The same turn's done check asked twice (`--proof` after a retry, a reload): one `unproven` line per turn key.
2. A session that started from Continue (its first prompt is a handoff's text, as Use put it, maybe edited): not re-explained.
3. Habitual openers ("write a handoff prompt for this", a saved Library prompt): not re-explained.
4. Fewer than two weeks of 0.19 data, or no prompts last week: a count with no percentage, never a division by zero.
5. A tick must stay fast: the count reads history once (the tick already has the rows) and outcomes once.

---

### Task 1: The widened correction detector and the unproven outcome

**Files:**
- Modify: `scripts/coach.py` (`CORRECTION`; `record_outcome` takes `key=None`, writes `"v": 2`), `scripts/pane.py` (`--proof`
  records), `scripts/turns.py` (`proof` adds `"prompt"`)
- Test: `tests/test_outcomes.py`, `tests/test_pane.py`

**Interfaces:**
- Produces: `coach.record_outcome(kind, prompt, now=None, key=None)`; kinds `aborted`, `corrected`, `unproven`; a `key` given and an
  outcome of that kind and key already within 1 day → nothing written. `turns.proof(...)` result gains `"prompt"` (the turn's prompt).

- [ ] **Step 1: Failing tests.** `is_correction` true for: "you didn't understand, the header", "you misunderstood me", "that's not
  what I asked", "still not working", "still failing on CI", "still broken after that", "it still doesn't work", "that didn't work",
  "you missed the footer", "wrong file, the other one". Still false for: "not working yet, keep going", "now add tests",
  "still need to add tests", "it works, now add tests", and the existing negatives except "still failing on CI" (moves to true: the
  spec widens it). `record_outcome("unproven", p, key="k1")` twice → one line, `kind` `unproven`, `v` 2. `pane.py --proof` with a
  proof → one `unproven` outcome for the turn's prompt; again → still one; `null` → none.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_outcomes tests.test_pane 2>&1 | tail -3` → FAIL.
- [ ] **Step 3: Implement.** Correction phrases stay anchored to the prompt's first `CORRECTION_WORDS` words; "still …" needs
  `still` before `not working|failing|broken|doesn't work|does not work|the same`.
- [ ] **Step 4: Run** the Step 2 command → OK. **Step 5: Commit** `feat: wider corrections, and a done check counts as a wasted turn`

### Task 2: Counting wasted turns

**Files:**
- Create: `scripts/wasted.py`
- Test: `tests/test_wasted.py`

**Interfaces:**
- Consumes: `coach.outcomes`, `coach.load_full` rows, `library.words`, `library.MATCH`, `library.match`, `handoff.records`.
- Produces:
  - `wasted.reexplained(rows, since, until) -> [ts]`: the re-explained first prompts in the window, by the Global Constraints' rule.
    "Started from Continue": the first prompt starts with `Goal:` or matches (Jaccard ≥ MATCH) a handoff's text of that folder.
  - `wasted.count(rows, since, until) -> {"interrupted", "corrected", "unproven", "reexplained", "total", "prompts"}`; `prompts`:
    history rows in the window that are not commands and `coach.scorable`.
  - `wasted.line(rows, now=None) -> str | None`: `"this week: 3 wasted turns (−40%)"`; `None` when there were no prompts this week;
    the change only when the oldest `v` 2 outcome is 14+ days old and last week had prompts and wasted turns; rate = total ÷ prompts;
    `(−40%)` rounded to whole percent with a real minus sign, `(+25%)`, `(no change)`; `1 wasted turn` singular.
  - `wasted.weeks(rows, n=8, now=None) -> [dict]`: `count` for each of the last n 7-day windows, newest first, each with `"start"`.

- [ ] **Step 1: Failing tests** with a temp history and outcomes: each kind counted in its window only; a re-explained first prompt
  (same folder, another session 2 days before, close words) counts; not when 8 words short, a command, in another folder, older than 7
  days, starting `Goal:`, matching a handoff's text, or matching a saved Library prompt; the line's singular, percentage, no-change and
  no-baseline cases (oldest v2 outcome 10 days old → no percentage); no prompts this week → None; `weeks(rows, 3)` gives three windows.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_wasted 2>&1 | tail -3` → ERROR (no module).
- [ ] **Step 3: Implement.** **Step 4: Run** → OK. **Step 5: Commit** `feat: count wasted turns per week`

### Task 3: The pane line and /coach stats

**Files:**
- Modify: `scripts/pane.py` (tick `"wasted": wasted.line(rows)`), `types/index.d.ts` (`wasted?: string | null`),
  `hooks/coachline.tsx` (a dim line in the footer of both views), `scripts/coach.py` (`--stats` prints the table),
  `skills/coach/SKILL.md` (`/coach stats`), `docs/usage.md` (commands table + a "Wasted turns" paragraph), `CHANGELOG.md`
- Test: `tests/test_pane.py`, `tests/test_outcomes.py` (`--stats` output), `hooks/coachline.test.ts`

- [ ] **Step 1: Failing tests.** Tick has `wasted` equal to `wasted.line`; `coach.py --stats` prints a header and one row per week
  (`week of 1 Dec  prompts 40  wasted 6  interrupted 1  corrected 2  unproven 2  re-explained 1  rate 15%`), and
  `no prompts in the last 8 weeks` on an empty history; the pane shows `this week: 3 wasted turns (−40%)` in a thread and on a fresh
  session, and nothing when `wasted` is null.
- [ ] **Step 2: Run** both suites → FAIL. **Step 3: Implement.** **Step 4: Run** the whole suite, `claude plugin test .` and
  `tsc --noEmit` (34 errors, the same set as `main`). **Step 5: Commit** `feat: wasted turns in the pane and /coach stats`
