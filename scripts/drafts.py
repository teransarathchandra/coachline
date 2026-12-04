"""drafts.py - Claude's better version of a prompt you have not sent yet (hold rewrite: the first Enter asks, the second sends).

Each rewrite is one line of drafts.jsonl: when, which session, the draft redacted, the hashes of the draft and of the enhanced prompt,
and the advice. The pane shows the newest one as "Not sent yet" until a prompt is sent in its session; the prompt you then send
(the draft or the enhanced one) gets this advice instead of a second Claude call.
"""
import difflib, hashlib, json, os, time

import coach

KEEP = 200     # drafts.jsonl keeps its newest lines (coach.sweep)
TRY_SECONDS = 28   # per advisor try: with its one retry on a non-JSON answer, inside the pane's 60 s cap


def sha(text):
    return hashlib.sha1(text.strip().encode("utf-8")).hexdigest()[:12]


def _records():
    out = []
    try:
        with open(coach.DRAFTS, encoding="utf-8") as f:
            for line in f:
                try: r = json.loads(line)
                except ValueError: continue
                if isinstance(r, dict) and isinstance(r.get("advice"), dict): out.append(r)
    except OSError:
        pass
    return out


def rewrite(text, session, project=None):
    """The advisor's answer for a draft: {"after", "advice"}, saved for the pane. Raises RuntimeError or ValueError (no better prompt)."""
    import advisor, stackinfo, turns
    started = time.time()     # when you held it: an Enter after this sent it, whenever Claude answers
    rows = coach.load_full(coach.HIST)
    fails = [n for n, fn in coach.RULES if not fn(text, None)]
    cmd = stackinfo.check(turns.project(turns.cached(session) if session else None, project))
    asked = not stackinfo.says_check(text, cmd)          # a draft that says how it is checked keeps its own words
    adv = advisor.advise(coach.redact(text), fails, timeout=TRY_SECONDS, context=coach.thread_context(rows, session),
                         check=stackinfo.check_line(cmd) if asked else None)
    after = adv.get("after", "").strip()
    if not after: raise ValueError("Claude gave no better prompt")
    if asked and cmd and cmd not in after:               # Claude dropped it, or the trim did: the better prompt still carries it
        after = adv["after"] = after + "\n\n" + stackinfo.check_line(cmd)
    rec = {"ts": started, "session": session or "", "text": coach.redact(text)[:2000], "keys": [sha(text), sha(after)], "advice": adv}
    coach.append_line(coach.DRAFTS, json.dumps(rec))
    return {"after": after, "advice": adv}


def lookup(text):
    """The advice of the newest rewrite whose draft or enhanced prompt is this text, else None."""
    k = sha(text)
    return next((r["advice"] for r in reversed(_records()) if k in (r.get("keys") or [])), None)


def pending(session, last_sent_ts, sent=()):
    """The newest rewrite of this session made after its last sent prompt (any when none was sent) whose draft or enhanced prompt was
    not sent (sent: the session's sent texts), else None."""
    done = {sha(t) for t in sent}
    for r in reversed(_records()):
        if r.get("session") != session: continue
        fresh = last_sent_ts is None or float(r.get("ts", 0)) > last_sent_ts
        return r if fresh and not done.intersection(r.get("keys") or []) else None
    return None


SENT_WINDOW = 1800     # a prompt sent this long after a rewrite, in its session, is what became of it
SAME = 0.6             # word-sequence similarity from which a sent prompt is the rewrite, edited


def used(hist, now=None, days=14):
    """{"written", "sent"}: the hold rewrites of the last `days` days, and how many of them were sent, as written or edited (the
    first prompt sent in their session within SENT_WINDOW is the rewrite or close to it). hist: coach.load_full's rows."""
    now = time.time() if now is None else now
    written = sent = 0
    by = {}
    for when, _p, t, sid in sorted(hist): by.setdefault(sid, []).append((when, t))      # sorted once, by session
    for r in _records():
        ts = float(r.get("ts") or 0)
        if now - ts > days * 86400 or ts > now: continue
        written += 1
        after = str((r.get("advice") or {}).get("after") or "")
        nxt = next((t for when, t in by.get(r.get("session"), ()) if 0 <= when - ts <= SENT_WINDOW), None)
        if nxt is None or not after: continue
        keys = r.get("keys") or []
        if sha(nxt) in keys[1:] or difflib.SequenceMatcher(None, nxt.split(), after.split()).ratio() >= SAME: sent += 1
    return {"written": written, "sent": sent}


def used_line(u):
    """The doctor's line, or None when no rewrite was written: when several were and none sent, how to stop them."""
    if not u.get("written"): return None
    line = f"hold rewrites, last 14 days: {u['written']} written \u00b7 {u['sent']} sent"
    if u["written"] >= 5 and not u["sent"]: line += " \u00b7 none used: " + coach.py_cmd("setup.py", "--hold", "off") + " stops them"
    return line
