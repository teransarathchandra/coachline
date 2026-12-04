"""wasted.py - wasted turns, counted per 7 days so 0.19 can show it cut them. A wasted turn is one of:

  interrupted   a turn you stopped                                       outcomes.jsonl, kind aborted
  corrected     a follow-up saying the last answer missed               outcomes.jsonl, kind corrected
  unproven      a turn that said done with no check after its edits     outcomes.jsonl, kind unproven (the done check)
  re-explained  a new session's first prompt that repeats a task from another session in the same folder in the 7 days before

Local only: outcomes keep a redacted head, history stays where Claude Code keeps it. Never raises on odd data.
"""
import bisect, re, time

import coach, handoff, library

DAY = 86400
WEEK = 7 * DAY
REEXPLAIN_WORDS = 8
KINDS = (("aborted", "interrupted"), ("corrected", "corrected"), ("unproven", "unproven"))


def _command(t):
    return t.strip()[:1] in ("/", "!", "#")


def _close(a, b):
    return bool(a and b) and len(a & b) / len(a | b) >= library.MATCH


def _from_library(text, folder):
    same = coach.redact(text.strip())
    return any(same in (e.get("text"), coach.redact(e.get("text", ""))) for e in library.entries(folder)) or \
        library.match(text, folder) is not None


RESUMED = re.compile(r"^/(resume|continue)\b", re.I)


def _firsts(rows):
    """Each session's first prompt: its first row that is neither a command nor a bare reply ("/model opus", "ok" come first in
    most sessions). None for a session resumed (/resume, /continue) before it: not a new session."""
    first = {}
    for r in rows:
        if not r[3] or r[3] in first: continue
        t = r[2].strip()
        if _command(t):
            if RESUMED.match(t): first[r[3]] = None
            continue
        if coach.scorable(t): first[r[3]] = r
    return [r for r in first.values() if r]


def reexplained(rows, since, until):
    """ts of each session's first prompt in [since, until) that re-explains a task: 8+ words, not a command, close (Jaccard >= MATCH)
    to a prompt of another session in the same folder in the 7 days before it; not when the session started from Continue (the
    prompt starts with "Goal:" or is close to a handoff of that folder) or the prompt is a saved Library prompt. rows: oldest first."""
    out, handoffs, words = [], None, {}
    tss = [r[0] for r in rows]

    def w_of(k):
        if k not in words: words[k] = library.words(rows[k][2])
        return words[k]
    index = {id(r): k for k, r in enumerate(rows)}
    for r in sorted(_firsts(rows)):
        ts, folder, text, session = r
        if not since <= ts < until or len(coach.body(text).split()) < REEXPLAIN_WORDS: continue
        if handoff.GOAL.match(text.lstrip()): continue
        w = w_of(index[id(r)])
        lo, hi = bisect.bisect_left(tss, ts - WEEK), bisect.bisect_left(tss, ts)
        if not any(rows[k][1] == folder and rows[k][3] != session and _close(w, w_of(k)) for k in range(lo, hi)): continue
        if handoffs is None: handoffs = handoff.records()
        if any(h.get("folder") == folder and h["ts"] <= ts and _close(w, library.words(h["text"])) for h in handoffs): continue
        if _from_library(text, folder): continue
        out.append(ts)
    return out


def count(rows, since, until, outs=None):
    """{"interrupted", "corrected", "unproven", "reexplained", "total", "prompts"} in [since, until). prompts: history rows there that
    are not commands and are scorable. outs: outcomes already read (else read here)."""
    if outs is None: outs = coach.outcomes((until - since) / DAY + 1, until)
    c = {name: sum(1 for o in outs if o.get("kind") == kind and since <= o["ts"] < until) for kind, name in KINDS}
    c["reexplained"] = len(reexplained(rows, since, until))
    c["total"] = sum(c.values())
    c["prompts"] = sum(1 for r in rows if since <= r[0] < until and not _command(r[2]) and coach.scorable(r[2].strip()))
    return c


def _change(now_rate, then_rate):
    pct = round((now_rate / then_rate - 1) * 100)
    return "(no change)" if pct == 0 else f"(−{-pct}%)" if pct < 0 else f"(+{pct}%)"


def line(rows, now=None):
    """"this week: 3 wasted turns (−40%)": the last 7 days, compared with the 7 before as a rate per prompt. None with no prompts this
    week. The change only once the oldest 0.19 (v 2) outcome is 14+ days old and last week had prompts and wasted turns."""
    now = time.time() if now is None else now
    outs = coach.outcomes(coach.OUTCOME_DAYS, now)
    this, last = count(rows, now - WEEK, now, outs), count(rows, now - 2 * WEEK, now - WEEK, outs)
    if not this["prompts"]: return None
    n = this["total"]
    s = f"this week: {n} wasted turn{'' if n == 1 else 's'}"
    v2 = [o["ts"] for o in outs if o.get("v") == 2]
    if v2 and min(v2) <= now - 2 * WEEK and last["prompts"] and last["total"]:
        s += " " + _change(n / this["prompts"], last["total"] / last["prompts"])
    return s


def weeks(rows, n=8, now=None):
    """count() for each of the last n 7-day windows, newest first, each with its "start"."""
    now = time.time() if now is None else now
    outs = coach.outcomes(n * 7 + 1, now)
    return [dict(count(rows, now - (i + 1) * WEEK, now - i * WEEK, outs), start=now - (i + 1) * WEEK) for i in range(n)]


def table(rows, n=8, now=None):
    """/coach stats: a header and one line per week, newest first; one line when there were no prompts in those n weeks."""
    ws = weeks(rows, n, now)
    if not any(w["prompts"] for w in ws): return [f"no prompts in the last {n} weeks"]
    out = ["Wasted turns per week, newest first (local only):"]
    for w in ws:
        rate = f"{round(100 * w['total'] / w['prompts'])}%" if w["prompts"] else "-"
        out.append(f"week of {handoff.day(w['start'])}  prompts {w['prompts']}  wasted {w['total']}  interrupted {w['interrupted']}  "
                   f"corrected {w['corrected']}  unproven {w['unproven']}  re-explained {w['reexplained']}  rate {rate}")
    return out
