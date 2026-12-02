# Rewrite before send: the first Enter gets you the better prompt

## Intent

Today coachline's enhanced prompt shows up only after Claude has already started on the original, so the turn is half spent
before you see how the prompt could be better. With this mode on, the first Enter does not start Claude: coachline writes the
enhanced prompt and puts it in your prompt box. The second Enter sends what is in the box.

## Goals

- First Enter on a prompt: held, the original goes back in the box, the enhanced prompt (with `[ASK: …]` gaps in bold) replaces it
  when ready, and the panel shows the improvement card for it.
- Second Enter: sends whatever the box holds (the enhanced prompt, your edit of it, or the original).
- A predictable mode: every prompt is held while it is on, except the ones listed under "Let through".

## Non-goals

- Sending anything for you. Nothing is sent without your Enter (same rule as Use).
- The desktop app and the editors: coachline cannot fill their prompt box, so prompts go through there as today.
- Working out the improvement while you type (one Claude call per pause; rejected below).

## Anti-goals (a failure even if it works)

- Losing your text: a prompt is held only when the original can go back in the box first (Hold's existing guard).
- Getting stuck: an Enter must never be held twice in a row, and a failed or slow rewrite must leave you able to send.
- Overwriting what you are typing: if you edit the box while the rewrite runs, the result goes to the panel only.

## Approaches

- **A. In coachline's Claude Code module (picked).** Extends Hold's drop-and-refill in `hooks/coachline.tsx`; the draft goes on
  stdin to a new `pane.py` mode that runs `advisor.advise`. The only approach that gives the two-Enter flow.
- B. Claude Code's built-in prompt-submit hook (`hooks.json`, block with a reason). Works on every surface, but the blocked
  prompt leaves the box, nothing shows during the wait, and you would paste the result yourself.
- C. Rewrite while typing so it is ready at Enter. No wait, but one Claude call per typing pause. Dropped.

## Decisions

Yours:
- Every prompt is held while the mode is on (not only vague ones, not per-prompt opt-in).
- Approach A.

Mine (correct any of these):
- **Setting:** a third Hold value: `/coach hold rewrite` (`setup.py --hold rewrite`). `on` keeps today's vague-only hold, `off`
  stays the default. Stored as `hold: "rewrite"`; `coach.hold_on()` keeps meaning vague-only hold, a new `coach.hold_mode()`
  answers `off|vague|rewrite`. Before turning it on, `/coach` says in one sentence that every prompt stops at Enter and goes to
  Claude for a rewrite, and waits for a yes.
- **Let through (never held):** slash commands, `!` and `#` lines, prompts with attachments, prompts not from you (plugins,
  schedules, peers), prompts under 3 words ("yes", "go on"), prompts sent while Claude is working (a steer must not wait), and the
  first Enter after a hold (below). Also let through in a project in `llm-off.txt` (`coach.llm_off`), which never reaches Claude,
  so the mode falls back to vague-only hold.
- **Second Enter:** after a hold, the next Enter sends whatever is in the box, with no time limit. No second rewrite, even if
  you edited the enhanced prompt.
- **While waiting:** the line under the box reads `· coachline is writing a better prompt… Enter sends yours as is`. Enter
  before the result arrives sends the original; the late result then goes to the panel only.
- **When it lands:** if the box still holds the original exactly, the enhanced prompt replaces it (with `[ASK]` in bold, the
  way Use fills it), and the line reads `· better prompt in the box: fill [ASK], then Enter`. Otherwise the box is untouched and
  the panel card says so.
- **Failure:** the rewrite is capped at 60 s. On a timeout or error the original stays in the box and the line reads
  `· couldn't write a better prompt: Enter sends yours`.
- **Panel:** a "Not sent yet" card above the thread with the prompt, what to improve, and the enhanced prompt (the same
  sections a sent prompt gets). When the sent prompt arrives in the transcript, the panel reuses this result instead of asking
  Claude about it again.
- **New `pane.py --rewrite [--project P]`:** the draft on stdin → the advisor's JSON on stdout (task, tips, use, after),
  synchronously. The prompt text never goes on argv or into a file.
- **Windows terminal:** the box fill works there, so the hold works; watch.py's separate panel does not show the "Not sent yet"
  card.
- **Docs:** README's Hold section, `skills/coach/SKILL.md`, `setup.py` help, `docs/usage.md`, CHANGELOG.

## Left to the builder

- How the "Not sent yet" card is stored and keyed in pane state, and how the panel matches the sent text to it (the original or
  the enhanced text).
- Test layout: `tests/test_pane.py` for `--rewrite` (with `tests/fake_claude.py`), `hooks/coachline.test.ts` for the hold rules.
