"""handoff.py - a next-session prompt written from a thread, so the next session starts where this one stopped.

Claude writes it (your own `claude -p`, the "research" model) from the thread's prompts and Claude's last answer of each turn, redacted;
a project in llm-off.txt gets a local skeleton instead. Each handoff is one line of handoffs.jsonl (kept coach.HANDOFF_DAYS): when,
the session, the folder it was made in, the project it worked in, its goal and its text, redacted.
"""
import glob, json, os, re, time, uuid

import coach, stackinfo

LAST_PROMPTS = 40          # the newest prompts sent to Claude
ANSWER_CHARS = 600         # each answer cut to this
MAX_CHARS = 30000          # everything sent, instructions included
EDITS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
GOAL = re.compile(r"^[\s*#>_-]*goal[\s*_]*:[\s*_]*(.+)$", re.I | re.M)

ASK = """Write a handoff: the prompt that starts the next Claude Code session on this work, so nothing needs re-explaining.
Use only what the thread below shows was done and decided; add no new advice. 250 words or fewer, plain text, exactly these
sections in this order, each starting its own line:
Goal: one line, what this work is for
Decisions: what was settled and why
Open items: what is unfinished or broken
Files touched: the files that changed
Next step: the first thing to do in the next session

The thread (your prompts and Claude's answers, oldest first):
"""


def thread(session):
    """{"prompts", "answers", "files"} of a session: from its transcript (answers[i] is Claude's last text of prompt i's turn), else
    the session's prompts in history.jsonl with no answers or files."""
    prompts, answers, files = [], [], []
    for p in glob.glob(os.path.join(coach.CONFIG, "projects", "*", session + ".jsonl")):
        try: f = open(p, encoding="utf-8")
        except OSError: continue
        with f:
            for line in f:
                try:
                    r = json.loads(line)
                    if r.get("isSidechain"): continue
                    text = coach.typed_text(r)
                    if text is not None:
                        if text: prompts.append(text); answers.append("")
                        continue
                    if r.get("type") != "assistant" or not prompts: continue
                    for b in r["message"]["content"]:
                        if not isinstance(b, dict): continue
                        if b.get("type") == "text" and (b.get("text") or "").strip(): answers[-1] = b["text"].strip()
                        if b.get("type") == "tool_use" and b.get("name") in EDITS:
                            fp = (b.get("input") or {}).get("file_path") or (b.get("input") or {}).get("notebook_path")
                            if isinstance(fp, str) and fp and fp not in files: files.append(fp)
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue
    if not prompts:
        prompts = [r[2] for r in coach.load_full(coach.HIST) if r[3] == session and r[2].strip()[:1] not in ("/", "!", "#")]
        answers = [""] * len(prompts)
    return {"prompts": prompts, "answers": answers, "files": files}


def _ask_text(t):
    """The instructions and the redacted thread, newest turns kept, within MAX_CHARS."""
    turns = []
    for p, a in list(zip(t["prompts"], t["answers"]))[-LAST_PROMPTS:]:
        turns.append("You: " + coach.redact(p) + ("\nClaude: " + coach.redact(a)[:ANSWER_CHARS] if a else ""))
    tail = ("\n\nFiles edited: " + ", ".join(coach.redact(f) for f in t["files"][-30:])) if t["files"] else ""
    room, kept = MAX_CHARS - len(ASK) - len(tail), []
    for turn in reversed(turns):
        if len(turn) + 2 > room: break
        kept.insert(0, turn); room -= len(turn) + 2
    if not kept and turns: kept = [turns[-1][:max(room - 2, 0)]]
    return ASK + "\n\n".join(kept) + tail


def _skeleton(t):
    """The local handoff for a project that never reaches Claude: your prompts' gist and the files, no Claude."""
    first = " ".join(coach.redact(t["prompts"][0]).split())[:120]
    done = "\n".join("- " + " ".join(coach.redact(p).split())[:160] for p in t["prompts"][-8:])
    files = ", ".join(t["files"]) or "none recorded"
    return (f"Goal: {first}\nDecisions:\n{done}\nOpen items: [ASK: what is still open]\nFiles touched: {coach.redact(files)}\n"
            "Next step: [ASK: what is next]")


