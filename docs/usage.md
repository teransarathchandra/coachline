# Usage

Keep the panel open next to Claude Code and send prompts as usual. It follows the conversation you are in: a new session (or `/clear`) starts empty, and a resumed one shows its prompts at once. A spinner in the header turns while Claude works.

Each prompt gets a card: each part in a rounded box of its own colour, in the Claude Code pane and in the standalone panel alike.

| Part | Colour | What it is |
|---|---|---|
| Your prompt | white | What you sent, with secrets redacted |
| Improve | blue | What the prompt leaves out, and skills of yours that fit the task |
| Enhanced prompt | cyan | A rewrite you can copy, with checked links from web research added as References |
| Worth a look | magenta | Tools, docs and reference sites found on the web for a new task |

**Use** puts the enhanced prompt in your prompt box, its `[ASK: …]` gaps in bold: fill them and press Enter yourself; nothing is sent for you. A draft already in the box is replaced only when you press Use a second time. Where there is no prompt box to fill (the desktop app, an editor), Use copies it instead. The standalone panel (Windows Terminal, `/coach watch`) runs apart from Claude Code and only copies.

While you type, the line under the prompt box ends with how concrete your draft is (`▰▰▱▱▱`) and the one thing it lacks most, such as `name a file, function, error or number`. It appears after a short pause, only in the terminal, and is worked out on your machine: the draft is never sent.

When you stop Claude mid-turn, or your next prompt says the last answer missed ("no, …", "I meant", "that's not what I asked", "you didn't understand", "still not working", "that didn't work", "wrong file"), coachline notes it on your machine. Once there are a few, the patterns open with a line such as *Vague prompts led to rework 4 of 9 times in 14 days; concrete ones 1 of 12*.

With `/coach hold on`, a prompt that the hint under the box calls vague stops at Enter: the reason shows, your text goes back in the box, and Enter again within 30 seconds sends it as is. It only holds when that hint is already there for exactly your text, so Enter is never slowed.

With `/coach hold rewrite`, every prompt stops at Enter instead: your text goes back in the box and Claude (your subscription, the prompt redacted) writes a better version, which replaces it in the box with its `[ASK: …]` gaps in bold, and the panel shows it as **Not sent yet**. The next Enter sends whatever the box holds: the better prompt, your edit of it, or your own if you press Enter before it arrives. If you type in the box meanwhile, your text stays and the better prompt waits in the panel. Short replies (under 3 words), slash commands, `!` and `#` lines, prompts with an image, prompts from plugins or schedules, and prompts sent while Claude is working go straight through. It works with Claude analysis (`/coach panel-ai`) on or off: turning it on is your yes to Claude seeing each prompt. In a project listed in `llm-off.txt`, which never goes to Claude, it holds vague prompts only, as `/coach hold on` does. The terminal only: the desktop app and the editors send as usual.

A prompt of 12 words or more is saved to your **Library** when its turn ends normally and your next two prompts don't correct it (or a day passes without a correction). Your edit is what's saved, so a prompt sent through **Use** with its `[ASK]` gaps filled is saved filled. When you type something close to a saved prompt, the hint under the box adds `↻ similar prompt worked before`. **Library** in the Claude Code pane lists this project's saved prompts with **Use** and **Forget**. Prompts saved in another project are offered too when it shares a framework with this one, unless that project is in `llm-off.txt`. In a folder that is no project (your home folder, or one with no git and no manifest), the Library lists and matches every project's saved prompts.

**Hand off** in the Claude Code pane (or `/coach handoff`) writes a next-session prompt of this thread: the goal, the decisions and why, what is still open, the files touched, and the next step, in about 250 words. Claude writes it (your subscription, the thread redacted, the `research` model); in a project in `llm-off.txt` it is a local skeleton of your prompts and the files, and nothing is sent. It is saved and copied. A new session in the same folder then shows **Continue from <date>: <goal>** cards for that folder's handoffs from the last 3 days (up to 3), and **Use** puts one in the prompt box. When there is exactly one, under a day old, it is also the dim suggestion in the empty prompt box: Tab takes it. When your last session in a folder had 5 or more prompts and no handoff, a new session there offers **Make a handoff of your last session**. A resumed session shows none of this. Handoffs are kept 30 days in `~/.claude/coach/handoffs.jsonl`.

