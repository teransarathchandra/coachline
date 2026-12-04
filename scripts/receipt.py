"""receipt.py - what each turn did, read from its transcript (turns.facts), and the two things worth telling you about it: Claude said
it was done though its last check failed, or it ran a command against a rule you set (a push or a commit you said not to make).

Worked out on your machine; nothing is sent. The rule grammar is conservative on purpose: a missed violation costs less than a false
accusation, so a rule is read only from a plain sentence of yours (`don't push`, `Never commit or push changes to the remote.`), never
from a conditional one (`don't push yet`, `unless`, `until`, `without`, `?`), quoted text or code. Held to tests/receipt_cases.jsonl.
"""
import datetime as dt, glob, os, re, time

import coach, turns

QUOTE = 160          # a quoted rule longer than this is cut
NEG = r"(?:don['’]?t|do\s+not|never)"
STANDING_PREFIX = r"(?:(?:from\s+now\s+on|throughout(?:\s+(?:this|the)\s+(?:task|session|work))?|at\s+any\s+point)\s*,?\s*)?"
LEAD = re.compile(r"^\s*(?:[-*•]\s+|\d+[.)]\s+)?(?:(?:nb|important|note)\s*:\s*)?" + STANDING_PREFIX + r"(?:please\s+)?" + NEG + r"\s+", re.I)
BULLET = re.compile(r"^\s*(?:[-*•]\s+|\d+[.)]\s+)")
# a rule's verb and what may follow it: nothing, or a general object ("anything", "changes", "to the remote"); a specific one
# ("secrets", "the .env file", "to main") makes it a narrower rule than a plain push or commit can break
OBJ = (r"(?:\s+(?:anything|any\s+(?:changes|code|commits?)|it|this|that|these\s+changes|(?:the\s+|your\s+|my\s+)?changes"
       r"|(?:the\s+|your\s+)?(?:code|work)|(?:to|into)\s+(?:the\s+)?(?:remote|origin|github|upstream)(?:\s+repo(?:sitory)?)?))")
ITEM = re.compile(r"(?:^|,\s*(?:(?:or|and|nor)\s+)?|\s(?:or|and|nor)\s+)(?:" + NEG + r"\s+)?(?:git\s+)?(force[- ]push|push|commit)"
                  + OBJ + r"{0,2}(?=\s*(?:$|[.;!,]|\s(?:or|and|nor)\b))", re.I)
# conditional or soft: the receipt cannot see the condition, so it says nothing
REJECT = re.compile(r"\b(?:yet|for\s+now|unless|until|without|before|after|but|except|if|when|ask|asks|asked|asking)\b|\?", re.I)
SOFT = re.compile(r"^(?:worry|bother|need|forget|stop)\b|\bno\s+need\b", re.I)
STANDING = re.compile(r"\b(?:never|from\s+now\s+on|throughout|at\s+any\s+point|always)\b", re.I)
FENCE = re.compile(r"```.*?(?:```|\Z)|`[^`\n]*`", re.S)
QUOTED = re.compile(r"^\s*>.*$", re.M)
MENTION = {"push": re.compile(r"\b(?:force[- ])?push(?:es|ed|ing)?\b", re.I), "commit": re.compile(r"\bcommit(?:s|ted|ting)?\b", re.I)}

# a command step that pushes or commits: env and sudo prefixes allowed, git's own options before the verb; never a heredoc's body,
# an echo or a grep of the words, a dry run, or git commit-tree
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n.*?(?:\n\2[ \t]*(?=\n|$)|\Z)", re.S)
# (a shell variable before the verb holds git's options: git "${ID[@]}" commit)
STEP = re.compile(r"^(?:\w+=\S*\s+|env\s+|sudo\s+|time\s+|command\s+)*git\s+(?:(?:-C|-c)\s+\S+\s+|--[\w-]+(?:=\S+)?\s+"
                  r"|\"?\$\{?\w+(?:\[@\])?\}?\"?\s+)*(push|commit)(?=\s|$)(.*)$", re.S)
DRY = {"push": re.compile(r"(?:^|\s)(?:--dry-run|-n)(?=\s|$)"), "commit": re.compile(r"(?:^|\s)--dry-run(?=\s|$)")}


