# Turn tracking, prove it and the done check Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every prompt can carry a real check for the project the thread works in, and a turn that edited files and said "done"
without running one gets an "Ask for proof" prompt in one key.

**Architecture:** A new `scripts/turns.py` reads a session's transcript into turns (prompt, edits, commands after the last edit,
last answer, complete or not) and caches the facts per session. `stackinfo.check(root)` finds the project's test, then typecheck,
then build command. `pane.py` puts both into `--score` (the line under the box), the tick (the pane's **Add the check** button and
the done check) and a new `--proof` (the done check when the pane is closed). `watch.build` attaches the done check to the newest
prompt's card, so the pane module and the standalone panel draw the same line. `drafts.rewrite` tells the advisor the check.

**Tech Stack:** Python 3.9+ stdlib; the TSX pane module (`hooks/coachline.tsx`) on Claude Code's plugin hooks.

**Spec:** `docs/superpowers/specs/2026-12-02-proof-and-handoff-design.md` (section 2, "Turn tracking + prove it + done check", and
the builder's calls on "Claims done", "Where turn tracking runs", "Several projects in one turn", "Surfaces").

## Global Constraints

- Local only, no API key, Python standard library only; Claude only through `coach.ask_claude` (`claude -p`).
- Python ≥ 3.9; CI on Ubuntu, macOS, Windows. Pane module tested with `claude plugin test .`.
- Nothing is sent for the person and the check is never run: coachline only shows it, fills the box or offers a Tab suggestion.
- The done check speaks only when all three hold: the turn (1) edited files, (2) ended with an answer claiming done/fixed, (3) ran
  no test, build or run command after its last edit. English only; a miss is silent.
- Edits under `~/.claude`, the temp folder or a scratchpad do not name a project (`stackinfo.root_of` already skips them).
- `llm-off.txt` projects keep every feature here (all local); only the hold rewrite, which never runs there, is unaffected.
- Tab suggestions and the line under the box: terminal only. Cards and buttons also in the desktop app and editors (Use copies where
  there is no box). The standalone panel (`watch.py`) shows the card line, no Tab.
- Nothing slows Enter or a turn: `--score` reads only the cached turn facts (`turns.cached`), never the transcript.
- "Ran a command" means any shell a tool ran, not only Bash: in the author's last 60 transcripts 2029 `Bash.command`, 236 context-mode
  `ctx_execute` (`language: shell`, `code`). A tool counts when its input has a string `command` (Bash, PowerShell), a string `code`
  with `language` in shell/bash/sh/zsh/powershell, or a `commands` list (of strings or `{"command": ...}`).
- An "edit" for the done check is an edit to a file outside `stackinfo._scratch_roots()` and not a doc (`.md`, `.txt`, `.rst`): a
  turn that only wrote memory, a scratch script or a plan has no "edited files".
- Copy: `· check: <cmd>` under the box; button **Add the check**; card line **Edited files and said done, but ran no check after**
  with button **Ask for proof**.
- No Claude attribution in commits; author `Teran Sarathchandra <75656120+teransarathchandra@users.noreply.github.com>`.

## Review Focus

1. A turn still running (its answer so far says "done", tool calls still coming): no done check until the turn is complete
   (`stop_reason == "end_turn"` on its last assistant record, or a `system` `turn_duration` record after it).
2. A folder with several manifests (`Makefile` and `package.json`; `pyproject.toml` with no pytest): one check, by the fixed order in
   Task 1, never a command the project doesn't define (npm's default `"test": "echo \"Error: no test specified\" && exit 1"` is none).
3. A draft that already says how to check (`npm test`, "until the tests pass"): no `· check:` tail and **Add the check** says it is
   already there rather than appending twice.
4. Sessions started in the home folder with edits in two projects: the check comes from the project with the most edited files
   (ties to the latest), as `root_of` decides.
5. The final assistant record not on disk yet when `turn.complete` fires: the module sends the event's `answer` and `isAborted`
   to `--proof` on stdin, which uses them for the claim and "complete" checks; the transcript supplies only edits and commands.
6. A malformed or missing transcript, or one from a format change: every function returns "nothing known" (no check from edits, no
   done check), never raises into the pane.

---

### Task 1: The project's check command

**Files:**
- Modify: `scripts/stackinfo.py` (after `root_of`)
- Test: `tests/test_stackinfo.py`

**Interfaces:**
- Produces: `stackinfo.check(root: str | None) -> str | None` (the command to run, e.g. `"npm test"`), and
  `stackinfo.check_line(cmd: str | None) -> str` (the sentence put in a prompt).