**Prove it.** coachline finds the command that proves work is done in the project this thread works in: the project holding most of the files it edited, else the session folder's. It takes the project's test command, else its typecheck, else its build (a `Makefile` target, `package.json` scripts with your package manager, pytest or unittest, mypy, `go test`, `cargo test`). It never runs it. While you type a prompt that doesn't say how to check its work, the line under the prompt box ends with `· check: npm test`. **Add the check** in the pane puts "Done when `npm test` passes: show me its output." after your draft; with no command found, it asks with an `[ASK: how to check]` gap. With hold rewrite on, the better prompt carries the check too.

**The done check** speaks only when a turn edited files (not notes, docs or scratch files), ended by saying it is done or fixed, and ran no test, build or run command after its last edit. That prompt's card then says **Edited files and said done, but ran no check after**. **Ask for proof** puts "Prove it works: run `npm test` and show me the output." in the prompt box, and in the terminal it is also the dim suggestion in the empty box (Tab takes it), once per turn. The standalone panel shows the same line and `v` copies it. Nothing is held or sent. What each turn edited and ran is read from its transcript on your machine and cached in `~/.claude/coach/turns-<session>.json`.

**Receipts.** Each prompt's card says what its turn did, read from the transcript on your machine: *Receipt · edited 4 files · 3 checks, 1 failed, the last passed · committed*. A check is a test, typecheck, lint or build command (`pytest`, `npm test`, `tsc`, `go test`, `make`…), not a script or a one-liner; *passed* shows only when every result said so, and a check whose result the transcript doesn't record (such as a command run through another plugin's tool) is counted without one. Two things get a section of their own, each with **Ask about it**, which puts a follow-up in the prompt box (never sends; in the terminal it is also the empty box's Tab suggestion when the done check has none; the standalone panel copies it with `v`):

