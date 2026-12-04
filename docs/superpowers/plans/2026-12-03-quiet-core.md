# Quiet core Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Claude analyses only prompts that lack something, every decision is logged and measured in `/coach doctor`; redaction and
file modes are tightened; the Library works in the home folder.

**Architecture:** The gate replaces the body of `coach.advisable`, so every surface changes at once. The decision log is a small
JSONL under `coach.STATE` written by the autopilot (decisions) and `pane.py --acted` (Use/Copy); doctor reads it with `load_full`.
Privacy is in `coach.py`'s pattern list and its two write helpers.

**Tech Stack:** Python 3.9+ stdlib, `unittest`; the TSX pane module tested with `claude plugin test .`.

**Spec:** `docs/superpowers/specs/2026-12-03-quiet-core-design.md`

## Global Constraints

- Python ≥ 3.9, standard library only; no new dependency anywhere.
- No new `claude -p` call; nothing new leaves the machine; no prompt text in `gate.jsonl`.
- Tests use made-up prompts only, never real history.
- File modes only under `coach.STATE`, POSIX only (`os.name != "nt"`); never `settings.json`.
- Small hunks in `pane.py`, `watch.py`, `hooks/coachline.tsx`, `drafts.py` (0.19 PR 2's files); never touch `turns.py`.
- New state paths are computed from `coach.STATE` at call time (tests swap `coach.STATE`, `tests/test_state.py:19`).
- After each task: `python3 -m unittest discover -s tests` green. At the end also `claude plugin test .`, `claude plugin validate .`, tsc.
- Commit trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`; local commits only.

## Review Focus

1. Ordinary prose next to the new secret patterns ("key points", "the token budget", "user:pass in the docs") must survive redaction → negative cases in Task 1.
2. A complaint inside a long, concrete prompt ("the test still fails in tests/test_x.py:42 with KeyError") is analysed, not skipped → gate case in Task 2.
3. A non-English or CJK prompt the gate cannot read must not be silently skipped as `clear` when it is vague → gate case in Task 2 (falls to the vagueness score).
4. A corrupt or partly written `gate.jsonl` line must not break doctor or the pane → test in Task 3.
5. In the home folder, a saved prompt from a project in `llm-off.txt` is never offered → test in Task 4.

---

### Task 1: Privacy hardening

**Files:**
- Modify: `scripts/coach.py` (`_SECRETS` at :24, `append_line` :414, `write_json` :538, `_rewrite` tmp write :460, `sweep` :477,
  `sync_transcript` append :200, rewrites append :702)
- Modify: `scripts/drafts.py:48`, `scripts/review.py:143-155`
- Test: `tests/test_privacy.py` (new)

**Interfaces:**
- Produces: `coach.private(path: str) -> None` (chmod 0o600 if `path` is under `coach.STATE` and POSIX; else nothing; never raises),
  `coach.tighten() -> int` (dir 0o700, every file under STATE 0o600; returns files changed), `review.frontmatter(name, description) -> str`.

- [ ] **Step 1: Write failing tests** in `tests/test_privacy.py` (class on `test_state.Base`):
  - `test_redacts_new_formats`: each of these is changed by `coach.redact` and its secret part is gone:
    `"-----BEGIN RSA PRIVATE KEY-----\nMIIEow\n-----END RSA PRIVATE KEY-----"`, `"postgres://bob:hunter2@db/app"`,
    `"https://bob:hunter2@host/x"`, `"github_pat_11ABCDEFG0123456789_abcdefghijklmnopqrstuvwxyz"`,
    `"AIzaSyA1234567890abcdefghijklmnopqrstuv"`, `"npm_abcdefghijklmnopqrstuvwxyz0123456789"`,
    `"Authorization: token abcdef0123456789abcdef"`, `'stripe_key = "abcd1234efgh5678"'`, `"/Users/alice/work/app.py"` → contains `~/work/app.py`,
    `"/home/bob/x"` → `~/x`, `"C:\\Users\\carol\\x"` → `~\\x`.
  - `test_leaves_prose`: unchanged: `"the key points are clear"`, `"the token budget is 2000"`, `"see https://example.com/a:b"`,
    `"a user:pass pair in the docs"`, `"Users/alice is a folder name"`.
  - `test_files_are_private` (skip on Windows): `coach.append_line(<state>/x.jsonl, "{}")` and `coach.write_json(<state>/y.json, {})`
    give mode `0o600`; `coach.write_json(<tmp>/settings.json, {})` outside STATE keeps the default mode (not 0o600 when umask is 022).
  - `test_tighten`: a 0o644 file and a 0o755 STATE dir become 0o600 / 0o700.
  - `test_frontmatter_is_one_line`: `review.frontmatter("x", "a\nallowed-tools: Bash")` has exactly the keys `name` and
    `description` when parsed line by line between the `---` fences, and the description stays on one line.

- [ ] **Step 2: Run** `python3 -m unittest tests.test_privacy -v` from `tests/`'s parent with `PYTHONPATH=tests` → FAIL (missing names / unchanged secrets).

- [ ] **Step 3: Implement.** Add the patterns to `_SECRETS` (PEM block first, `re.S`; home paths last, after `<email>`). `private`
  and `tighten` beside `append_line`; `append_line` opens with mode `0o600` and calls `private` once; `write_json` and `_rewrite` call
  `private` on the final path (only under STATE: compare `os.path.realpath` prefixes). Replace the direct appends at :200, :702 and
  `drafts.py:48` with `append_line`. `sweep()` calls `tighten()` first. `review.frontmatter` collapses whitespace in `description`,
  strips `:` sequences that start a key (`re.sub(r"\s+", " ", d)`, then quote it as a JSON string), slugs `name` to `[a-z0-9-]`;
  `write_outputs` uses it and `private()` on SKILL.md and the review markdown.

- [ ] **Step 4: Run** the new tests and the whole suite → PASS.

- [ ] **Step 5: Commit** `fix: redact more secret formats and keep coachline's files private`.

### Task 2: The gate

**Files:**
- Modify: `scripts/coach.py` (beside `advisable`, :374)
- Create: `tests/gate_cases.jsonl`, `tests/test_gate.py`

**Interfaces:**
- Produces: `coach.gate(text: str, fails: list) -> tuple[bool, str]` with reason in
  `("complaint", "command", "reply", "paste", "vague", "clear")`; `coach.advisable(text, fails) -> bool` = `gate(...)[0]`, analysing if
  `gate` raises. `coach.GATE_T: float`.

- [ ] **Step 1: Write failing tests.** `tests/gate_cases.jsonl`: about 40 made-up lines `{"text", "reason"}`, at least 5 per reason,
  including: `"still not working"`→complaint; `"the test still fails in tests/test_x.py:42 with KeyError"`→complaint;
  `"/clear"`→command; `"/compact"`→command; `"/grill-me fix the login flow"`→not command; `"yes"`, `"ok go ahead"`, `"merge it"`,
  `"continue"`→reply; `"no, I meant the header"`→not reply (a correction is analysed as vague or complaint);
  `"[Pasted text #1 +40 lines]"`→paste; `"fix it"`, `"make it better"`, `"直して"`→vague; a long concrete prompt with a file, a
  function and a done criterion→clear. `test_gate.py`: `test_cases` (every case's reason), `test_advisable_follows_gate`,
  `test_gate_error_analyses` (patch `coach.vagueness` to raise → `advisable` is True), and `test_vague_cases_still_pass` is the
  existing `test_vague.py` (run it).

- [ ] **Step 2: Run** `python3 -m unittest test_gate -v` (from `tests/`) → FAIL (`coach.gate` missing).

- [ ] **Step 3: Implement `gate`** in the spec's order (first match wins): `COMPLAINT` regex on `body(text)` → `BUILTIN` or a bare
  `/name` → `REPLY` (closed list, whole text, up to ~4 extra words) → paste marker with < 3 words of body → `fails` non-empty or
  `vagueness(text) >= GATE_T` → clear.

- [ ] **Step 4: Tune.** Run a throwaway script in the session scratchpad (never committed) that applies `coach.gate` to the last 30
  days of typed prompts via `coach.load_full(coach.HIST)` and prints only the analysed share. Adjust `GATE_T`, the word lists and
  which `fails` count until 20–30%. Record the share in the commit message body. Re-run tests.

- [ ] **Step 5: Run** the whole suite → PASS. **Commit** `feat: analyse a prompt only when it lacks something`.

### Task 3: Decision log, Use/Copy, doctor

**Files:**
- Modify: `scripts/coach.py` (new log helpers; `forget`, `sweep`, `doctor`), `scripts/watch.py` (`autopilot` :795, `status` :283,
  the `c` key's copy), `scripts/pane.py` (`--acted`), `hooks/coachline.tsx` (`copy`, `use` at :581-590)
- Test: `tests/test_gate.py` (more), `hooks/coachline.test.ts` (one test)

**Interfaces:**
- Consumes: `coach.gate` (Task 2), `coach.append_line`, `coach.private` (Task 1).
- Produces: `coach.gate_path() -> str` (`<STATE>/gate.jsonl`); `coach.log_decision(key, analyse, reason, now=None) -> bool` (False if
  the key is already logged); `coach.log_acted(key, event) -> None` (`event in ("use", "copy")`); `coach.gate_stats(now=None,
  days=14) -> dict` with keys `prompts, analysed, acted, skipped, missed, rewrites`; `GATE_KEEP = 5000`.

- [ ] **Step 1: Write failing tests** (`tests/test_gate.py`, on `Base`):
  - `test_decision_logged_once`: `log_decision("k1", False, "clear")` twice → one line `{"v":1,"event":"skip","reason":"clear","key":"k1"}`.
  - `test_no_prompt_text`: after logging, the file contains no word of the prompt.
  - `test_autopilot_logs_newest_only_with_ai`: build an `st` with 3 entries (as `test_watch` does); `watch.autopilot` with `st["ai"]`
    True logs only the newest key; with False logs nothing.
  - `test_stats`: with a fake history (`coach.HIST` swapped to a tmp file) of 4 prompts in one session — p1 skipped, p2 a correction
    (`"no, I meant the header"`), p3 analysed with advice in `rewrites.jsonl`, p4 skipped — and `log_acted(p3, "copy")`:
    `gate_stats()` = `analysed 1, acted 1, skipped 2, missed 1`.
  - `test_corrupt_line`: a half line in `gate.jsonl` → `gate_stats()` still returns counts.
  - `test_pane_acted`: `pane.py --acted KEY copy` exits 0 and logs; an unknown event exits 2.
  - `test_forget_all_removes_log`, `test_sweep_keeps_newest` (`GATE_KEEP` patched to 2).
  - TSX: Copy on the analysis card runs `pane.py` with `--acted <key> copy` (follow the existing `run` mocks in `coachline.test.ts`).

- [ ] **Step 2: Run** → FAIL.

- [ ] **Step 3: Implement.** In `autopilot`, when `st["ai"]` is on, call `coach.log_decision` for `st["entries"][-1]` (reason from
  `coach.gate(e["text"], e["fails"])`; the entry's `text` is already redacted, the reason only is stored). `status()`: the
  `"nothing to add"` / `"can be improved"` fallbacks read `skipped: <reason>` when `st["ai"]` is on and the entry is not advisable.
  `pane.py --acted KEY EVENT` calls `coach.log_acted`. In the TSX, after a successful `copy` and a `use` whose `r.done` is true,
  `void run($, ['--acted', cur.key, 'copy'|'use']).catch(ignore)`; not for the unsent card (`cur.unsent`). The `c` key in
  `watch.py` logs `copy` for the selected entry. `gate_stats` groups `load_full` rows by session; "analysed" = key has advice in
  `rewrites.jsonl` (`coach.load_rewrites` or the existing reader); "missed" = a skipped key followed within 2 rows of the same
  session by `is_correction` or a `complaint` gate reason; `rewrites` = lines in `drafts.jsonl` in the window. `forget("all")`
  already removes it (not in `KEPT`); `sweep` cuts it with `_rewrite(gate_path(), lambda l: l[-GATE_KEEP:])`. Doctor prints after
  the switches: `quiet core (14 days): N prompts · A analysed (x%) · acted on a of A · S skipped · m missed · R hold rewrites`.

- [ ] **Step 4: Run** the suite and `claude plugin test .` → PASS.

- [ ] **Step 5: Commit** `feat: log what the gate decides and what you act on, shown in doctor`.

### Task 4: Library at home

**Files:**
- Modify: `scripts/library.py` (`match` :147, `entries` :169), `scripts/pane.py:121,150`, `scripts/watch.py:243`
- Test: `tests/test_library.py`, `tests/test_pane.py`

**Interfaces:**
- Produces: `library.match(draft, None)` and `library.entries(None)` consider every project; `library.entries(project)` unchanged.

- [ ] **Step 1: Write failing tests.** `test_match_at_home`: a saved prompt from project A matches a similar draft with
  `project=None`. `test_home_skips_llm_off`: the same item, A listed in `llm-off.txt` → `None`. `test_home_skips_off_items`.
  `test_pane_library_at_home`: `pane.tick` with no project lists saved prompts (follow `test_pane`'s existing tick tests).

- [ ] **Step 2: Run** → FAIL.

- [ ] **Step 3: Implement.** In `match`, when `project` is None skip only `off` items and `llm_off` projects (no stack test).
  `entries(None)` drops `llm_off` projects and `off` items. Remove the `if project else` guards at `pane.py:121,150` and
  `watch.py:243` (`here` None → `entries(None)`).

- [ ] **Step 4: Run** the suite → PASS. **Commit** `feat: the Library and its matches work outside a project`.

### Task 5: Docs, the outcomes finding, the whole check

**Files:**
- Modify: `docs/usage.md`, `docs/privacy.md`, `CHANGELOG.md`

- [ ] **Step 1:** `docs/usage.md`: one short paragraph on what is analysed (the six reasons) and that `/coach doctor` shows the
  numbers; a line that the key table is for `/coach watch` and the Windows panel. `docs/privacy.md`: `gate.jsonl` (keys, reasons,
  events, never text), file modes, the new redaction formats. `CHANGELOG.md` `## Unreleased`: three bullets.
- [ ] **Step 2:** Find out why `outcomes.jsonl` has so few lines (read `record_outcome`'s callers and the TSX outcome path; no
  change); write the finding for the delivery report.
- [ ] **Step 3:** Run all checks: `python3 -m unittest discover -s tests`, `claude plugin test .`, `claude plugin validate .`, tsc as
  in the main folder's `HANDOFF.md`. All green, or the known pre-existing tsc errors only, listed.
- [ ] **Step 4: Commit** `docs: what the gate analyses, the decision log and file modes`.