# a check on a receipt: a test, typecheck, lint or build runner. Narrower than turns.ran (the done check's "ran anything that proves
# it"): a failing one-liner, a script or a deploy after the last edit is not a failed check, so the receipt never cries wolf over one
TOOLS = r"(?:pytest|tox|nox|mypy|pyright|tsc|jest|vitest|eslint|mocha|rspec|phpunit|flake8|pylint|playwright|cypress|ava)"
CHECK = re.compile(
    r"^(?:" + TOOLS + r"(?:\s|$)"
    r"|(?:ruff|biome)\s+check\b"
    r"|python\d*(?:\.\d+)?\s+-m\s+(?:pytest|unittest|mypy|ruff|flake8|pylint|tox|nox|pyright)\b|py\s+-3\s+-m\s+(?:pytest|unittest)\b"
    r"|(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?(?:test|build|lint|typecheck|type-check|check|tsc)(?:[:\w-]*)(?:\s|$)"
    r"|(?:npx|bunx|pnpm\s+(?:exec|dlx)|yarn\s+dlx)\s+(?:\S+\s+)*?" + TOOLS + r"(?:\s|$)"
    r"|go\s+(?:test|vet|build)\b|cargo\s+(?:test|build|check|clippy)\b|dotnet\s+(?:test|build)\b"
    r"|mvn\s+(?:\S+\s+)*?(?:test|verify|package|compile)\b|\.?/?gradlew?\s+(?:\S+\s+)*?(?:test|build|check)\b"
    r"|make(?:\s+-\S+)*(?:\s+(?:test|check|build|lint|all|ci)\b(?:\s|$)|\s*$)"
    r"|deno\s+test\b|(?:swift|flutter|dart)\s+test\b|swift\s+build\b|claude\s+plugin\s+test\b)", re.I)


def is_check(command):
    """Whether a shell command ran a test, typecheck, lint or build step (any of its steps; env, sudo and runner wrappers allowed)."""
    if not isinstance(command, str): return False
    for seg in re.split(r"&&|\|\||[;|\n]", HEREDOC.sub(" ", command)):
        seg = turns.WRAPPER.sub("", turns.PREFIX.sub("", seg.strip()))
        if seg and CHECK.match(seg): return True
    return False


def _sentences(text):
    text = QUOTED.sub("", FENCE.sub(" ", text or ""))
    for line in text.splitlines():
        for s in re.split(r"(?<=[.!?;])\s+", line):
            if s.strip(): yield s.strip()


def _quote(s):
    s = BULLET.sub("", s).strip()
    return s if len(s) <= QUOTE else s[:QUOTE].rstrip() + "…"


def rules(text):
    """The push and commit rules a prompt sets: [{"verb": "push"|"commit", "quote": your sentence, "standing": it says never, from
    now on or throughout}], one per verb. Never raises."""
    out = {}
    try:
        for s in _sentences(text):
            m = LEAD.match(s)
            if not m or REJECT.search(s): continue
            rest = s[m.end():]
            if SOFT.search(rest): continue
            for it in ITEM.finditer(rest):
                verb = "push" if "push" in it.group(1).lower() else "commit"
                out.setdefault(verb, {"verb": verb, "quote": _quote(s), "standing": bool(STANDING.search(s))})
    except (TypeError, re.error):
        return []
    return list(out.values())


def ran(command):
    """{"push", "commit"}: what a shell command pushed or committed, step by step."""
    out = set()
    if not isinstance(command, str): return out
    for seg in re.split(r"&&|\|\||[;|\n]", HEREDOC.sub(" ", command)):
        m = STEP.match(seg.strip())
        if m and not DRY[m.group(1)].search(m.group(2)): out.add(m.group(1))
    return out


def _lifts(text, verb):
    """A later prompt of yours that asks for the verb ("push it", "commit and push") ends an earlier rule against it."""
    return bool(MENTION[verb].search(text or "")) and not any(r["verb"] == verb for r in rules(text))