def _private(folder, files):
    """Whether any of it is in llm-off.txt: the folder it started in, or any file it edited (as written and resolved) or its project."""
    where = [folder]
    for f in files: where += [f, os.path.realpath(f), stackinfo.root_of([f]) or ""]
    return any(w and coach.llm_off(w) for w in where)


def make(session, folder, now=None):
    """Write, save and return a handoff of this session. Raises RuntimeError (nothing saved) when there is nothing to hand off,
    Claude fails, or its answer has no Goal line."""
    t = thread(session)
    if not t["prompts"]: raise RuntimeError("nothing to hand off in this session yet")
    project = stackinfo.root_of(t["files"])
    local = _private(folder, t["files"])
    if local: text = _skeleton(t)
    else:
        text = coach.clean(coach.ask_claude(_ask_text(t), model=coach.model_for("research"), timeout=120), keep_newlines=True).strip()
    text = coach.redact(text)
    m = GOAL.search(text)
    if not m: raise RuntimeError("Claude's handoff had no Goal line: try again")
    goal = " ".join(re.sub(r"[*_`]+", "", m.group(1)).split())[:140]
    rec = {"id": uuid.uuid4().hex[:12], "ts": time.time() if now is None else now, "session": session, "folder": folder,
           "project": project, "goal": goal, "text": text, "local": bool(local)}
    coach.append_line(coach.HANDOFFS, json.dumps(rec))
    return rec


def records():
    """Every saved handoff, oldest first."""
    out = []
    try:
        with open(coach.HANDOFFS, encoding="utf-8") as f:
            for line in f:
                try: r = json.loads(line)
                except ValueError: continue
                if isinstance(r, dict) and isinstance(r.get("ts"), (int, float)) and isinstance(r.get("text"), str): out.append(r)
    except OSError:
        pass
    return sorted(out, key=lambda r: r["ts"])


RECENT_DAYS, RECENT_MAX = 3, 3     # Continue lists this folder's handoffs this new, at most this many
SUGGEST_HOURS = 24                 # the Tab suggestion: only the one handoff, only this fresh
OFFER_PROMPTS, OFFER_DAYS = 5, 7   # offer a handoff of the last session here when it had this many prompts, this recently


def day(ts):
    t = time.localtime(ts)
    return f"{t.tm_mday} {time.strftime('%b', t)}"


def recent(folder, now=None):
    """This folder's handoffs from the last RECENT_DAYS, newest first, at most RECENT_MAX."""
    cut = (time.time() if now is None else now) - RECENT_DAYS * 86400
    out, seen = [], set()
    for r in reversed(records()):                     # a session handed off twice: its newest handoff only
        if r.get("folder") != folder or r["ts"] < cut or r.get("session") in seen: continue
        seen.add(r.get("session")); out.append(r)
    return out[:RECENT_MAX]


def suggestion(folder, now=None):
    """The text for the empty prompt box's Tab suggestion: only when exactly one recent handoff, under SUGGEST_HOURS old."""
    now = time.time() if now is None else now
    r = recent(folder, now)
    return r[0]["text"] if len(r) == 1 and now - r[0]["ts"] < SUGGEST_HOURS * 3600 else None


def offer(session, folder, rows, now=None):
    """{"session", "date", "prompts"} of the last other session in this folder (by its last prompt) when it had OFFER_PROMPTS or more
    prompts in the last OFFER_DAYS and no handoff, else None. rows: coach.load_full rows."""
    now = time.time() if now is None else now
    last, count = {}, {}
    for ts, proj, text, sess in rows:
        if proj != folder or not sess or sess == session or text.strip()[:1] in ("/", "!", "#"): continue
        last[sess] = max(last.get(sess, 0), ts); count[sess] = count.get(sess, 0) + 1
    if not last: return None
    s = max(last, key=last.get)
    if count[s] < OFFER_PROMPTS or now - last[s] > OFFER_DAYS * 86400 or any(r.get("session") == s for r in records()): return None
    return {"session": s, "date": day(last[s]), "prompts": count[s]}