- [ ] **Step 1: Write the failing tests** in a new `class Check(unittest.TestCase)` using a temp folder per test:
  - `package.json` `{"scripts": {"test": "vitest"}}` + `pnpm-lock.yaml` → `"pnpm test"`; with `yarn.lock` → `"yarn test"`; no lock →
    `"npm test"`; `bun.lock` or `bun.lockb` → `"bun run test"`.
  - npm's default test script only, plus `"typecheck": "tsc --noEmit"` → `"npm run typecheck"`; only `"build"` → `"npm run build"`;
    `"type-check"` and `"tsc"` script names also count as typecheck.
  - `Makefile` with a `test:` target and a `package.json` with a test script → `"make test"` (Makefile first); a Makefile with only
    `check:` → `"make check"`; with neither, falls through to the next manifest.
  - `pyproject.toml` with `[tool.pytest.ini_options]`, or `pytest` in its text, or a `pytest.ini`/`conftest.py` → `"pytest"`; a
    `tests/` folder with `test_*.py` and no pytest anywhere → `"python3 -m unittest discover -s tests"` (`python` on Windows); `[tool.mypy]` only →
    `"mypy ."`.
  - `go.mod` → `"go test ./..."`; `Cargo.toml` → `"cargo test"`.
  - A `package.json` with only `build` beside a `pyproject.toml` with pytest → `"pytest"` (test before build, across sources);
    coachline's own shape (`.git`, `tests/test_x.py`, no manifest) → `"python3 -m unittest discover -s tests"`.
  - `None`, a missing folder, or a folder with none of these → `None`; an unreadable/invalid `package.json` → falls through, no raise.
  - `check_line("npm test")` → ``"Done when `npm test` passes: show me its output."``; `check_line(None)` →
    `"Done when: show me the command output that proves it works [ASK: how to check]."`

- [ ] **Step 2: Run to see them fail**

Run: `python3 -m unittest tests.test_stackinfo -v 2>&1 | tail -5`
Expected: FAIL / ERROR, `AttributeError: module 'stackinfo' has no attribute 'check'`

- [ ] **Step 3: Implement `check` and `check_line`.** The spec orders by kind first: the root's test command from any source,
  else its typecheck, else its build. Sources, in this order within a kind: `Makefile` (test: `test`, then `check` targets),
  `package.json` (test; typecheck/type-check/tsc; build; the runner from the lockfile), Python (test: pytest, else unittest when a
  `tests/` folder has `test_*.py`, with no manifest needed, as coachline itself has; typecheck: mypy), `go.mod` (test, `go vet ./...`,
  `go build ./...`), `Cargo.toml` (test, `cargo check`, `cargo build`). Python is `python3` off Windows, `python` on it. Reuse
  `_text`. Never raises (catch `OSError`, `ValueError`, `TypeError`, `AttributeError`).

- [ ] **Step 4: Run the tests** — same command. Expected: `OK`.

- [ ] **Step 5: Commit** `feat: find a project's test, typecheck or build command`

---

### Task 2: Turn tracking from the transcript

**Files:**
- Create: `scripts/turns.py`
- Modify: `scripts/handoff.py` (`thread` reads `turns.read`), `scripts/coach.py` (`SWEPT` gains `"turns-*.json"`)
- Test: `tests/test_turns.py` (new); `tests/test_handoff.py` must stay green unchanged

**Interfaces:**
- Consumes: `coach.typed_text(r)`, `coach.CONFIG`, `coach.STATE`, `stackinfo.root_of`, `stackinfo.check`, `stackinfo.check_line`.
- Produces:
  - `turns.read(session: str) -> list[dict]`: one dict per typed prompt, oldest first:
    `{"prompt": str, "ts": str, "edits": [path], "after_edit": [command], "answer": str, "complete": bool}`.
    `after_edit` is every command (`turns.commands`) after the turn's last edit (all of them when it edited nothing).
  - `turns.facts(session: str) -> {"turns": [...], "files": [path]}`, cached in `coach.STATE/turns-<session>.json` keyed by the
    transcript's size and mtime: the transcript is re-read only when it changed.
  - `turns.cached(session: str) -> {"turns", "files"} | None`: the cache file as it is (stale or not), never the transcript.
  - `turns.commands(block: dict) -> list[str]`: the shell a `tool_use` block ran, by the Global Constraints' rule.
  - `turns.project(facts: dict | None, folder: str | None) -> str | None`: `root_of(files)`, else `root_of([os.path.join(folder, "_")])`
    (the nearest marked folder at or above the session folder, below home), else `None`.
  - `turns.proof(session: str, folder: str | None) -> {"key": str, "text": str, "check": str | None} | None` (Task 5 uses it).
  - `turns.CLAIMS`, `turns.RUNS`: the compiled regexes.