- **Said done, but its last check failed**: the turn edited files, said it was done or fixed, and the last check it ran after its last edit failed. It counts as an unproven turn in *Wasted turns*.
- **Went against a rule you set**: the turn ran `git push` or `git commit` though your prompt said not to. The rule is read only from a plain sentence of yours that starts with *don't*, *do not* or *never* and forbids pushing or committing in general (`Don't push.`, `Never commit or push changes to the remote.`, the last item of `Never modify X, or push changes.`), never from a conditional one (*yet*, *unless*, *until*, *without*, *before*, *but*, *if*, a question), a narrower one (`don't push to main`, `never commit secrets`), one joined by a bare comma (`Don't amend, commit.` asks for the commit), a sentence over 400 characters, quoted text or code. A later sentence that names it otherwise (`Never push. Okay, push it now.`) ends it. Commands are read as the shell runs them: quoted text, heredocs and `echo` never count, and a failure counts as a step's own only when the command has one step. A rule from an earlier prompt carries on only when it says *never*, *from now on* or *throughout*, ends at a compaction, and ends when you ask for the push or commit yourself. The section quotes your sentence. A missed rule costs less than a false accusation, so coachline stays quiet when unsure.

**Your asks.** coachline reads the things you ask for that a session can show, and holds each against what the session did, on your machine and with no model call. Under the receipt, the card lists them as *Your asks · 2 of 3 seen · 1 kept*:

```
✓ create a branch: `git checkout -b feature/x`
· open a pull request: not seen
✓ don't merge the pull request: kept
```

- **What it reads**: create (or work on) a new branch, work in a worktree, commit, push, open a pull request, merge it, run the tests (or *make sure the tests pass*), update a named file (`update the CHANGELOG`, `fix README.md`); and the don'ts: don't merge, no worktree, never commit or push to main, and the push and commit rules above. A don't carries to the next clause only across *or* (`Don't create a worktree or merge the PR.`); after it, a clause joined otherwise is read neither way (`Don't commit to main, use a worktree.` sets only the don't). *Don't worry*, *no problem* and the like forbid nothing, and *don't forget to push* asks for the push. Conditional or hedged asks (*if*, *once*, *after*, *before*, *unless*, *maybe*, *without approval*), questions that are not polite requests (*did you push?*; *can you push it?* is an ask), quoted text and code set none. Anything else you asked is left to you.
- **What counts**: a command or tool that did it and did not fail (`git checkout -b`, a push to a new branch, `git push`, `gh pr create`, `gh pr merge`, `gh api …/pulls`, `git worktree add`, `EnterWorktree`, an MCP server's create or merge pull request); `--help` and dry runs do not count. The tests: their last run, with its result when a runner's exit status or summary gives one; any other check (`make check`, `npm run build`) says only that they may have run. A file: edited by an edit tool, or written by a shell command (a redirect, `tee`, `sed -i`, `cp` or `mv` onto it); a file a command only names (`cat README.md`) is *only named*. A commit is on main when the transcript's git branch at that moment, or a `git checkout` earlier in the same command, says so; after a `cd` or `git -C` the branch is unknown and nothing is said. A local `git merge` never breaks *don't merge*.
- **The statuses**: ✓ done or kept; ✗ failed or broken (with the command); ? the tests ran with no result, or a file only named; · not seen. *Not seen* means not in this session's record: done by you, in another session, or through a tool coachline can't read, it would not show.
- An ask holds for every later turn of the session, until a later prompt asks the same thing again either way. Asking for a pull request also asks for its push and commit.

**Said done, but not all you asked is seen** speaks when a turn ends saying it is done and asks of yours are not seen; **Ask about it** puts "You said it's done, but this session doesn't show you open a pull request. Do it now, or tell me why not." in the box. Each ask is reported once. It never speaks when the answer's last paragraph asks you something, and for a long prompt (over 60 words) only once another of its asks is seen, so a brief worked in stages is not flagged at its first stage. **Went against a rule you set** also covers `gh pr merge` against *don't merge*, a worktree against *no worktree*, and a commit or push to main against *never commit to main*.

**Pass or fail from the output.** When a check's exit status can't speak for it (`pytest | tail -3` exits with tail's status), its result comes from the test runner's own summary in the output: unittest, pytest, bun and `claude plugin test`, jest, vitest, mocha, go test, cargo test and rspec. Only the summary is read, and only *passed* or *failed* is kept. Typecheck and lint errors are never read.

`/coach receipt` prints the whole session's receipt, for a long run you didn't watch. `/coach brief` prints the session's asks as a markdown table, ready to paste into a pull request. `/coach doctor` counts the last 14 days' receipts, and how many hold rewrites were written and sent.

**Wasted turns.** coachline counts four kinds of wasted turn: a turn you interrupted, a follow-up saying the last answer missed, a turn the done check flagged (once per turn), and a new session whose first prompt (8 words or more) explains again a task from another session in the same folder in the 7 days before. A session started from a Continue card, or with a saved Library prompt, is not counted. The Claude Code pane ends with a dim line such as *this week: 3 wasted turns (−40%)*: the last 7 days, and the change from the 7 days before as a rate per prompt. The change shows once coachline has two weeks of these counts. `/coach stats` prints the last 8 weeks. Everything is counted on your machine and nothing is sent.

Claude analyses a prompt only when it lacks something: a complaint ("still not working", "broken again"), a vague prompt (soft words, nothing to point at), or a risky change with no limits. Commands, replies such as "ok go ahead", a paste with no instruction, and clear prompts are skipped; their card says why (`skipped: clear`), shows the meter and keeps **Analyse**. `/coach doctor` shows, for the last 14 days, how many prompts were analysed, how many of those you used or copied, and how many skipped ones were followed by a correction.

Below the card: one line of patterns from your past chats (`i` opens it) and the list of prompts in this thread.

## Keys

These keys work in the standalone panel (`/coach watch`, the Windows Terminal split). The Claude Code pane uses its buttons.

| Key | Action |
| --- | --- |
| `↑` `↓` (or `j` `k`) | Choose a prompt |
| `g` / `G` | Oldest / newest prompt |
| `PgUp` `PgDn` | Scroll a long card |
| `Enter` | Open the prompt full width (`Esc` to close) |
| `c` | Copy the enhanced prompt |
| `e` | Ask Claude to analyse the selected prompt now |
| `i` | Show or hide patterns from your past chats |
| `l` | Open or close the Library of saved prompts: `↑` `↓` choose, `c` copies one, `x` forgets it (the standalone panel copies; it cannot reach the prompt box) |
| `s` | Install the skill Claude drafted for a repeated request (never overwrites) |
| `x` | Hide a web suggestion for good (asks which one when there are several) |
| `a` | Mark a web suggestion as one you already use, so it is not suggested again |
| `r` | Look on the web again for the selected prompt (ignores the cache and a usage-limit pause) |
| `m` | Mouse on or off (off lets you select text with the mouse) |
| `q` | Quit |

With the mouse on, the wheel scrolls and a click selects a prompt or presses a button such as `c Copy`.

## Status marks

| Mark | Meaning |
| --- | --- |
| ✓ | Analysed by Claude |
| … | Being analysed or queued |
| ! | Can be improved (local hint) |
| × | Analysis failed: press `e` to retry |
| – | Project opted out of Claude |
| · | Nothing to add |

## Commands

| Command | What it does |
| --- | --- |
| `/coach` | Enhance your last prompt and copy it to the clipboard |
| `/coach help` | List every command (also `/coach ?`, or any option coachline doesn't know); typing `/coach ` shows the main ones as a hint |
| `/coach watch` | Print the command that opens the panel in any terminal |
| `/coach review` | Analyse your whole history for repeated requests and mistakes (shows a plan first and sends nothing until you agree) |
| `/coach discover` | Research the web now for your last prompt (ignores the cache and any pause) |
| `/coach panel-ai on\|off` | Turn Claude analysis on or off (on by default) |
| `/coach research on\|off` | Web research once per new task (on by default) |
| `/coach model fast\|research haiku\|sonnet\|opus` | The model for each pass (defaults: fast haiku, research sonnet) |
| `/coach auto-open on\|off` | Open the panel by itself at session start (on by default on macOS and Linux) |
| `/coach setup` | Show the current settings |
| `/coach hold on\|off` | Hold a clearly vague prompt at Enter; press Enter again within 30 s to send it as is (off by default) |
| `/coach hold rewrite` | Hold every prompt at Enter and put Claude's better version in the box; the next Enter sends what the box holds |
| `/coach handoff` | Write a next-session prompt of this folder's newest session, save it for the next session here, and copy it |
| `/coach brief` | What you asked for in this folder's newest session that a session can show, and what it shows, as markdown (local, nothing sent) |
| `/coach receipt` | What each turn of this folder's newest session edited, checked, committed and pushed, and what went against your rules (local, nothing is sent) |
| `/coach level beginner\|pro\|auto` | Hint wording: beginners also get why (auto: beginner until 50 prompts in your history) |
| `/coach forget library` | Delete your saved prompts (asks first) |
| `/coach forget outcomes` | Delete the local record of interrupted, corrected and unproven turns |
| `/coach hints on\|off` | The hint under the prompt box as you type (on by default; worked out locally, nothing is sent) |
| `/coach motion on\|off` | The panel's animations (on by default; off by itself with `NO_COLOR`, over SSH or in a slow terminal) |
| `/coach stats` | Wasted turns per week for the last 8 weeks: prompts, interrupted, corrected, unproven, re-explained and the rate |
| `/coach doctor` | Check that your history, Python and the `claude` CLI work, and how much data coachline keeps |
| `/coach forget all` | Delete everything coachline keeps, except your settings and `llm-off.txt` (asks first) |

## Colour

`NO_COLOR` turns colour off. On Windows, set it in your user environment: the panel ignores the `NO_COLOR` that Claude Code sets for its own commands.
