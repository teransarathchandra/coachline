# Handoff + Continue Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One action writes a next-session prompt from this thread, and a new session in that folder starts from it with Use or Tab (0.19 PR 1 of 3).

**Architecture:** A new `scripts/handoff.py` reads the thread from its transcript (prompts, Claude's text answers, edited files), asks Claude (`claude -p`, the "research" model) for a short handoff, or builds a local skeleton in an `llm-off.txt` project, and keeps handoffs in `~/.claude/coach/handoffs.jsonl`. `pane.py` gains `--handoff` and puts the Continue cards, the Tab suggestion and the "make a handoff" offer into its tick state. The pane module draws them and calls `$.prompt.suggest`.

**Tech Stack:** Python ≥ 3.9 stdlib (`unittest`), TypeScript pane module (`claude plugin test .`).

**Spec:** `docs/superpowers/specs/2026-12-02-proof-and-handoff-design.md` (section "1 · Handoff + Continue" and the builder's calls)

## Global Constraints

- Local only, no API key, stdlib only; Claude only through `coach.ask_claude`, with `model=coach.model_for("research")`.
- A project in `llm-off.txt` (`coach.llm_off(folder)`) never reaches Claude: the local skeleton instead.
- Everything sent to Claude and everything stored is redacted with `coach.redact`.
- Handoff text: about 250 words or fewer, sections in this order: `Goal:`, `Decisions:`, `Open items:`, `Files touched:`, `Next step:`. The goal is the first line's text after `Goal:`.
- Kept 30 days (`coach.sweep`).
- Continue: the folder's handoffs from the last 3 days, newest first, at most 3. The Tab suggestion only when exactly one such handoff exists and it is under 24 hours old.
- Offer: the last other session in this folder (by its last prompt) with 5+ prompts and no handoff.
- Continue cards, the suggestion and the offer appear only while the current session has no prompts yet. A resumed session has prompts, so it gets none.
- Copy only when the person made the handoff (button, offer, `/coach handoff`).
- Copy (verbatim):
  - the card title is `Continue from <D Mon>: <goal>`
  - the offer button is `Make a handoff of your last session (<D Mon>)`
  - the thread button is `Hand off`
  - after making one, the note is `handoff saved and copied: a new session here offers it`
- Tests: `python3 -W error::ResourceWarning -m unittest discover -s tests` and `claude plugin test .`.

## Review Focus

- A resumed session (prompts already in it) shows no Continue, no suggestion, no offer. Test in Task 2.
- A thread with a secret (`sk-…`) keeps it out of `handoffs.jsonl` and out of what Claude is sent. Test in Task 1.
- Claude fails or times out: nothing is saved, the error reaches the pane note, and the next try works. Tests in Tasks 1 and 3.
- A session with no transcript (only `history.jsonl` lines) still gets a handoff from its prompts. Test in Task 1.
- A thread of hundreds of prompts sends a bounded input: the last 40 prompts, each answer cut to 600 characters, 30,000 characters in all. Test in Task 1.

---

### Task 1: `handoff.py` — make and keep a handoff; `pane.py --handoff`

**Files:**
- Create: `scripts/handoff.py`
- Modify: `scripts/stackinfo.py`: add `root_of`
- Modify: `scripts/coach.py`:
  - add `HANDOFFS = os.path.join(STATE, "handoffs.jsonl")` beside `DRAFTS`
  - in `sweep`, drop lines older than 30 days, using the same `_rewrite` / `_recent` pattern as `OUTCOMES`
- Modify: `scripts/pane.py` (`main`: `--handoff`, `--copy`; docstring usage line)
- Test: `tests/test_handoff.py` (new; fake Claude as in `tests/test_drafts.py`, fake transcripts under `<cfg>/projects/x/<session>.jsonl`)

**Interfaces:**
- Produces: `stackinfo.root_of(paths: list[str]) -> str | None`. Each path's nearest folder at or above it holding `.git` or a manifest from `stackinfo.MANIFESTS` or a `Makefile`. The one holding the most paths wins; ties go to the latest path. Paths under `~/.claude` or `tempfile.gettempdir()` are ignored.
- Produces: `handoff.thread(session: str) -> dict`, which returns `{"prompts": list[str], "answers": list[str], "files": list[str]}`:
  - From the transcript: non-sidechain rows only. Prompts are taken as `coach.transcript_prompts` reads them. Answers are the last assistant `text` block of each turn. Files are the `file_path` / `notebook_path` of assistant `tool_use` blocks named Edit, Write, MultiEdit or NotebookEdit, deduplicated in order.
  - With no transcript, prompts come from `coach.load_full(coach.HIST)` rows of that session, and answers and files are empty.
- Produces: `handoff.make(session: str, folder: str, now: float | None = None) -> dict`:
  - Saves and returns `{"id": str, "ts": float, "session": str, "folder": str, "project": str | None, "goal": str, "text": str, "local": bool}`.
  - `project` is `stackinfo.root_of(files)`.
  - Raises `RuntimeError` when Claude fails or the answer has no `Goal:` line. Nothing is saved then.
- Produces: `handoff.records() -> list[dict]`: every saved handoff, oldest first.
- Produces: `pane.py --handoff [--session S] [--project P] [--copy]`:
  - Prints `json.dumps(record)` (ASCII).
  - With no `--session`, it uses the newest session in `history.jsonl` whose rows' project is `--project` (or the current folder).
  - `--copy` also copies `text` with `coach.copy_text`.
  - Exits 1 with a one-line stderr when there is no such session, or when `make` raises.

- [ ] **Step 1: Write the failing tests** in `tests/test_handoff.py`:
  - `test_handoff_is_written_from_the_thread_and_saved`:
    - Set up a fake transcript with 3 prompts, 2 answers, and an Edit to `<tmp>/app/src/a.py` with `<tmp>/app/pyproject.toml` present.
    - `FAKE_JSON` returns `"Goal: fix the login redirect\nDecisions: …\nOpen items: …\nFiles touched: src/a.py\nNext step: run pytest"`.
    - Expected: the record's `goal == "fix the login redirect"`, `project == <tmp>/app`, `local is False`, and `handoff.records()[-1]["id"] == record["id"]`.
    - The sent log contains the 3 prompts, and the args contain `--model sonnet`.
  - `test_handoff_in_a_private_project_never_reaches_claude`: with the folder in `coach.OFF`, `local is True`, the text starts with `Goal: `, contains `Files touched:` and `[ASK: what is next]`, and `FAKE_LOG` is empty.
  - `test_handoff_redacts_secrets`: a prompt containing `sk-test1234567890abcdef1234` → no `sk-test1234567890` in `handoffs.jsonl` or in `FAKE_LOG`.
  - `test_handoff_input_is_bounded`: 300 prompts and 300 answers of 2,000 characters each → the sent text is at most 30,000 characters, and it holds the last prompt, not the first.
  - `test_handoff_without_a_transcript_uses_history`: only `history.jsonl` rows → a record whose sent log holds those prompts.
  - `test_failed_handoff_saves_nothing`:
    - `FAKE_MODE=fail`: `make` raises `RuntimeError`, and `records() == []`.
    - `pane.py --handoff` exits 1 with a stderr line.
  - `test_pane_handoff_picks_this_folders_newest_session`: two sessions in `/w` and one in `/x` → `pane.py --handoff --project /w` makes the newer `/w` session's handoff.
  - `test_old_handoffs_are_swept_after_30_days`: records at `now-31d` and `now-1d` → after `coach.sweep(now)`, only the second remains.
  - `test_root_of_prefers_the_project_with_most_edits`: edits in two projects (2 files vs 1) → returns the one with 2; paths under `tempfile.gettempdir()` only → `None`. In the test, put the projects under the test's own folder rather than the temp folder: monkeypatch `tempfile.gettempdir` to a different folder.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_handoff -v`. Expected: FAIL (`No module named 'handoff'`).
- [ ] **Step 3: Implement** `root_of`, `handoff.py`, `HANDOFFS` with the sweep, and `--handoff` / `--copy`.
  - The prompt to Claude asks for the five sections in order, 250 words or fewer, from what was done and decided, with no new advice.
  - The local skeleton:
    - `Goal:` the first prompt's first 120 characters
    - `Decisions:` the last 8 prompts, 160 characters each, as bullets
    - `Files touched:` the files
    - `Next step: [ASK: what is next]`
- [ ] **Step 4: Run** the full Python suite. Expected: all PASS.
- [ ] **Step 5: Commit** with `git commit -m "feat: make a handoff of this thread"`.

### Task 2: Continue, the suggestion and the offer in the pane state

**Files:**
- Modify: `scripts/handoff.py`
- Modify: `scripts/pane.py` (`tick`)
- Modify: `types/index.d.ts`
- Test: `tests/test_handoff.py`

**Interfaces:**
- Consumes: `handoff.records()` (Task 1).
- Produces: `handoff.recent(folder: str, now: float | None = None) -> list[dict]`: records with `folder == folder` and `ts` within 3 days, newest first, at most 3.
- Produces: `handoff.suggestion(folder: str, now: float | None = None) -> str | None`: the `text` when `recent()` has exactly one record and it is under 24 hours old, else None.
- Produces: `handoff.offer(session: str, folder: str, rows: list) -> dict | None`:
  - `rows` are `coach.load_full` rows.
  - Returns `{"session": str, "date": str ("D Mon"), "prompts": int}` for the session in `folder`, other than `session`, with the newest last prompt, when it has 5 or more prompts and no record with that `session` exists. Otherwise None.
- Produces: `tick(...)["handoffs"]`:
  - When this session has prompts, or there is no session: `None`.
  - Otherwise `{"continue": [{"id", "date", "goal", "text"}], "suggest": str | None, "offer": {...} | None}`, with `folder` being the tick's `project`.
- Produces: in `types/index.d.ts`:
  - `PaneState.handoffs?: { continue: { id: string; date: string; goal: string; text: string }[]; suggest: string | null; offer: { session: string; date: string; prompts: number } | null } | null`

- [ ] **Step 1: Write the failing tests:**
  - `test_continue_lists_this_folders_recent_handoffs`:
    - Records in `/w` at now−1h, now−2d and now−4d, plus one in `/x` → `recent("/w")` gives the first two, newest first.
    - With 4 records in 3 days → 3.
  - `test_tab_suggestion_only_for_one_fresh_handoff`:
    - One record at now−2h → its text.
    - One at now−30h → None.
    - Two within 24h → None.
  - `test_offer_is_the_last_session_without_a_handoff`:
    - Session `a` with 6 prompts in `/w`, the current session `b` with 0 → offer for `a`.
    - `a` with 4 prompts → None.
    - With a record for `a` → None.
  - `test_resumed_session_gets_no_handoff_state`: `tick` for a session with history rows → `handoffs is None`. A fresh session id in a folder with a handoff → `continue` has it, and `suggest` is its text.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_handoff -v`. Expected: FAIL (`recent`, `suggestion`, `offer` and `handoffs` don't exist yet).
- [ ] **Step 3: Implement** `recent`, `suggestion`, `offer`, the tick field and the type.
- [ ] **Step 4: Run** the full Python suite. Expected: all PASS, with snapshots unchanged.
- [ ] **Step 5: Commit** with `git commit -m "feat: Continue from a handoff, and offer one for the last session"`.

### Task 3: The pane: Continue cards, Tab, Hand off and the offer

**Files:**
- Modify: `hooks/coachline.tsx` (refreshOnce, the empty-state render and the main render, `session.start` reset)
- Modify: `skills/coach/SKILL.md`: add `/coach handoff`
- Modify: `docs/usage.md`: add a Handoff section
- Modify: `CHANGELOG.md`: a line under Unreleased
- Test: `hooks/coachline.test.ts`

**Interfaces:**
- Consumes: `PaneState.handoffs` (Task 2) and `pane.py --handoff --session S --project P` (Task 1).
- Produces: module state `suggested: boolean`, reset at `session.start`.

Rules:
- After a refresh, when `s.handoffs?.suggest` is set, `suggested` is false, and the box is empty, call `$.prompt.suggest({ text })` once, then set `suggested = true`.
- **Empty state** (no entries): each `continue` item is a card titled `Continue from <date>: <goal>`, with the text and a **Use** button (`fillBox`). When `offer` is set, show the button `Make a handoff of your last session (<date>)`, which runs `--handoff --session <offer.session>`.
- **Thread state:** a `Hand off` button beside Library runs `--handoff --session <this session>`.
- **After a handoff succeeds:**
  - `$.ui.copy` its `text`
  - set `msg` to the copy's note (`handoff saved and copied: a new session here offers it`)
  - `refresh`
- **After a handoff fails:** set `msg` to `r.err`.

- [ ] **Step 1: Write the failing tests:**
  - `a fresh session shows Continue cards from this folder's handoffs, and Use fills the box`: `STATE({ entries: [], handoffs: { continue: [two], suggest: null, offer: null } })` → both titles are shown, and Use on the first fills its text.
  - `one fresh handoff is offered as the Tab suggestion, once`: with `suggest: 'Goal: x…'` → `prompt.suggest` is called with it exactly once over two refreshes; with a draft in the box → not called.
  - `the offer makes a handoff of the last session and copies it`:
    - Pressing the offer's button runs argv ending `--handoff --session a --project /w`.
    - Then a copy of the returned `text`.
    - Then the note `handoff saved and copied: a new session here offers it`.
  - `Hand off in a thread makes this session's handoff`: argv ends `--handoff --session s1 --project /w`.
  - `a failed handoff says why`: `exit: 1` → the note shows the error line.
  - `every surface shows the Continue cards with the same words and buttons`: the surface loop, as the existing parity test does.
- [ ] **Step 2: Run** `claude plugin test .`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement** the rules above in `hooks/coachline.tsx`.
  - In `SKILL.md`, `/coach handoff` runs `<py> <scripts>/pane.py --handoff --project "<the session's folder>" --copy` and shows the text, saying it was copied.
  - In `docs/usage.md`, add a Handoff section. It covers: making a handoff, the offer, Continue and Tab, where handoffs are kept, the 30-day limit, and that `llm-off.txt` projects get the local skeleton.
  - In `CHANGELOG.md`, add one line under Unreleased.
- [ ] **Step 4: Run** `claude plugin test .` and the Python suite. Expected: all PASS.
- [ ] **Step 5: Commit** with `git commit -m "feat: Continue cards, Tab suggestion and Hand off in the pane"`.
