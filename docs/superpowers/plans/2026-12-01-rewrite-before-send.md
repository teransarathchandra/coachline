# Rewrite Before Send Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** With `/coach hold rewrite` on, the first Enter holds the prompt, coachline asks Claude for the enhanced prompt and puts it in the box; the second Enter sends whatever the box holds.

**Architecture:** A third Hold value (`rewrite`) in the settings. The pane module (`hooks/coachline.tsx`) drops the prompt at `prompt.submit` as Hold does today, then sends the draft on stdin to a new `pane.py --rewrite`, which runs `advisor.advise` and saves the result in a new `scripts/drafts.py` store. The panel reuses that store: a "Not sent yet" card until the prompt is sent, then the sent prompt's card without a second Claude call.

**Tech Stack:** Python ≥ 3.9 standard library only (scripts, `unittest`); TypeScript pane module tested with `claude-code/testing`.

**Spec:** `docs/superpowers/specs/2026-12-01-rewrite-before-send-design.md`

## Global Constraints

- Python 3.9 floor, no new dependencies; CI runs Ubuntu, macOS and Windows.
- The draft goes to `pane.py` on stdin only: never argv, never a log. `drafts.jsonl` stores the draft only redacted (`coach.redact`), like the panel's entries.
- `pane.py` prints JSON with `json.dumps` defaults (ASCII), so Windows code pages never garble it (as `--score` does).
- Nothing is ever sent for the person: coachline only drops and fills the box.
- A prompt is held only after `$.prompt.fill` of the original returned `isFilled: true`.
- Rewrite cap: 60 s (`run` timeout 60000 ms; `advisor.advise(..., timeout=55)`).
- Copy, verbatim:
  - drop message: `coachline is writing a better prompt: press Enter again to send yours as is`
  - waiting tail: `· coachline is writing a better prompt… Enter sends yours as is`
  - landed tail, with `[ASK`: `· better prompt in the box: fill [ASK], then Enter`; without: `· better prompt in the box: Enter sends it`
  - failure tail: `· couldn't write a better prompt: Enter sends yours`
  - panel card title: `Not sent yet`
- Run Python tests with `python -W error::ResourceWarning -m unittest discover -s tests`; the pane module with `claude plugin test .`.

## Review Focus

- Claude Code hands the dropped prompt back joined to what coachline filled (the `back`/`twice` case): the box must end up holding the original once, so the result still lands. Test in Task 4.
- A late answer (you already pressed Enter, or are typing the next prompt) must never fill the box. Test in Task 4.
- A private project (`coach.llm_off`) or panel AI off: the draft never reaches Claude, even if `--rewrite` is called directly. Tests in Tasks 1 and 2.
- Non-ASCII and multi-line drafts arrive intact through stdin and the enhanced prompt comes back intact. Test in Task 2.
- A pause-score landing while the rewrite runs must not replace the waiting tail. Test in Task 4.

---

### Task 1: The `rewrite` hold mode setting

**Files:**
- Modify: `scripts/coach.py` (next to `hold_on`, ~line 612)
- Modify: `scripts/pane.py` (`score`, ~line 106; `tick` return, ~line 100)
- Modify: `scripts/setup.py` (`--hold`, ~lines 11, 115-119, 145)
- Modify: `skills/coach/SKILL.md:20`
- Test: `tests/test_pane.py`, `tests/test_defaults.py`

**Interfaces:**
- Produces: `coach.hold_mode() -> str` in `("off", "vague", "rewrite")`, from setting `hold` (`True` or `"vague"` → `vague`, `"rewrite"` → `rewrite`, else `off`). `coach.hold_on()` keeps returning `hold_mode() == "vague"`.
- Produces: `pane.hold_for(project: str | None) -> str`: the effective mode, `rewrite` downgraded to `vague` when `not coach.ai_on()` or `coach.llm_off(project or "")`.
- Produces: `score(...)` JSON gains `"mode": hold_for(project)` on every answer, including the early-return one; `"hold"` becomes `mode == "vague"`. `tick(...)` JSON gains `"hold": hold_for(project)`.

