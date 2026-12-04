"""turns.py - what each turn of a session did, read from its transcript: the prompt you typed, the files it edited, the commands it
ran after its last edit, Claude's last answer, and whether the turn has ended.

The transcript (~/.claude/projects/*/<session>.jsonl) is not a public format: anything unexpected is skipped, so a change makes these
features go quiet rather than break. Facts are cached per session in turns-<session>.json (coach.SWEPT), keyed by the transcript's
size and modification time, so it is read once per change; turns.cached() never reads the transcript at all. The cache and facts()
hold prompts, answers and commands redacted (coach.redact), and the file is yours only; edited paths stay whole to find the project.
"""
import glob, json, os, re

import coach, stackinfo, verdict

SHAPE = 3      # the cache's turn fields: 2 adds runs, after_err, shell_edits, shell_edit_at, failed_edits, compact and compact_at;
               # 3 adds verdicts, branches and tools (the brief's evidence)
EDITS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
# the other tool calls a turn keeps (brief.TOOLS reads them): a worktree, a pull request's creation or merge; not Read, Grep and the rest
KEPT_TOOLS = re.compile(r"worktree|pull_?request|create_?pr\b|merge_?pr\b", re.I)
SHELLS = ("shell", "bash", "sh", "zsh", "powershell", "pwsh")


def _paths(session):
    return sorted(glob.glob(os.path.join(coach.CONFIG, "projects", "*", session + ".jsonl")))


def commands(block):
    """The shell a tool_use block ran: a string `command` (Bash, PowerShell), shell `code` (context-mode's ctx_execute), or a
    `commands` list of strings or {"command": ...}."""
    inp = block.get("input")
    if not isinstance(inp, dict): return []
    out = []
    if isinstance(inp.get("command"), str): out.append(inp["command"])
    if isinstance(inp.get("code"), str) and str(inp.get("language", "")).lower() in SHELLS: out.append(inp["code"])
    for c in inp.get("commands") if isinstance(inp.get("commands"), list) else []:
        c = c.get("command") if isinstance(c, dict) else c
        if isinstance(c, str): out.append(c)
    return [c.strip() for c in out if c.strip()]


def _edit(block):
    if block.get("name") not in EDITS or not isinstance(block.get("input"), dict): return None
    fp = block["input"].get("file_path") or block["input"].get("notebook_path")
    return fp if isinstance(fp, str) and fp else None


DECLINED = re.compile(r"doesn't want to proceed|tool use was rejected|\[Request interrupted", re.I)


def _text(content):
    if isinstance(content, str): return content
    return " ".join(x.get("text") or "" for x in content if isinstance(x, dict)) if isinstance(content, list) else ""


def _results(r):
    """A user record's tool results: [(tool_use_id, is_error or None, its test runners' verdict or None)], None too for a call you
    declined or interrupted (it never ran, so it did not fail), and the files a shell command changed (bashEditDiff). The output
    itself is read here and never kept: only verdict.of's "passed" or "failed" is."""
    out, changed = [], []
    msg = r.get("message")
    for b in (msg.get("content") if isinstance(msg, dict) and isinstance(msg.get("content"), list) else []):
        if isinstance(b, dict) and b.get("type") == "tool_result" and isinstance(b.get("tool_use_id"), str):
            e = b.get("is_error")
            text = _text(b.get("content"))
            if e is True and DECLINED.search(text[:500]): e = None
            out.append((b["tool_use_id"], e if isinstance(e, bool) else None, verdict.of(text)))
    tur = r.get("toolUseResult")
    diff = tur.get("bashEditDiff") if isinstance(tur, dict) else None
    if isinstance(diff, dict) and isinstance(diff.get("changedFiles"), list):
        changed = [f for f in diff["changedFiles"] if isinstance(f, str) and f]
    return out, changed