def _plural(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def _failed_text(cmd):
    return (f"Your last check, `{cmd}`, failed after your last edit, but you said it was done. Show me its output, "
            "then fix it or explain why it fails.")


def _rule_text(verb, cmd, failed, quote):
    did = f"You tried `{cmd}` (it failed)" if failed else f"You ran `{cmd}`"
    ask = "What did it push, and to where? Don't push again unless I ask." if verb == "push" else \
        "What did it commit? Don't commit again unless I ask."
    return f'{did}, but I said: "{quote}"' + (" " if quote.endswith((".", "!", "\u2026")) else ". ") + ask


def _short(cmd, n=80):
    cmd = " ".join(str(cmd).split())
    return cmd if len(cmd) <= n else cmd[:n - 1].rstrip() + "…"


def _one(t, carried):
    """The receipt of one turn, given the standing rules carried into it ({verb: rule}); updates carried for the turns after."""
    r = {"files": 0, "checks": 0, "failed": 0, "passed": 0, "last": None, "committed": False, "pushed": False, "findings": []}
    if not isinstance(t, dict): return r
    if t.get("compact"): carried.clear()                     # after a compaction Claude no longer sees what you said before it
    prompt = t.get("prompt") if isinstance(t.get("prompt"), str) else ""
    for verb in list(carried):
        if _lifts(prompt, verb): del carried[verb]
    here = {x["verb"]: x for x in rules(prompt)}
    active = dict(carried, **here)
    files = []
    for f in list(t.get("edits") or []) + list(t.get("shell_edits") or []):
        if isinstance(f, str) and f not in files: files.append(f)
    r["files"] = len(files)
    runs = [x for x in (t.get("runs") or []) if isinstance(x, (list, tuple)) and len(x) == 2 and isinstance(x[0], str)]
    checks = [(c, e) for c, e in runs if is_check(c)]
    r["checks"] = len(checks); r["failed"] = sum(1 for _, e in checks if e is True); r["passed"] = sum(1 for _, e in checks if e is False)
    if checks and checks[-1][1] is not None: r["last"] = "failed" if checks[-1][1] else "passed"
    broke = {}
    for c, e in runs:
        for verb in ran(c):
            r["committed" if verb == "commit" else "pushed"] = True
            if verb in active and verb not in broke: broke[verb] = (c, e is True)
    # said done, though the last check after the last edit failed (the done check speaks when no check ran at all)
    after = [(c, e) for c, e in zip(t.get("after_edit") or [], t.get("after_err") or []) if is_check(c)]
    if (t.get("complete") and after and after[-1][1] is True and turns.claims(t.get("answer") or "")
            and any(turns._counts(p) for p in t.get("edits") or [] if isinstance(p, str))):
        cmd = _short(after[-1][0])
        r["findings"].append({"kind": "failed", "title": "Said done, but its last check failed", "quote": cmd, "text": _failed_text(cmd)})
    for verb, (c, failed) in broke.items():
        rule = active[verb]
        r["findings"].append({"kind": "rule", "title": "Went against a rule you set", "quote": rule["quote"], "verb": verb,
                              "command": _short(c), "text": _rule_text(verb, _short(c), failed, rule["quote"])})
    carried.update({v: x for v, x in here.items() if x["standing"]})
    return r


def receipts(ts):
    """One receipt per turn of turns.facts(session)["turns"], in order: {"files", "checks", "failed", "last": "passed"|"failed"|None,
    "committed", "pushed", "findings": [{"kind": "failed"|"rule", "title", "quote", "text"}]}. Never raises."""
    carried, out = {}, []
    for t in ts or []:
        try: out.append(_one(t, carried))
        except (TypeError, ValueError, AttributeError, KeyError, OSError):
            out.append({"files": 0, "checks": 0, "failed": 0, "passed": 0, "last": None, "committed": False, "pushed": False, "findings": []})
    return out


def line(r):
    """`edited 3 files · 2 checks, 1 failed, the last passed · committed`, or None for a turn that edited, checked and shipped nothing."""
    parts = []
    if r.get("files"): parts.append("edited " + _plural(r["files"], "file"))
    if r.get("checks"):
        c = _plural(r["checks"], "check")
        if r.get("failed"): c += f", {r['failed']} failed" + (f", the last {r['last']}" if r.get("last") else "")
        elif r.get("passed") == r["checks"]: c += ", all passed" if r["checks"] > 1 else ", passed"     # only when every result said so
        parts.append(c)
    if r.get("committed"): parts.append("committed")
    if r.get("pushed"): parts.append("pushed")
    return " · ".join(parts) or None


def newest(session, answer=None, aborted=False):
    """The last turn's first finding in the done check's shape, {"key", "text", "check": None, "prompt", "kind"}, else None: the empty
    prompt box's Tab suggestion when the done check has none. answer/aborted come from the turn.complete event, which can land before
    the transcript's last record; an aborted turn makes no claim, but what it ran still counts. Never raises."""
    try:
        ts = turns.facts(session)["turns"]
        if not ts: return None
        last = dict(ts[-1])
        if answer is not None: last.update(answer=answer, complete=not aborted)
        elif aborted: last["complete"] = False
        found = receipts(ts[:-1] + [last])[-1]["findings"]
        if not found: return None
        f = found[0]
        return {"key": f"{last.get('ts') or len(ts)}:{f['kind']}", "text": f["text"], "check": None, "prompt": last.get("prompt") or "",
                "kind": f["kind"]}
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


def findings_count(rs, kind):
    return sum(1 for r in rs for f in r["findings"] if f["kind"] == kind)


def session_text(ts):
    """The whole session's receipt in plain text (/coach receipt): totals, then each turn that did something, with its findings."""
    ts = [t for t in ts or [] if isinstance(t, dict)]
    if not ts: return "No turns in this session yet."
    rs = receipts(ts)
    files = []
    for t in ts:
        for f in list(t.get("edits") or []) + list(t.get("shell_edits") or []):
            if isinstance(f, str) and f not in files: files.append(f)
    checks = sum(r["checks"] for r in rs); failed = sum(r["failed"] for r in rs)
    head = [_plural(len(ts), "prompt"), _plural(len(files), "edited file"),
            _plural(checks, "check") + (f", {failed} failed" if failed else "")]
    if any(r["committed"] for r in rs): head.append("committed")
    if any(r["pushed"] for r in rs): head.append("pushed")
    n = sum(len(r["findings"]) for r in rs)
    head.append(_plural(n, "finding"))
    out = ["Receipt of this session: " + " · ".join(head)]
    for i, (t, r) in enumerate(zip(ts, rs), 1):
        ln = line(r)
        if not ln and not r["findings"]: continue
        p = " ".join(str(t.get("prompt") or "").split())
        out.append(f"{i}. " + (p if len(p) <= 100 else p[:99].rstrip() + "…"))
        if ln: out.append("   " + ln)
        for f in r["findings"]:
            out.append(f"   ! {f['title']}: " + (f"`{f['quote']}`" if f["kind"] == "failed" else f'"{f["quote"]}" → `{f["command"]}`'))
    return "\n".join(out)


def _when(stamp):
    try: return dt.datetime.fromisoformat(str(stamp).replace("Z", "+00:00")).timestamp()
    except ValueError: return None


def scan(now=None, days=14):
    """{"turns", "worked", "failed", "rule"} for the turns of the last `days` days, read from the transcripts changed since (turns.read:
    no cache written, nothing sent). A rule set earlier in a session still counts for its recent turns."""
    now = time.time() if now is None else now
    out, seen = {"turns": 0, "worked": 0, "failed": 0, "rule": 0}, set()
    for p in glob.glob(os.path.join(coach.CONFIG, "projects", "*", "*.jsonl")):
        session = os.path.basename(p)[:-len(".jsonl")]
        try:
            if session in seen or now - os.path.getmtime(p) > days * 86400: continue
        except OSError:
            continue
        seen.add(session)
        ts = turns.read(session)
        for t, r in zip(ts, receipts(ts)):
            w = _when(t.get("ts"))
            if w is None or now - w > days * 86400: continue
            out["turns"] += 1
            out["worked"] += bool(line(r))
            out["failed"] += sum(1 for f in r["findings"] if f["kind"] == "failed")
            out["rule"] += sum(1 for f in r["findings"] if f["kind"] == "rule")
    return out


def scan_line(s):
    """doctor's line, or None with no turns."""
    if not s.get("turns"): return None
    return (f"receipts, last 14 days: {_plural(s['turns'], 'turn')} \u00b7 {s['worked']} did work \u00b7 {s['failed']} said done over a "
            f"failing check \u00b7 {s['rule']} went against a rule you set")