- [ ] **Step 1: Write the failing tests** in `tests/test_pane.py` (class `Tick`):
  - `test_score_carries_the_hold_mode`: by default `score("fix it now please")["mode"] == "off"`; after `set_setting("hold", True)`: `mode == "vague"`, `hold is True`; after `set_setting("hold", "rewrite")`: `mode == "rewrite"`, `hold is False`.
  - `test_rewrite_falls_back_to_vague_without_claude`: with `hold="rewrite"` and `set_setting("panel_ai", False)`, `mode == "vague"` and `hold is True`; with panel AI on but the project listed in `coach.OFF`, `pane.score("fix it now please", "/w/secret")["mode"] == "vague"`.
  - Update the expected dicts in `test_score_reads_the_draft_from_stdin` and `test_score_is_quiet_for_commands_and_with_hints_off` with `"mode": "off"`.
  - In `tests/test_defaults.py`, next to the existing `--hold` test: `setup.py --hold rewrite` stores `"rewrite"` and prints a line starting `Hold REWRITE:`; `--hold maybe` exits with `usage: setup.py --hold on|off|rewrite`.
- [ ] **Step 2: Run them** — `python -m unittest tests.test_pane tests.test_defaults -v`. Expected: the new tests FAIL (`KeyError: 'mode'`, usage text).
- [ ] **Step 3: Implement** `hold_mode`, `hold_for`, the score/tick fields, and `setup.py --hold on|off|rewrite`. `on` stores `True` (today's value, so old configs keep working). The `rewrite` print: `Hold REWRITE: every prompt stops at Enter and goes to Claude for a better version, which lands in your prompt box. Press Enter again to send what the box holds. Turn off: setup.py --hold off`. The status line prints the mode (`off`/`on`/`rewrite`). In `SKILL.md`, add `/coach hold rewrite`: before running it, say in one sentence that every prompt will stop at Enter and go to Claude for a rewrite, and wait for a yes.
- [ ] **Step 4: Run** `python -W error::ResourceWarning -m unittest discover -s tests`. Expected: all PASS.
- [ ] **Step 5: Commit** — `git commit -m "feat: hold rewrite mode setting"`

### Task 2: `drafts.py` and `pane.py --rewrite`

**Files:**
- Create: `scripts/drafts.py`
- Modify: `scripts/coach.py` (add `DRAFTS = os.path.join(STATE, "drafts.jsonl")` beside `REWRITES`; trim it in `sweep` like `REWRITES`, keep 200)
- Modify: `scripts/pane.py` (`main`: `--rewrite` flag, usage line in the docstring)
- Test: `tests/test_drafts.py` (new; fake Claude set up as `tests/test_advisor.py` does: `COACHLINE_CLAUDE`, `FAKE_JSON`, `FAKE_MODE`)

**Interfaces:**
- Consumes: `pane.hold_for(project)` (Task 1), `advisor.advise(text, fails, timeout, context)`, `coach.redact`, `coach.RULES`.
- Produces: `drafts.rewrite(text: str, session: str, project: str | None) -> dict` returns `{"after": str, "advice": dict}`, appends a record `{"ts": float (unix seconds), "session": str, "text": redact(text)[:2000], "keys": [sha(text), sha(after)], "advice": dict}` to `coach.DRAFTS`; raises `RuntimeError`/`ValueError` from the advisor. Context: up to 5 earlier prompts of `session` from `coach.load_full(coach.HIST)`, filtered and redacted as `coach.bg_rewrite` does (extract that filter into `coach.thread_context(rows, session, before_index=None) -> list[str]` and use it in both).
- Produces: `drafts.sha(text: str) -> str` = `sha1(text.strip().encode()).hexdigest()[:12]`.
- Produces: `drafts.lookup(text: str) -> dict | None`: the advice of the newest record whose `keys` contain `sha(text)`.
- Produces: `drafts.pending(session: str, last_sent_ts: float | None) -> dict | None`: the newest record of `session` with `ts > last_sent_ts` (any record when `None`).
- Produces: `pane.py --rewrite [--session S] [--project P]`: draft on stdin → stdout `{"after": ..., "advice": ...}`, exit 0. Exit 1 with a one-line stderr when `hold_for(project) != "rewrite"` (`rewrite is off here`), when the draft is empty, or when the advisor fails.

- [ ] **Step 1: Write the failing tests** in `tests/test_drafts.py`:
  - `test_rewrite_returns_the_enhanced_prompt_and_saves_it`: `FAKE_JSON` an advisor answer with `"after": "Add a dark mode toggle to src/settings.tsx. [ASK: which themes]"`; running `pane.py --rewrite --session s1 --project /w` with the draft on stdin exits 0, its JSON `after` equals that text, and `drafts.lookup` finds the advice for the draft and for the `after` text.
  - `test_rewrite_keeps_unicode_and_newlines`: the draft `"請求モジュールを直して\nsecond line"` arrives verbatim in `FAKE_LOG`, and stdout decodes as ASCII.
  - `test_rewrite_never_reaches_claude_when_off`: with `hold` unset, with `panel_ai` off, and with the project in `coach.OFF`, exit 1 and `FAKE_LOG` is empty.
  - `test_rewrite_keeps_secrets_out_of_the_store`: a draft containing `sk-test1234567890abcdef1234` leaves no `sk-test1234567890` in any file under the config dir.
  - `test_rewrite_failure_exits_1`: `FAKE_MODE=fail` → exit 1, a stderr line, no record saved.
  - `test_pending_until_the_next_prompt_is_sent`: a record at ts 100 is pending for `last_sent_ts` 50 and `None`, not for 150, and not for another session.
- [ ] **Step 2: Run** `python -m unittest tests.test_drafts -v`. Expected: FAIL (`No module named 'drafts'`).
- [ ] **Step 3: Implement** `scripts/drafts.py` and `--rewrite` (read stdin as bytes, decode UTF-8 with `replace`, like `--score`).
- [ ] **Step 4: Run** the full Python suite. Expected: all PASS (`bg_rewrite` tests still pass after the `thread_context` extraction).
- [ ] **Step 5: Commit** — `git commit -m "feat: pane.py --rewrite for a prompt not sent yet"`

### Task 3: The panel reuses the rewrite

**Files:**
- Modify: `scripts/watch.py` (`build`, ~line 235; extract the per-row entry dict into `entry_for(ts, proj, text, gap, rec, mem) -> dict`)
- Modify: `scripts/pane.py` (`tick`)
- Modify: `types/index.d.ts` (`PaneState.unsent?: PaneEntry | null`, `PaneState.hold?: 'off' | 'vague' | 'rewrite'`)
- Test: `tests/test_pane.py`

**Interfaces:**
- Consumes: `drafts.lookup`, `drafts.pending` (Task 2).
- Produces: in `build`, a row with no `rewrites.jsonl` record uses `{"advice": drafts.lookup(text)}` when that finds one.
- Produces: `tick(...)["unsent"]`: `None`, or a `PaneEntry` for `drafts.pending(session, ts of this session's newest sent prompt)` with `state: "unsent"`, `words: "not sent yet"`, `stamp` of its `ts`, `lines` from `watch.card_lines` over an entry made by `entry_for`.

- [ ] **Step 1: Write the failing tests** (class `Tick`):
  - `test_a_sent_rewritten_prompt_is_not_analysed_again`: save a drafts record for VAGUE whose `after` is `"Fix the login redirect in src/auth.ts"`, then `history` with that `after` text sent in s1. The tick's entry shows that `after` and its state is `done`, and `self.io.enhanced == []`. Repeat with VAGUE itself sent.
  - `test_tick_shows_a_rewrite_not_sent_yet`: a record for s1 newer than s1's last prompt → `tick()["unsent"]["words"] == "not sent yet"`, and its lines contain the `after` text. After a newer s1 prompt is in history → `unsent is None`. A record for s2 never shows in s1.
- [ ] **Step 2: Run** `python -m unittest tests.test_pane -v`. Expected: FAIL.
- [ ] **Step 3: Implement** the lookup in `build`, `entry_for`, and `unsent` in `tick`. Also give `watch.status` an `unsent` state (glyph as `pending`).
- [ ] **Step 4: Run** the full Python suite. Expected: all PASS, snapshots unchanged (`tests/test_snapshots.py`).
- [ ] **Step 5: Commit** — `git commit -m "feat: the panel reuses a rewrite made before send"`

### Task 4: Hold and rewrite at Enter (pane module)

**Files:**
- Modify: `hooks/coachline.tsx` (`run` ~line 112, `score` ~line 227, `prompt.submit` ~line 291, `session.start` ~line 278)
- Modify: `README.md` (Hold bullet, ~line 78), `docs/usage.md` (Hold), `CHANGELOG.md` (Unreleased)
- Test: `hooks/coachline.test.ts`

**Interfaces:**
- Consumes: `pane.py --rewrite --session S --project P` (Task 2), the `mode` field from `--score` (Task 1), `PaneState.hold` (Task 3).
- Produces: `run($, args, stdin?, timeoutMs?)`: the timeout defaults stay (20000 / 3000), and `--rewrite` passes 60000.
- Produces: module state `mode: 'off' | 'vague' | 'rewrite'` (latest of the score answer's `mode` and the state's `hold`; `'off'` until known), `passNext: boolean` (reset at `session.start`), and `rewriting: { text: string } | null`.

Rules for `prompt.submit` when `mode === 'rewrite'`:
- Let through (call `next`):
  - `passNext` is true (clear it first)
  - `e.command`
  - `e.attachments?.length`
  - a non-human origin (`HUMAN`)
  - text starting with `!` or `#`
  - fewer than 3 words
  - `running !== null` (a turn is under way)
  - fill refused
- Otherwise fill the original in `replace` mode, set `back = e.text`, `passNext = true`, `rewriting = { text: e.text }`, set the `hint` atom to `{ draft: e.text, tail: <waiting tail>, hint: null, hold: false }`, start the rewrite in the background, and return `{ drop: <drop message> }`.
- When the answer lands, fill only if `passNext` is still true and `(await $.prompt.read()).text === rewriting.text`. Fill as `fillBox` does: `replace`, `[ASK]` bold, no arming. Then set the landed tail for the enhanced text.
- On failure, under the same condition, set the failure tail on the original.
- Either way, clear `rewriting` and `void refresh($)` when `active`.
- `score()` must not overwrite the hint while `rewriting?.text === draft`.

- [ ] **Step 1: Write the failing tests.** Extend `hinting()` with `mode?: 'off' | 'vague' | 'rewrite'` (returned as the score's `mode`), `rewrite?: (draft: string) => object | 'fail'` with an optional gate promise, and a `box` that `prompt.fill` updates and `prompt.read` returns. Tests:
  - `rewrite holds every prompt at Enter, puts the better prompt in the box, and the second Enter sends it`: the first submit's `drop` equals the drop message, `filled[0]` is the original, after the gate opens `filled[1]` is the `after` text with its `[ASK: …]` decorated bold, `sent == []`, and the second submit of the enhanced text is sent.
  - `the draft goes to pane.py --rewrite on stdin only, with the session and project`: argv contains `--rewrite`, `--session`, `s1`, `--project`, `/w` and not the draft; stdin is the draft.
  - `while the rewrite runs the line under the box says so, and a pause-score does not replace it`: tails equal the waiting tail before and after `clock.advance(600)`.
  - `Enter before the better prompt arrives sends yours, and the late answer never fills the box`.
  - `typing while the rewrite runs keeps your text; the answer goes to the panel only`: no second fill, and the pane refreshes.
  - `a rewrite that fails leaves yours in the box and says so under it`: the failure tail, then the next Enter sends.
  - `rewrite lets through short replies, commands, ! and # lines, attachments, prompts from others, and prompts sent while Claude works`: each with `drop` undefined and no `--rewrite` run.
  - `rewrite lands after Claude Code hands the prompt back doubled`: `handBack(original + '\n' + original)` before the gate opens, then the enhanced text is filled.
  - `rewrite holds nothing it cannot put back`: with `refuse: true`, sent at once.
  - `mode off and vague keep today's behaviour`: the existing hold tests still pass unchanged.
- [ ] **Step 2: Run** `claude plugin test .`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement** the rules above in `hooks/coachline.tsx`.
- [ ] **Step 4: Run** `claude plugin test .` and the Python suite. Expected: all PASS.
- [ ] **Step 5: Docs.**
  - README Hold bullet: add one sentence on `/coach hold rewrite`, saying the first Enter puts a better prompt in the box and the second sends what the box holds.
  - `docs/usage.md`: the same, plus the let-through list.
  - CHANGELOG Unreleased: one line.
- [ ] **Step 6: Commit** — `git commit -m "feat: the first Enter puts a better prompt in the box"`

### Task 5: The "Not sent yet" card in the pane

**Files:**
- Modify: `hooks/coachline.tsx` (Pane render, ~line 370 onward)
- Test: `hooks/coachline.test.ts`

**Interfaces:**
- Consumes: `PaneState.unsent` (Task 3).

- [ ] **Step 1: Write the failing tests:**
  - `a prompt held for a rewrite shows as Not sent yet while you follow the newest prompt`: with `STATE({ unsent: <entry with after "Add a dark mode toggle"> })` and `sel` -1, the rendered pane contains `Not sent yet` and the `after` text, and Use fills it.
  - `↑ from the Not sent yet card goes to the thread's newest prompt`.
  - `every surface shows the Not sent yet card`: run the existing surface loop with `unsent` set.
- [ ] **Step 2: Run** `claude plugin test .`. Expected: FAIL.
- [ ] **Step 3: Implement.** When `s.unsent` is set and `sel === -1`, draw it with the same card code as an entry, titled `Not sent yet`. `↑` steps into `s.entries`, and selecting past the last entry returns to it. The header count is unchanged.
- [ ] **Step 4: Run** `claude plugin test .` and the Python suite. Expected: all PASS.
- [ ] **Step 5: Commit** — `git commit -m "feat: Not sent yet card in the pane"`