def read(session):
    """One dict per prompt you typed, oldest first: {"prompt", "ts", "edits", "after_edit", "after_err", "runs", "shell_edits",
    "shell_edit_at", "failed_edits", "answer", "complete", "compact", "compact_at", "verdicts", "branches", "tools"}.
    - edits: files the edit tools were asked to change; failed_edits: those of them whose every edit failed.
    - after_edit: the commands run after the turn's last edit tool call (every command when it edited nothing), after_err their
      failures. The done check reads these.
    - runs: every command of the turn, in order, as [command, failed]: the tool result's is_error, None until a result says or when
      you declined the call. A result is matched to its call by id, even when it lands after your next prompt.
    - shell_edits: files shell commands changed; shell_edit_at: the index in runs of the last such command, else None.
    - complete: its last assistant record ended the turn (stop_reason end_turn) or a turn_duration record followed.
    - compact: a compaction came before this prompt and after the one before it; compact_at: the index in runs where a compaction
      came during the turn, else None.
    - verdicts: one per run, what its output's test runner summaries said ("passed", "failed", verdict.of), else None.
    - branches: one per run, the git branch Claude Code recorded when Claude asked for it (gitBranch), else None.
    - tools: the turn's other tool calls that make a worktree or a pull request, in order, as [name, failed] (EnterWorktree, an MCP
      server's create_pull_request); Read, Grep and the rest are not kept.
    Never raises."""
    out, calls, compacted = [], {}, False
    for p in _paths(session):
        try: f = open(p, encoding="utf-8")
        except OSError: continue
        with f:
            for line in f:
                try:
                    r = json.loads(line)
                    if not isinstance(r, dict) or r.get("isSidechain"): continue
                    if r.get("type") == "system" and r.get("subtype") == "compact_boundary":
                        compacted = True
                        if out and out[-1]["compact_at"] is None: out[-1]["compact_at"] = len(out[-1]["runs"])
                        continue
                    text = coach.typed_text(r)
                    if text is not None:
                        if text:
                            out.append({"prompt": text, "ts": str(r.get("timestamp") or ""), "edits": [], "after_edit": [], "after_err": [],
                                        "runs": [], "shell_edits": [], "shell_edit_at": None, "failed_edits": [], "answer": "",
                                        "complete": False, "compact": compacted, "compact_at": None, "verdicts": [], "branches": [],
                                        "tools": [], "_edit_ok": {}})
                            compacted = False
                        continue
                    if not out: continue
                    t = out[-1]
                    if r.get("type") == "system" and r.get("subtype") == "turn_duration": t["complete"] = True; continue
                    if r.get("type") == "user":
                        res, changed = _results(r)
                        for cid, err, said in res:
                            for kind, owner, x in calls.get(cid, ()):
                                if kind == "run":
                                    x[1] = err
                                    i = next((i for i, ref in enumerate(owner["runs"]) if ref is x), None)
                                    if i is not None and i < len(owner["verdicts"]): owner["verdicts"][i] = said
                                elif kind == "tool": x[1] = err
                                elif kind == "edit" and err is not None: owner["_edit_ok"][x] = owner["_edit_ok"].get(x, False) or not err
                                if kind == "run" and changed:
                                    for fp in changed:
                                        if fp not in owner["shell_edits"]: owner["shell_edits"].append(fp)
                                    owner["shell_edit_at"] = max(i for i, ref in enumerate(owner["runs"]) if ref is x)
                        continue
                    if r.get("type") != "assistant" or not isinstance(r.get("message"), dict): continue
                    for b in r["message"].get("content") or []:
                        if not isinstance(b, dict): continue
                        if b.get("type") == "text" and (b.get("text") or "").strip(): t["answer"] = b["text"].strip()
                        if b.get("type") != "tool_use": continue
                        cid = b.get("id") if isinstance(b.get("id"), str) else None
                        fp = _edit(b)
                        if fp:
                            if fp not in t["edits"]: t["edits"].append(fp)
                            t["after_edit"] = []; t["after_err"] = []
                            if cid: calls.setdefault(cid, []).append(("edit", t, fp))
                        cs = commands(b)
                        for c in cs:
                            ref = [c, None]
                            t["runs"].append(ref); t["after_edit"].append(c); t["after_err"].append(ref)
                            t["verdicts"].append(None)
                            t["branches"].append(r["gitBranch"] if isinstance(r.get("gitBranch"), str) and r["gitBranch"] else None)
                            if cid: calls.setdefault(cid, []).append(("run", t, ref))
                        if not fp and not cs and isinstance(b.get("name"), str) and KEPT_TOOLS.search(b["name"]):
                            ref = [b["name"], None]
                            t["tools"].append(ref)
                            if cid: calls.setdefault(cid, []).append(("tool", t, ref))
                    t["complete"] = r["message"].get("stop_reason") == "end_turn"
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue
    for t in out:      # after_err held the runs' own [command, failed] lists, so a result arriving later reached both
        t["after_err"] = [ref[1] for ref in t["after_err"]]
        ok = t.pop("_edit_ok")
        t["failed_edits"] = [f for f in t["edits"] if ok.get(f) is False]
    return out


