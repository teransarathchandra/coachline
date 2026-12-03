# coachline 0.19 "Proof & handoff": design

## Intent and why

The next release is built for the heaviest user first (the author, who uses coachline daily); others benefit from the same
features. Success means **fewer wasted turns, measured locally**. The author's last 30 days (284 prompts) show where turns are lost:

- Not to "no, I meant…" corrections (0 found) or interruptions (5). Rework by those signals is rare.
- To **re-explaining context in a new session**: the top repeated request in the history review is "write a handoff prompt" (10×).
- To **work with no way to prove it is done**: half the prompts are under 6 words, and the review learned "still not working, no
  criteria" and "vague done criteria" as habits. The hint already says "say what proves it is finished" but never offers the check.

coachline stays **live and per prompt**: it acts before and during a turn. 30-day reports are left to Claude Code's built-in
`/insights`; `/coach review` keeps drafting skills but no second report is built.

## Goals

1. **Handoff + Continue**: one action writes a next-session prompt from this thread; the next session in that folder starts from it.
2. **Prove it's done**: the hint, the rewrite and a panel button propose a real check for the project the turn worked in.
3. **Done check**: when a turn edited files and claimed done without running a check, offer "ask for proof" in one key.
4. **Wasted-turn evidence**: count wasted turns by a wider definition and show the trend, so 0.19 can show it worked.

## Non-goals

- Competing with `/insights` (30-day friction reports, CLAUDE.md suggestions).
- Turning corrections into CLAUDE.md rules, a "plan this first?" hint, prompt templates, a git-shared Library, and bringing the
  hint/hold to the desktop app, editors and Windows: all deferred to 0.20.
- Sending anything for the person. coachline fills the box or offers a Tab suggestion; the person presses Enter.

## Anti-goals (failures even if it works)

- A done check that fires on most turns: it gets ignored. It speaks only when all its conditions hold.
- A handoff that is a list of prompts with no why: not worth reading. It must say the goal and the decisions.
- Any new data leaving the machine without an opt-in, or any prompt or code in a file outside `~/.claude/coach/` unredacted.
- Slowing Enter, a turn, `/clear` or `/exit`.

## Constraints

- Principles unchanged: local only, no API key, Python standard library only, Claude only through the user's own `claude -p`.
- Python ≥ 3.9; CI on Ubuntu, macOS, Windows. The pane module (`hooks/coachline.tsx`) is tested with `claude plugin test .`.
- Projects in `llm-off.txt` never reach Claude; panel AI (`/coach panel-ai`) governs automatic analysis only, as hold rewrite already
  treats it.
- 85% of the author's prompts are sent from folders with no git repo and no manifest (mostly the home folder). Anything that needs
  "the project" must find it from what the turn touched, not from the session folder.
- The Tab suggestion (`$.prompt.suggest`) shows only while the prompt box is empty and no turn runs; the terminal only.

## Approaches

**Turn tracking** (what a turn edited, ran and said), shared by features 2–4:

- **A. Read the session transcript after each turn (picked).** `pane.py` already reads transcripts
  (`~/.claude/projects/*/<session>.jsonl`, `coach.sync_transcript`) for the desktop app and editors. It survives a module reload,
  works on every surface including the standalone Windows panel, and adds no hooks. Risk: the transcript format is undocumented
  (already a listed known limit); if it changes, these features go quiet rather than break.
- B. The module watches `tool.call` / `turn.complete` live and writes per-turn facts: exact, but lost on a reload mid-turn, absent
  from the Windows panel, and more coupled to a plugin API that changes between releases.
- C. A `PostToolUse` command hook: a Python process per tool call slows every turn. Rejected.

**Handoff writing**: one sensible way, `claude -p` over the redacted thread, as the panel's analysis works today.

## Decided (by the person)

### 1 · Handoff + Continue (first PR)
- Made on request: a pane button **Hand off** and `/coach handoff`.
- Offered (never made automatically) at the start of the next session in a folder, when the last session there had 5+ prompts and
  no handoff: the pane shows **Make a handoff of your last session (<date>)**. This covers `/exit` and `/clear` without delaying
  either.