- [ ] **Step 1: Write the failing tests.** Build transcripts under a temp `CLAUDE_CONFIG_DIR` the way `tests/test_handoff.py` does
  (reuse its helpers if importable; otherwise a small `write_transcript(rows)`):
  - `read`: two prompts; the first turn edits `a.py` (Edit) then runs `pytest` (Bash), ends with text "Fixed." and `stop_reason`
    `end_turn` → `edits == [".../a.py"]`, `after_edit == ["pytest"]`, `answer == "Fixed."`, `complete is True`. The second turn's last
    assistant record has `stop_reason` `tool_use` and no `turn_duration` after it → `complete is False`.
  - Sidechain rows are ignored; a `MultiEdit`/`Write`/`NotebookEdit` (`notebook_path`) counts as an edit; a Bash run *before* the last
    edit is not in `after_edit`; a `ctx_execute` `{"language": "shell", "code": "npm test"}` after the edit is in it, a
    `{"language": "python", "code": ...}` is not; a `PowerShell` `command` and a `commands` list count.
  - `cached` returns the stale cache after the transcript grew, with `turns.read` patched to raise.
  - Cache: `facts` twice with the transcript unchanged reads the file once (patch `turns.read` to count); appending a line re-reads.
  - Malformed lines, a missing transcript and a non-dict `message` → `read` returns what it could (`[]` when nothing), never raises.
  - `project`: edits in two projects (2 files in A, 1 in B) → A; no edits and a folder with `package.json` → that folder; home → None.
  - `coach.sweep` removes a stale `turns-*.json` (mtime older than `STALE_DAYS`).

- [ ] **Step 2: Run to see them fail**

Run: `python3 -m unittest tests.test_turns -v 2>&1 | tail -5`
Expected: ERROR, `ModuleNotFoundError: No module named 'turns'`

- [ ] **Step 3: Implement `read`, `facts`, `project`** in `scripts/turns.py` (module docstring in the style of `handoff.py`). A turn
  is complete when its last assistant record has `message.stop_reason == "end_turn"` or a `type == "system"`,
  `subtype == "turn_duration"` record follows it. Then make `handoff.thread` build `prompts`/`answers`/`files` from `turns.read`
  (keeping its history.jsonl fallback), and add `"turns-*.json"` to `coach.SWEPT`.

- [ ] **Step 4: Run** `python3 -m unittest tests.test_turns tests.test_handoff -v 2>&1 | tail -5`. Expected: `OK`.

- [ ] **Step 5: Commit** `feat: turn tracking from the session transcript`

---

### Task 3: Prove it while drafting

**Files:**
- Modify: `scripts/pane.py` (`score`, `tick`, `--score` takes `--session`), `types/index.d.ts`, `hooks/coachline.tsx`
- Test: `tests/test_pane.py`, `hooks/coachline.test.ts`

**Interfaces:**
- Consumes: `turns.project`, `turns.cached` (in `score`), `turns.facts` (in the tick), `stackinfo.check`, `stackinfo.check_line`.
- Produces: `pane.score(draft, project=None, session=None)` adds `"check": str | None`; the tick adds
  `"check": {"command": str | None, "line": str}` (always present once a session exists; `command` None means the `[ASK]` line);
  `PaneState.check?: { command: string | null; line: string } | null`.

- [ ] **Step 1: Write the failing Python tests** (`tests/test_pane.py`):
  - `score` with a session whose cached facts edited files in a project with `{"scripts":{"test":"jest"}}` → `check == "npm test"`.
  - `score` for a draft that already names the command, or says "until the tests pass" / "make sure it builds" → `check is None`.
  - `score` with no cache, and with a stale cache after the transcript grew, reads no transcript (patch `turns.read` to raise):
    no cache → the `--project` folder's check; stale cache → the check of the cache's edited project.
  - A command draft (`!ls`, `/clear`) or fewer than 3 words → `check is None`.
  - Tick → `check == {"command": "npm test", "line": "Done when `npm test` passes: show me its output."}`; in the home folder with no
    edits → `{"command": None, "line": <the [ASK] line>}`.

