"""drafts.py - Claude's better version of a prompt you have not sent yet (hold rewrite: the first Enter asks, the second sends).

Each rewrite is one line of drafts.jsonl: when, which session, the draft redacted, the hashes of the draft and of the enhanced prompt,
and the advice. The pane shows the newest one as "Not sent yet" until a prompt is sent in its session; the prompt you then send
(the draft or the enhanced one) gets this advice instead of a second Claude call.
"""
import hashlib, json, os, time

import coach

KEEP = 200     # drafts.jsonl keeps its newest lines (coach.sweep)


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
    import advisor
    rows = coach.load_full(coach.HIST)
    fails = [n for n, fn in coach.RULES if not fn(text, None)]
    adv = advisor.advise(coach.redact(text), fails, timeout=55, context=coach.thread_context(rows, session))
    after = adv.get("after", "").strip()
    if not after: raise ValueError("Claude gave no better prompt")
    rec = {"ts": time.time(), "session": session or "", "text": coach.redact(text)[:2000], "keys": [sha(text), sha(after)], "advice": adv}
    os.makedirs(os.path.dirname(coach.DRAFTS), exist_ok=True)
    with open(coach.DRAFTS, "a", encoding="utf-8") as f: f.write(json.dumps(rec) + "\n")
    return {"after": after, "advice": adv}


def lookup(text):
    """The advice of the newest rewrite whose draft or enhanced prompt is this text, else None."""
    k = sha(text)
    return next((r["advice"] for r in reversed(_records()) if k in (r.get("keys") or [])), None)


def pending(session, last_sent_ts):
    """The newest rewrite of this session made after its last sent prompt (any when none was sent), else None."""
    for r in reversed(_records()):
        if r.get("session") != session: continue
        return r if last_sent_ts is None or float(r.get("ts", 0)) > last_sent_ts else None
    return None