- Claude writes it from this thread's prompts and Claude's final answers, redacted: goal, decisions, open items, files touched,
  next step. In an `llm-off.txt` project a local skeleton instead (the prompts' gist and the files touched, no Claude).
- Saved per folder and copied when made. Kept 30 days.
- **Which handoff Continue offers** (most sessions start in the home folder, where one folder holds unrelated work): each handoff
  records the folder it was made in and the project it worked in. A new session in a folder lists that folder's handoffs from the
  last 3 days, up to 3, each titled by its goal, as **Continue from <date>: <goal>** pane cards whose Use fills the box. The Tab
  suggestion (empty box) appears only when exactly one such handoff exists and it is under 24 hours old. In a project folder there is
  normally one, so it is a single Tab.

### 2 · Turn tracking + prove it + done check (second PR)
- **Where the check comes from**: the project of the files this thread edited (the nearest `package.json`, `pyproject.toml`,
  `Makefile`, `go.mod` or `Cargo.toml` above them), else the session folder's; its test, then typecheck, then build command. None
  found: "show the command output that proves it works" with an `[ASK: how to check]` gap.
- **While drafting**: the line under the box shows it (`· check: npm test`); the pane has **Add the check**, appending it to the
  draft (fill, never send). With hold rewrite on, the better prompt includes the check.
- **Done check** speaks only when a turn (1) edited files, (2) ended with an answer claiming it is done or fixed, and (3) ran no
  test, build or run command after its last edit. Then **Ask for proof** appears as the Tab suggestion and as one line with a
  button on that prompt's card; Use fills the box. Nothing is held or sent.

### 3 · Wasted-turn evidence (third PR)
- A wasted turn is: a turn you interrupted; a follow-up saying the last answer missed (the correction detector widened to "you
  didn't understand", "that's not what I…", "still not working" and the like); a turn that claimed done without proof (the done
  check's condition); a new session that re-explains a task from an earlier one.
- Shown as one pane line ("this week: 3 wasted turns (−40%)") and a weekly trend in `/coach stats`.

### Release
- Order: fix #61 (merged), then the three PRs above, each shippable alone; then 0.19.0 with README, `docs/usage.md`, website and
  CHANGELOG updated.

## The builder's calls (proposed by Claude, not objected to)

- **Re-explained**: a session's first prompt that closely matches a prompt of another session in the same folder within 7 days,
  when that session did not start from Continue. Similarity reuses the Library's matching (`library.match`) or the same method.
- **Handoff**: about 250 words or fewer; written by the "research" model setting (`coach.model_for("research")`, Sonnet by
  default), since a thread summary needs more than Haiku. Stored redacted under `~/.claude/coach/handoffs/`, keyed by folder.
- **Surfaces**: the Tab suggestions and the line under the box are terminal only; cards and buttons also work in the desktop app
  and the editors (Use copies where there is no box).
- **"Claims done"**: a local check of the turn's last answer (done / fixed / implemented / works now and the like, in English
  only; a miss is silent); "run" commands are recognised from the detected project commands plus common test/build/run runners.
- **`llm-off.txt` projects** keep every local feature (turn tracking, prove it, done check, evidence); only the handoff changes,
  to the local skeleton.
- **Where turn tracking runs**: in `pane.py`'s tick, which the module already runs after `turn.complete`; it reads the transcript
  once per new turn and caches the facts per session under `~/.claude/coach/`. The module turns the tick's answer into the Tab
  suggestion. The standalone panel (`watch.py`, Windows) shows the same card line, without Tab. Nothing runs inside a turn.
- **Sessions**: a session started with `/clear` or fresh is new; a `--resume` / `/resume` is not (no offer, no Continue). "The last
  session" in a place is the most recent other session there by its last prompt; two open at once are simply two sessions.
- **Several projects in one turn**: the project with the most edited files in the thread (ties: the latest edit); edits under
  `~/.claude`, the temp folder or a scratchpad do not count. "Nearest" is the first manifest found walking up from the files. Test,
  typecheck and build commands are new extraction (`stackinfo.py` reads frameworks today, not scripts): `package.json` scripts,
  `pyproject.toml` / `pytest`, `Makefile` targets, `go test`, `cargo test`. The check is only shown and filled, never run.
- **Evidence sources**: interruptions and corrections come from `outcomes.jsonl` as today (the module records them), with the
  widened correction phrases; done-without-proof from turn tracking; re-explained from `history.jsonl`. The count is per rolling 7
  days, compared with the 7 days before as a rate per prompt ("−40%"); nothing is compared before there are two weeks of 0.19 data
  (the old definition is not a baseline). `OUTCOME_DAYS` (90) covers the trend.
- **Re-explained**, beyond the rule above: only first prompts of 8+ words, not commands, and not a close match of a saved Library
  prompt (habitual openers such as "write a handoff prompt" are repeats, not re-explaining).
- **Copy**: a handoff is copied only when you made it (button, `/coach handoff`, or Make on the offer); the text is the redacted
  handoff.

## Left to the builder

- Transcript parsing details: which entries carry edits (Edit, Write, MultiEdit, NotebookEdit), commands (Bash) and the final
  answer; per-turn boundaries.
- Storage layout and file names for handoffs and turn facts, trimming in `coach.sweep`.
- The handoff prompt's wording, the local skeleton's format, the "Continue" and "Make a handoff" card copy.
- How the stats trend is computed and printed; the correction phrases beyond those listed.
- Tests per PR; the README/website wording at release.
