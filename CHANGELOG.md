# Changelog

All notable changes to coachline. Versions follow [semantic versioning](https://semver.org); the version lives in `.claude-plugin/plugin.json`.

## Unreleased

- **`/coach help`**: lists every `/coach` command with one line each; `/coach ?` and an option coachline doesn't know show it too. Typing `/coach ` now shows the main options as a hint in the slash menu.
- **Your asks**: coachline reads what you asked for that a session can show (create a branch, push, open a pull request, merge, run the tests, update a named file) and what you ruled out (don't merge, no worktree, never commit or push to main), and holds each against the session's own record: the commands, their results, the git branch they ran on, the files edited and tools such as `EnterWorktree`. Each prompt's card lists them with what the session shows: done (with the command), failed, not seen, kept or broken. Asks made in one prompt are satisfied by any later turn of the session. Local, no model call; the grammar is held to 81 labelled cases, the author's own prompts and the traps a review found ("Don't worry, merge it", "Create a branch protection rule"), with no ask read from any of its 36 negatives. A file only named in a command (`cat README.md`) shows as *only named*, never as done.
- **Said done, but not all you asked is seen**: when a turn ends claiming it is done and asks of yours are not seen, the card says which, and **Ask about it** fills the box. It speaks once per ask, never when the answer ends by asking you something, and on a long brief only once another of its asks is seen, so a brief worked in stages is not flagged at its first stage. **Went against a rule you set** now also covers merging a pull request, creating a worktree, and committing or pushing to main.
- **Pass or fail from the output**: a check's result comes from its test runner's own summary (unittest, pytest, `claude plugin test` and bun, jest, vitest, mocha, go test, cargo test, rspec) when the exit status can't say, as with `pytest | tail -3`. On the author's sessions, 173 of 258 checks now have a result, where none had one. Only the verdict is kept, never the output. Typecheck and lint errors are not read, so a project's standing type errors never count as a failed check.
- **`/coach brief`**: the session's asks as a markdown table, ready to paste into a pull request.
- **The handoff carries what was never seen**: a handoff ends with the asks of yours its session never showed done, worked out locally.
- **Fix**: asking for a pull request ("raise the pr") now lifts an earlier rule against pushing, which the pull request needs; the receipt no longer calls that push a broken rule.

- **Receipts**: each prompt's card says what its turn did, read from the transcript on your machine: files edited (by the edit tools and by shell commands), checks run and whether they failed, commits and pushes. Two findings get a section with **Ask about it**, which fills the prompt box and never sends: **Said done, but its last check failed**, and **Went against a rule you set** when Claude pushed or committed though a plain sentence of yours said not to (quoted on the card). The rule grammar never reads conditional, narrower or quoted sentences; it is held to 80 labelled cases with no false rule on any of its 57 negatives. On the author's 248 turns it found no false finding. With no done check, the finding is also the empty box's Tab suggestion.
- **`/coach receipt`**: the whole session's receipt in plain text, for a long run you didn't watch.
- **Doctor measures what is used**: `/coach doctor` counts the last 14 days' receipts and how many hold rewrites were sent, as written or edited, and says how to stop them when none were.

- **Quieter analysis**: Claude analyses a prompt only when it lacks something (a complaint, a vague prompt, a risky change with no limits), no longer every prompt of 6 words or more. Commands, replies, bare pastes and clear prompts are skipped, and their card says why. On one heavy user's last 30 days that is 31% of typed prompts instead of 53%. `/coach doctor` shows how many analyses you used or copied, and how many skipped prompts were followed by a correction.
- **Privacy**: redaction now covers private keys, passwords in URLs, `github_pat_`, Google and npm keys, any `Authorization:` header, quoted key values and the user name in home paths. coachline's files are readable by you only on macOS and Linux. A drafted skill's name and description can no longer add frontmatter keys.
- **Turn cache redacted**: `turns-<session>.json`, which the done check reads, holds your prompts, Claude's answers and the commands it ran redacted, readable by you only. Caches written by 0.19, which held them unredacted, are deleted at session start.
- **Privacy fixes**: PGP private key blocks are redacted like other private keys; a drafted skill's `SKILL.md` is readable by you only as soon as it is written; and a Library prompt saved under older redaction rules is no longer suggested back to you right after Use, nor counted as a re-explained task
- **Library at home**: in a folder that is no project, the Library and the "similar prompt worked before" hint draw on every project's saved prompts (except those in `llm-off.txt`).

## 0.19.0 (2026-12-04)

Proof and handoff: hand a thread to the next session, prove work is done before you move on, and see how many turns were wasted each week.

- **Hold rewrite** (`/coach hold rewrite`): the first Enter does not start Claude; your prompt goes back in the box while Claude writes a better version, which lands in the box with its `[ASK: …]` gaps in bold and in the panel as **Not sent yet**. The next Enter sends what the box holds. Short replies, commands, prompts with an image and prompts sent while Claude works go straight through. The sent prompt is not analysed a second time. It works with Claude analysis on or off (turning it on is your yes to Claude seeing each prompt); a project in `llm-off.txt` holds vague prompts only.

- **Handoff and Continue**: **Hand off** in the Claude Code pane (or `/coach handoff`) writes a next-session prompt of the thread (goal, decisions, open items, files touched, next step), saves it and copies it. A new session in that folder shows **Continue from <date>** cards whose **Use** fills the box, and a single fresh handoff is the empty box's Tab suggestion. A new session also offers a handoff of your last session there when it had 5+ prompts. Claude writes it through your subscription, redacted; a project in `llm-off.txt` gets a local skeleton.

- **Prove it**: coachline finds the command that proves work done in the project the thread works in (its test, else typecheck, else build). The line under the prompt box shows it (`· check: npm test`) for a draft that doesn't say how to check, **Add the check** in the pane appends it to the draft, and hold rewrite's better prompt carries it. It is never run.
- **The done check**: after a turn that edited files, said it was done or fixed, and ran no test, build or run command after its last edit, the prompt's card says so and **Ask for proof** fills the box with a prompt that asks for the check's output; in the terminal it is also the Tab suggestion in the empty box, once per turn. The standalone panel shows it too (`v` copies). Nothing is held or sent.
- **Wasted turns**: coachline counts turns you interrupted, follow-ups saying the last answer missed (now also "you didn't understand", "that's not what I asked", "still not working", "that didn't work", "wrong file"), turns the done check flagged, and new sessions that explain again a task from the last 7 days. The Claude Code pane shows *this week: 3 wasted turns (−40%)*, and `/coach stats` prints the last 8 weeks. Local only

## 0.18.0 (2026-10-22)

Use and a hint as you type, the Library of prompts that worked, what vague prompts cost you, opt-in hold, a quality meter, and a website.

- **Use** puts the enhanced prompt in your prompt box with its `[ASK: …]` gaps in bold, for you to fill and send; it never sends anything. A draft in the box is replaced only on a second press. Where there is no prompt box (the desktop app, an editor), it copies instead.
- **A hint as you type**: after a short pause, the line under the prompt box shows how concrete your draft is and the one thing it lacks most. Worked out on your machine, the draft is never sent; terminal only for now. `/coach hints off` turns it off.
- The Claude Code pane shows the quality meter on each prompt too.

- **Library**: a prompt of 12 words or more that worked first time (its turn ended normally and your next two prompts didn't correct it) is saved on your machine, redacted. A draft close to a saved prompt gets `↻ similar prompt worked before` under the box, and **Library** in the Claude Code pane lists them with **Use** and **Forget**. Another project's prompts are offered when it shares a framework with this one, never from a project in `llm-off.txt`. Up to 200 per project and 500 in all, the least used dropped first. `/coach forget library` deletes them.
- The standalone panel (Windows Terminal, `/coach watch`) has the **Library** too: `l` opens it, `↑` `↓` choose a saved prompt, `c` copies it (the panel runs apart from Claude Code, so it copies rather than filling the prompt box) and `x` forgets it. The footer names `l`.

- **What your prompts cost you**: when you stop Claude mid-turn, or your next prompt starts with "no", "actually", "I meant" or "revert", coachline notes it on your machine (up to four words from the start of the prompt, known secret patterns redacted; kept 90 days). With enough of them, the patterns open with how often vague prompts led to rework compared with concrete ones.
- **Hold**, off by default (`/coach hold on`): a prompt the hint calls vague stops at Enter with what it lacks and goes back in the box; Enter again within 30 seconds sends it. It never waits on anything, so Enter is never slowed.
- Hints say why while you are new (fewer than 50 prompts in your history): `name a file, function, error or number — so Claude doesn't have to guess`. `/coach level beginner|pro|auto` sets it.
- `/coach forget outcomes` deletes the record of interrupted and corrected prompts.

- **A quality meter** on each prompt in the panel: five cells, filled by how concrete the prompt is (a file, an identifier, an error, a number, a link; what done looks like). It is worked out on your machine; nothing is sent.
- **Motion** in the panel: the header shimmers while Claude works, a new analysis unfolds top-down, Copied lights up for a moment. `/coach motion off` keeps every frame still, and it is off by itself with `NO_COLOR`, over SSH or in a terminal too slow to draw it. With motion off the panel no longer redraws ten times a second while Claude works.
- coachline's coral accent: the panel's name chip, the meter and the Copied flash in terminals with 24-bit colour (Windows Terminal, and any that sets `COLORTERM`); the Claude Code pane's name too. The desktop app and the editors keep their own theme.
- coachline's files are written whole or not at all, Claude Code's `settings.json` among them, so a crash or a full disk can no longer leave half a file. Each of coachline's own files carries a version.
- At session start, files of tabs and sessions untouched for 7 days are removed, and the log of analyses keeps its newest 5,000.
- `/coach forget all` deletes what coachline keeps, except your settings and `llm-off.txt`. `/coach doctor` says how much that is.
- The tests hold the local vagueness score to 40 labelled prompts in CI.

### Website and README

- **A website**: https://teransarathchandra.github.io/coachline/, published from `site/` by a GitHub Pages workflow, with the README's images. A new coral mark and banner, and a social preview image (`docs/demo/social.py`).
- **The website, redesigned** around coachline's keys: press H, Enter, E, U, C or L (or tap them) to see what each one does. The proof is the real thing: the panel's own output, rendered by `docs/demo/site_frames.py`, the recordings, and the live star count. No glow, no icon grids. JetBrains Mono is self-hosted (SIL Open Font License) so the panel's box drawing lines up. `PRODUCT.md` and `DESIGN.md` record the product and the design system.
- **Website audit and polish**:
  - **Honest keys:** only E, C and L are keys in coachline's panel, so only they are drawn as keycaps. The hint, Use and hold are dashed caps, with a legend.
  - **Shortcuts:** the page's single-key shortcuts have an on/off switch, never fire while a control has focus, and move focus to the section they open.
  - **Layout:** no sideways scroll at 320px, targets of at least 24px (44px for buttons on touch screens), a skip link, and font sizes in rem.
  - **Weight:** the recordings play as MP4 (2 MB instead of 6.7 MB) and the screenshots load as WebP. Inter and JetBrains Mono are self-hosted, so the page asks nothing of Google.
  - **Hero:** plays the real prompt recording, with a pause button.
  - **Demos:** every demo sits in one window chrome tagged "rendered output" or "illustration".
  - **Privacy:** the privacy section now says what is sent and to which model.
- **README and website**: recordings now cover only install and the vague prompt. A new task, Use, the hint and hold are animated illustrations with coachline's real messages, the same on the site and in the README (`docs/demo/scene_gifs.py` makes the GIFs from the site); browse, patterns and the Library are GIFs of the panel's own rendered frames. The meter in rendered frames no longer pushes the card's border out of line.
- **Website**: the hint and Use sections show animated illustrations instead of the macOS recordings, which were too small to read; hold gets one too. Each plays the true sequence with coachline's real messages (the hint and meter for each draft, Use asking before it replaces a draft, hold and the second Enter), the same at every width, and replays on its key.
- The README gains a short "Keep what works" section for Use, the hint, the evidence line, the Library and hold.

## 0.17.0 (2026-10-21)

- **VS Code, Cursor, Windsurf and Antigravity**: with the Claude Code extension, the coachline pane opens beside the Claude Code tab and updates as the analysis and the web finds come in. It is drawn in the editor's own theme, light or dark: its cards and border colour, its accent and text colours, its buttons, Copy first.
- A prompt sent in the desktop app or an editor shows in the pane within seconds, not when the turn ends, and every later prompt of the session shows too (before, only the first one did).
- An editor session never opens the Windows Terminal split.

## 0.16.0 (2026-10-21)

- **The Claude desktop app** (macOS and Windows): the coachline pane opens beside a Code session with your first prompt, and updates as the analysis and the web finds come in. It is drawn in the app's own design: its rounded cards, its text and accent colours in light and dark, and its buttons, Copy first. The terminal's pane and the Windows Terminal panel look and work as before.
- A desktop session's prompts are read from its transcript, since the app writes none to `history.jsonl`; coachline keeps them in `~/.claude/coach/prompts.jsonl` for the analysis and the history review.
- On Windows the pane finds Python through `py -3` when `python3` and `python` are missing or are the Microsoft Store stand-ins. A desktop session never opens the Windows Terminal split.

## 0.15.0 (2026-10-21)

- The Claude Code pane on macOS and Linux shows each part in its own rounded, coloured card, as the Windows panel does: your prompt white, Improve blue, the enhanced prompt cyan, web finds magenta. A web find shows its name in bold, then why, its link and its buttons beneath; bullets wrap under their text.
- The Claude Code pane shows the web research's finds as soon as they come in. It used to stop checking once the analysis was in, so finds that came later waited for the turn to end.
- The Claude Code pane wraps its text once, to its own width: lines are no longer pre-wrapped to the conversation's width and then wrapped again in a narrower side pane.
- The enhanced prompt never cites a paste you didn't make: a sentence pointing at a `[Pasted text …]` marker that isn't in your prompt is dropped, and the model is told not to add one.
- Claude Code's own commands with arguments (`/plugin marketplace add …`, `/model …`) no longer show up in the panel as prompts. A skill called with a task still does.
- The README opens with a screenshot of the panel's cards. The prompt GIF eases in on the panel once the result appears, and a new GIF shows a shoe store website prompt getting a skill to use, an enhanced prompt and web finds. Recorded at twice the size and zoomed with `docs/demo/zoom.py`.
- A new README that shows installing coachline and the panel opening beside Claude Code, then a prompt being improved; install per platform and the must-know keys; the details moved to `docs/` (usage, privacy and accuracy, troubleshooting).
- The install and prompt GIFs are recorded in the real Claude Code, in a separate demo login and a throwaway project; the others use made-up chats (`docs/demo/`). No real data appears in them.
- Contributing guide, code of conduct, security policy, issue and PR templates, Dependabot and `.editorconfig`.
- CI runs on pushes to `main` and on pull requests, with read-only permissions and pinned actions. A release workflow creates the GitHub release from a `coachline--v<version>` tag (`claude plugin tag`).
- Removed the internal design plans and specs (`docs/superpowers/`).

## 0.14.0 (2026-10-13)

- **Web research** once per new task: tools, modern approaches, official docs and reference sites matched to your project's framework versions, each link checked on your machine. Checked links are added to the enhanced prompt as References.
- New panel keys: `x` hides a web suggestion for good, `a` marks one you already use, `r` looks on the web again. What you hid or use is remembered locally, and a suggestion appears with two prompts at most.
- Analysis is on by default everywhere, with separate switches for research (`/coach research on|off`) and a model per pass (`/coach model fast|research haiku|sonnet|opus`).
- The Windows panel shows each part in its own coloured card with header and footer bars, a spinner while Claude works and a Copied flash. Each Windows Terminal tab gets its own panel.
- The enhanced prompt keeps up to 2000 characters and ends at a whole sentence.
- `NO_COLOR` set by Claude Code for its own commands no longer greys out the Windows panel.
- `/coach doctor` says how to switch each setting.
- `eval_suggest.py` measures the suggestion engine on 10 fixed prompts (live, not in CI).

## 0.13.0 (2026-10-02)

- coachline opens as a native **Claude Code pane** on macOS and Linux (Claude Code 2.1.287+), by itself at session start.
- Claude analysis and auto-open are on by default on macOS and Linux; the session-start split is Windows only.

## 0.12.0 – 0.12.5 (2026-10-01)

- The panel gets section bars, a copy button, mouse support and display-width-safe text (CJK and emoji).
- Fixes: the panel is sized from the real terminal, a resumed conversation is shown at once, a fresh session starts empty, and the Improve section is never cut off.

## 0.10.0 – 0.11.1 (2026-10-01)

- The panel shows **this thread only**, analysed by Claude, as a card for the selected prompt plus a compact status list. The statusline is gone.
- Background Claude jobs no longer open a terminal window on Windows.

## 0.8.0 (2026-09-30)

- Pick a prompt in the panel, enhance it, read it in full and copy it to the clipboard.
- Web discovery of better tools, verified locally before display.
- `--help` and unknown options never act.

## 0.1.0 – 0.7.0 (2026-09-29)

- First release: a statusline prompt coach for Claude Code.
- `/coach review` learns your repeated mistakes and requests from your history through your Claude subscription.
- A live panel for the current thread, an advisor for skills, plugins, tips and workflow per task, and an update hook.