- [ ] **Step 2: Write the failing module tests** (`hooks/coachline.test.ts`):
  - A draft scored with `check: "npm test"` and a meter → the PromptHint tail ends with `· check: npm test`.
  - `--score` argv now includes `--session <id>`.
  - The pane with `check` set shows **Add the check**; pressing it with `fix the parser` in the box fills
    ``fix the parser\n\nDone when `npm test` passes: show me its output.`` (replace mode, the `[ASK]` span bold when present).
  - Pressing it when the box already contains the line → no fill, msg `the check is already in your prompt`.
  - An empty box → fills the line alone.

- [ ] **Step 3: Run both to see them fail**

Run: `python3 -m unittest tests.test_pane 2>&1 | tail -3; claude plugin test . 2>&1 | tail -5`
Expected: the new tests fail (no `check` key; no button).

- [ ] **Step 4: Implement.** `score` gains `session` and `check` (shown only when the draft lacks the command and lacks
  `\b(tests? pass|passes|passing|builds?|typecheck|pytest|verify|prove)\b`). The module sends `--session` with `--score`, appends
  `  · check: <cmd>` to the tail, and draws **Add the check** next to **Hand off** whenever `s.check` is set; its press reads the box,
  appends the line after a blank line (or fills it alone), via `$.prompt.fill` replace, copying where there is no box.

- [ ] **Step 5: Run** the Step 3 commands. Expected: Python `OK`; plugin tests all pass.

- [ ] **Step 6: Commit** `feat: show and add the project's check while drafting`

---

### Task 4: The hold rewrite includes the check

**Files:**
- Modify: `scripts/advisor.py` (`build_prompt`, `advise` take `check=None`), `scripts/drafts.py` (`rewrite` passes it)
- Test: `tests/test_advisor.py`, `tests/test_drafts.py`

**Interfaces:**
- Consumes: `turns.project`, `turns.cached`, `stackinfo.check`, `stackinfo.check_line`.
- Produces: `advisor.advise(text, fails, timeout=120, model=None, context=(), check=None)`; `drafts.rewrite(text, session, project)`
  unchanged signature.

- [ ] **Step 1: Write the failing tests:** `build_prompt(..., check="npm test")` contains
  ``HOW THIS PROJECT IS CHECKED: `npm test` `` and an instruction that the better prompt says done means it passes and asks for its
  output; `check=None` adds the line telling it to ask for the output that proves it works with one `[ASK: how to check]`.
  `drafts.rewrite` through `tests/fake_claude.py` with a session that edited a jest project: the logged prompt (`FAKE_LOG`) contains
  `npm test`; when the fake's `after` (`FAKE_JSON`) omits it, the returned `after` ends with `check_line("npm test")`; when it
  already names `npm test`, `after` is unchanged.

- [ ] **Step 2: Run to see them fail:** `python3 -m unittest tests.test_advisor tests.test_drafts 2>&1 | tail -3` → FAIL.

- [ ] **Step 3: Implement**, the block placed before `USER PROMPT:`; keep the `[ASK]` budget ("at most 2") as it is. In
  `drafts.rewrite`, append `check_line(cmd)` after a blank line when the command is known and `after` lacks it (the model may drop
  it, and `validate` trims `after`), before saving the record.

- [ ] **Step 4: Run** the Step 2 command. Expected: `OK`.

- [ ] **Step 5: Commit** `feat: the better prompt names the project's check`

---

### Task 5: The done check

**Files:**
- Modify: `scripts/turns.py` (`proof`), `scripts/watch.py` (`build` sets the newest entry's `proof`; `card_lines` draws it; a key
  copies it), `scripts/pane.py` (tick returns `proof`; new `--proof`), `types/index.d.ts`, `hooks/coachline.tsx`
- Test: `tests/test_turns.py`, `tests/test_watch.py`, `tests/test_pane.py`, `hooks/coachline.test.ts`