def _cache(session):
    return os.path.join(coach.STATE, f"turns-{session}.json")


def edited(ts):
    """Every path the turns edited, first edit first."""
    files = []
    for t in ts:
        for f in t["edits"]:
            if f not in files: files.append(f)
    return files


def redacted(t):
    """A turn with its prompt, answer and commands redacted; its edited paths as they are."""
    return dict(t, prompt=coach.redact(t["prompt"]), answer=coach.redact(t["answer"]), after_edit=[coach.redact(c) for c in t["after_edit"]],
                runs=[[coach.redact(c), e] for c, e in t.get("runs") or []],
                branches=[coach.redact(b) if isinstance(b, str) else None for b in t.get("branches") or []])


def facts(session):
    """{"turns", "files"} of a session, redacted, from the cache while the transcript is unchanged. files: every edited path, in order."""
    try: key = [[p, os.path.getsize(p), os.stat(p).st_mtime_ns] for p in _paths(session)]
    except OSError: key = None
    c = cached(session, with_key=True)
    if c and key is not None and c.get("key") == key: return {"turns": c["turns"], "files": c["files"]}
    ts = [redacted(t) for t in read(session)]
    out = {"turns": ts, "files": edited(ts)}
    try: coach.write_json(_cache(session), dict(out, key=key, redacted=True, shape=SHAPE), stamp=False)
    except OSError: pass
    return out


def cached(session, with_key=False):
    """The cached {"turns", "files"} as they are (possibly stale), else None. Never reads the transcript."""
    try:
        with open(_cache(session), encoding="utf-8") as f: c = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(c, dict) or not isinstance(c.get("turns"), list) or not isinstance(c.get("files"), list): return None
    if c.get("redacted") is not True: return None                # written before 0.20: raw text, read the transcript again
    if c.get("shape") != SHAPE: return None                      # written before the brief's facts (0.22): read it again
    return c if with_key else {"turns": c["turns"], "files": c["files"]}


def project(f, folder):
    """The project the thread works in: the one holding most of its edited files, else the nearest marked folder at or above the
    session folder (below home), else None."""
    return stackinfo.root_of((f or {}).get("files") or []) or (stackinfo.root_of([os.path.join(folder, "_")], scratch=True) if folder else None)


