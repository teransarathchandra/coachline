"""turns.py - what each turn of a session did, read from its transcript: the prompt you typed, the files it edited, the commands it
ran after its last edit, Claude's last answer, and whether the turn has ended.

The transcript (~/.claude/projects/*/<session>.jsonl) is not a public format: anything unexpected is skipped, so a change makes these
features go quiet rather than break. Facts are cached per session in turns-<session>.json (coach.SWEPT), keyed by the transcript's
size and modification time, so it is read once per change; turns.cached() never reads the transcript at all.
"""
import glob, json, os

import coach, stackinfo

EDITS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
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


def read(session):
    """One dict per prompt you typed, oldest first: {"prompt", "ts", "edits", "after_edit", "answer", "complete"}. after_edit: the
    commands run after the turn's last edit (every command when it edited nothing). complete: its last assistant record ended the
    turn (stop_reason end_turn) or a turn_duration record followed. Never raises."""
    out = []
    for p in _paths(session):
        try: f = open(p, encoding="utf-8")
        except OSError: continue
        with f:
            for line in f:
                try:
                    r = json.loads(line)
                    if not isinstance(r, dict) or r.get("isSidechain"): continue
                    text = coach.typed_text(r)
                    if text is not None:
                        if text: out.append({"prompt": text, "ts": str(r.get("timestamp") or ""), "edits": [], "after_edit": [],
                                             "answer": "", "complete": False})
                        continue
                    if not out: continue
                    t = out[-1]
                    if r.get("type") == "system" and r.get("subtype") == "turn_duration": t["complete"] = True; continue
                    if r.get("type") != "assistant" or not isinstance(r.get("message"), dict): continue
                    for b in r["message"].get("content") or []:
                        if not isinstance(b, dict): continue
                        if b.get("type") == "text" and (b.get("text") or "").strip(): t["answer"] = b["text"].strip()
                        if b.get("type") != "tool_use": continue
                        fp = _edit(b)
                        if fp:
                            if fp not in t["edits"]: t["edits"].append(fp)
                            t["after_edit"] = []
                        t["after_edit"] += commands(b)
                    t["complete"] = r["message"].get("stop_reason") == "end_turn"
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue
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


def facts(session):
    """{"turns", "files"} of a session, from the cache while the transcript is unchanged. files: every edited path, in order."""
    try: key = [[p, os.path.getsize(p), os.stat(p).st_mtime_ns] for p in _paths(session)]
    except OSError: key = None
    c = cached(session, with_key=True)
    if c and key is not None and c.get("key") == key: return {"turns": c["turns"], "files": c["files"]}
    ts = read(session)
    out = {"turns": ts, "files": edited(ts)}
    try:
        os.makedirs(coach.STATE, exist_ok=True)
        tmp = _cache(session) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f: json.dump(dict(out, key=key), f)
        os.replace(tmp, _cache(session))
    except OSError:
        pass
    return out


def cached(session, with_key=False):
    """The cached {"turns", "files"} as they are (possibly stale), else None. Never reads the transcript."""
    try:
        with open(_cache(session), encoding="utf-8") as f: c = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(c, dict) or not isinstance(c.get("turns"), list) or not isinstance(c.get("files"), list): return None
    return c if with_key else {"turns": c["turns"], "files": c["files"]}


def project(f, folder):
    """The project the thread works in: the one holding most of its edited files, else the nearest marked folder at or above the
    session folder (below home), else None."""
    return stackinfo.root_of((f or {}).get("files") or []) or (stackinfo.root_of([os.path.join(folder, "_")], scratch=True) if folder else None)