**Interfaces:**
- Produces: `turns.proof(session, folder, answer=None, aborted=False)`, a dict only for the session's **last** turn when it has
  edits (outside scratch roots, not docs), its answer claims done (`CLAIMS`), it is complete, and no `after_edit` command matches
  `RUNS` or contains the detected check. `answer` given (from the `turn.complete` event) replaces the transcript's last answer and
  makes the turn complete unless `aborted`; the transcript then supplies only edits and commands, written long before the event. `key` is the turn's prompt
  `ts`. `text`: ``"Prove it works: run `npm test` and show me the output."``, or with no check
  `"Prove it works: show me the command output that proves it [ASK: how to check]."`
  `watch.build(path, session=None, notice=True, folder=None)`: the tick passes its `project`; the standalone panel passes the
  session's folder from its newest history row (`r[1]`). The newest entry gets `e["proof"]`; `card_lines` adds a section `("info", "head", "Edited files and said done, but
  ran no check after", "", None)` then `("info", "text", <text>, "", "proof")`. The tick adds `"proof": {...} | None`;
  `pane.py --proof --session S [--project P]` reads `{"answer": str, "aborted": bool}` on stdin (empty stdin: from the transcript)
  and prints the same JSON or `null`. `PaneState.proof?: { key; text; check } | null`.

- [ ] **Step 1: Write the failing Python tests:**
  - `proof`: edited + "Fixed: the parser handles empty input now." + no command after → the dict; the same turn whose final
    record is not written yet, with `answer=` the event's text → the dict; `aborted=True` → None; edits only to `notes.md`, under
    `~/.claude` or the temp folder → None; with `ctx_execute` shell `npm test` after the last edit → None; with `npm test` after the last edit →
    None; with `pytest -q` (a `RUNS` match in a project whose check is `npm test`) → None; no edits → None; answer "I couldn't find
    the cause." → None; turn not complete → None; an earlier turn meeting all three but the last not → None.
  - `CLAIMS` matches `done`, `fixed`, `implemented`, `works now`, `is working now`, `should work now`, `all set`, `resolved`; does not
    match `not done yet`, `isn't fixed`. `RUNS` matches `npm test`, `pnpm run build`, `npx tsc --noEmit`, `pytest`,
    `python3 -m unittest`, `go test ./...`, `cargo build`, `make`, `claude plugin test .`, `python3 scripts/pane.py --json`,
    `node dist/cli.js`; not `ls`, `cat a.py`, `git status`, `grep -n x`.
  - `watch.card_lines` for an entry with `proof` contains both lines, the second with action `"proof"`; the standalone panel's key
    copies `proof["text"]` (pick a free key: `ALIASES` uses `p` for up; `v` is suggested) and sets the message
    `copied: paste it as your next prompt`.
  - Tick `proof` equals `turns.proof`; `--proof` prints it.

- [ ] **Step 2: Write the failing module tests:**
  - After `turn.complete`, a state with `proof` and an empty box → `$.prompt.suggest` with the proof text, once per `proof.key`
    (a second refresh with the same key suggests nothing; a new key suggests again); never while a turn runs or the box has a draft.
  - `turn.complete` (pane open or closed) runs `--proof --session <id> --project <folder>` with
    `{"answer": e.answer, "aborted": e.isAborted}` on stdin and offers the Tab suggestion from its answer: the event's own answer
    cannot race the transcript. The card line comes from the tick, whose later refreshes read the written transcript.
  - The card's `proof` line renders a Button **Ask for proof**; pressing it fills the box with the text (`fillBox`).
  - `proof` null → no button, no suggestion.

- [ ] **Step 3: Run both suites to see them fail** (commands as in Task 3, plus `tests.test_turns tests.test_watch`).

- [ ] **Step 4: Implement.** In the module, `line()` maps action `"proof"` to the Button; `turn.complete` calls a
  `offerProof($, p)` that tracks the last offered key (reset on `session.start`) and reuses `offerTab`'s guards (not `suggested`,
  which is the handoff's).

- [ ] **Step 5: Run** the Step 3 commands. Expected: all pass.

- [ ] **Step 6: Commit** `feat: the done check asks for proof after an unchecked "done"`

---

### Task 6: Docs and the whole suite

**Files:**
- Modify: `docs/usage.md` (a "Prove it" paragraph: the tail, **Add the check**, the rewrite, the done check and its three
  conditions), `CHANGELOG.md` (Unreleased entry), `skills/coach/SKILL.md` only if a command changed (none planned)

- [ ] **Step 1: Write the docs.**
- [ ] **Step 2: Run the whole suite**

Run: `python3 -W error::ResourceWarning -m unittest discover -s tests 2>&1 | tail -3; claude plugin test . 2>&1 | tail -3; npx -p typescript@5.6.3 tsc -p . --noEmit 2>&1 | grep -c "error TS"`
Expected: Python `OK`; plugin tests all pass; tsc 34 errors, all in `hooks/coachline.test.ts` and the same set as on `main`.

- [ ] **Step 3: Commit** `docs: prove it and the done check`