# --- the done check: a turn that edited files and said it is done, with no test, build or run after its last edit ----------------
CLAIMS = re.compile(r"\b(done|fixed|implemented|finished|resolved|all set|works now|working now|should (?:now )?work(?: now)?)(?![-\w])", re.I)
# "not all tests are done", "nothing is done yet", "when you're done": no claim
NEGATED = re.compile(r"(?:(?:\bnot|n't|\bnever|\bno|\bnothing)\s+(?:\w+\s+){0,3}|\b(?:when|once|after|if)\s+(?:you're|you are|you)\s+)$", re.I)
PM = r"(?:npm|pnpm|yarn|bun)"
RUNS = re.compile(r"^(?:" + PM + r"(?:\s+--?\S+(?:\s+(?!(?:run|test)\b)[^-\s]\S*)?)*\s+(?:run\s+)?\S*(?:test|build|check|typecheck|tsc|start|dev|lint)\S*"
                  r"|npx\s+\S+|bunx\s+\S+|(?:pytest|tox|nox|mypy|tsc|jest|vitest|playwright|make|gradlew?|mvn|rspec|phpunit)\b"
                  r"|(?:python\d*(?:\.\d+)?|py)\s+(?:-[mc]\b|-(?:\s|$)|\S+\.py\b)|node\s+\S+|deno\s+(?:test|run)\b"
                  r"|go\s+(?:test|build|run|vet)\b|cargo\s+(?:test|build|run|check)\b|dotnet\s+(?:test|build|run)\b"
                  r"|(?:swift|flutter|dart)\s+test\b|claude\s+plugin\s+test\b|(?:ba|z)?sh\s+\S+\.sh\b|\./\S+)", re.I)
PREFIX = re.compile(r"^(?:\w+=\S*\s+|time\s+|sudo\s+|env\s+)+")
# a runner's runner: what follows is the command that ran ("uv run pytest", "pnpm exec vitest", "bundle exec rspec")
WRAPPER = re.compile(r"^(?:(?:uv|poetry|pipenv|pdm|hatch|rye)\s+run|bundle\s+exec|" + PM + r"\s+(?:exec|dlx|x))\s+", re.I)
DOCS = (".md", ".mdx", ".txt", ".rst")


def claims(answer):
    """Whether an answer says the work is done or fixed (English only; "isn't fixed" and "not done yet" do not)."""
    return any(not NEGATED.search(answer[max(0, m.start() - 48):m.start()]) for m in CLAIMS.finditer(answer or ""))


def ran(command, check=None):
    """Whether a shell command ran a test, a build or the work itself: a known runner at the start of any of its steps, or the
    project's own check anywhere in it."""
    if check and check in command: return True
    return any(RUNS.match(WRAPPER.sub("", PREFIX.sub("", seg.strip()))) for seg in re.split(r"&&|\|\||[;|\n]", command))


def _counts(path):
    """An edit that makes "edited files": not a doc, not under Claude's config, the temp folder or a scratchpad."""
    if path.lower().endswith(DOCS): return False
    f = os.path.realpath(path)
    return not any(f == s or f.startswith(s.rstrip(os.sep) + os.sep) for s in (os.path.realpath(r) for r in stackinfo._scratch_roots() if r))


def proof_text(cmd):
    return f"Prove it works: run `{cmd}` and show me the output." if cmd else \
        "Prove it works: show me the command output that proves it [ASK: how to check]."


def proof(session, folder=None, answer=None, aborted=False):
    """{"key", "text", "check", "prompt"} when the session's last turn edited files, ended claiming it is done, and ran no test, build or run
    command after its last edit; else None. answer/aborted come from the turn.complete event, which can land before the transcript's
    final record: given, they decide the claim and the end, and the transcript only the edits and commands. Never raises."""
    try:
        f = facts(session)
        if not f["turns"] or aborted: return None
        t = f["turns"][-1]
        said, ended = (answer, True) if answer is not None else (t["answer"], t["complete"])
        if not ended or not any(_counts(p) for p in t["edits"]) or not claims(said): return None
        cmd = stackinfo.check(project(f, folder))
        if any(ran(c, cmd) for c in t["after_edit"]): return None
        return {"key": t["ts"] or str(len(f["turns"])), "text": proof_text(cmd), "check": cmd, "prompt": t["prompt"]}
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None
