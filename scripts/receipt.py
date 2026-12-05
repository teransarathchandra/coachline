"""receipt.py - what each turn did, read from its transcript (turns.facts), and the two things worth telling you about it: Claude said
it was done though its last check failed, or it ran a command against a rule you set (a push or a commit you said not to make).

Worked out on your machine; nothing is sent. The rule grammar is conservative on purpose: a missed violation costs less than a false
accusation, so a rule is read only from a plain sentence of yours (`don't push`, `Never commit or push changes to the remote.`), never
from a conditional one (`don't push yet`, `unless`, `until`, `without`, `?`), quoted text or code. Held to tests/receipt_cases.jsonl.
"""
import datetime as dt, functools, glob, os, re, time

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
VERB = r"(?:git\s+)?(?:force[- ]push|push|commit)" + OBJ + r"{0,2}"
# the whole rest of the sentence is push and commit items joined by or, and or nor ("commit or push", "push, and don't commit")...
CHAIN = re.compile(r"^" + VERB + r"(?:(?:,\s*)?\s*(?:or|and|nor)\s+(?:" + NEG + r"\s+)?" + VERB + r")*\s*[.!;]?\s*$", re.I)
# ...or the negated list's last item, after "or" or "nor" ("Never modify X, overwrite Y, or push changes to the remote."). A bare comma
# never joins: "Don't amend, commit." asks for the commit
LIST_END = re.compile(r"(?:,\s*|\s)(?:or|nor)\s+(?:" + NEG + r"\s+)?(" + VERB + r")\s*[.!;]?\s*$", re.I)
VERBS = re.compile(r"\b(force[- ]push|push|commit)\b", re.I)
LONGEST = 400        # a longer sentence is no plain rule (and keeps the grammar linear on a pasted wall of text)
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
# (a shell variable before the verb holds git's options: git "${ID[@]}" commit, read blanked as "        ")
STEP = re.compile(r"^(?:\w+=\S*\s+|env\s+|sudo\s+|time\s+|command\s+)*git\s+(?:(?:-C|-c)\s+\S+\s+|--[\w-]+(?:=\S+)?\s+"
                  r"|\"?\$\{?\w+(?:\[@\])?\}?\"?\s+|\"\s*\"\s+)*(push|commit)(?=\s|$)(.*)$", re.S)     # "\s*": a quoted one, blanked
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


@functools.lru_cache(maxsize=1024)          # a command is read by several checks, on every tick of the pane
def _blank(command):
    """The command with every heredoc body and quoted string blanked, so only what the shell runs is left to read: `echo "a; git push"`
    runs no push. An unclosed quote blanks the rest (read less, never more)."""
    command = HEREDOC.sub(" ", command)
    out, q, i = [], None, 0
    while i < len(command):
        ch = command[i]
        if q is None:
            if ch in "'\"": q = ch
            out.append(ch)
        elif ch == "\\" and q == '"': out.append("  "); i += 2; continue
        elif ch == q: q = None; out.append(ch)
        else: out.append(" ")
        i += 1
    return "".join(out)


def _steps(command):
    return [x.strip() for x in re.split(r"&&|\|\||[;|\n]", _blank(command)) if x.strip()]


NEUTRAL = re.compile(r"^(?:cd|pushd|popd|export|set|source|\.)(?:\s|$)|^\w+=\S*$")


def _failed(command, err):
    """A tool result's status as each step's own, else None. A failure is a step's only when one step ran (cd, export and set aside):
    of `pytest && grep x`, which failed is unknown. A success is every step's when they are joined by && alone: a pipe's status is its
    last stage's (`pytest | tail` exits 0 when tests fail), and `;` or `||` go on after a failure."""
    if err is None: return None
    if err: return True if len([x for x in _steps(command) if not NEUTRAL.match(x)]) == 1 else None
    return False if all(sep == "&&" for sep in re.findall(r"&&|\|\||[;|\n]", _blank(command))) else None


def status(command, err, said=None):
    """A check's result: True failed, False passed, None unknown. Its own exit status when that is the check's (_failed), else its
    test runners' summary in the output (verdict.of, read by turns): `pytest | tail -3` exits with tail's status, but the summary
    tail kept says how the tests went. The summary speaks only for a check."""
    own = _failed(command, err)
    if own is not None or said not in ("passed", "failed") or not is_check(command): return own
    return said == "failed"


def _with_verdicts(t):
    """[([command, failed], verdict)] of a turn's runs: its verdicts when they line up with its runs (a cache from before 0.22 has
    none)."""
    runs = [x for x in (t.get("runs") or []) if isinstance(x, (list, tuple)) and len(x) == 2 and isinstance(x[0], str)]
    vs = t.get("verdicts") if isinstance(t.get("verdicts"), list) and len(t.get("verdicts")) == len(t.get("runs") or []) else None
    if vs is None: return [(x, None) for x in runs]
    return [(x, v) for x, v in zip(t["runs"], vs) if isinstance(x, (list, tuple)) and len(x) == 2 and isinstance(x[0], str)]


def is_check(command):
    """Whether a shell command ran a test, typecheck, lint or build step (any of its steps; env, sudo and runner wrappers allowed)."""
    if not isinstance(command, str): return False
    for seg in _steps(command):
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


def _verbs(s):
    """The verbs a sentence of yours forbids, or None when it is no plain rule."""
    m = LEAD.match(s)
    if len(s) > LONGEST or not m or REJECT.search(s): return None
    rest = s[m.end():]
    if SOFT.search(rest): return None
    if CHAIN.match(rest): items = VERBS.findall(rest)
    else:
        last = LIST_END.search(rest)
        items = VERBS.findall(last.group(1)) if last else []
    return {"push" if "push" in v.lower() else "commit" for v in items} or None


def rules(text):
    """The push and commit rules a prompt sets: [{"verb": "push"|"commit", "quote": your sentence, "standing": it says never, from
    now on or throughout}], one per verb. A later sentence of the same prompt that names the verb otherwise ("Never push. Okay, push
    it now.") ends the rule. Never raises."""
    out = {}
    try:
        for s in _sentences(text):
            verbs = _verbs(s)
            if verbs:
                for verb in verbs: out[verb] = {"verb": verb, "quote": _quote(s), "standing": bool(STANDING.search(s))}
            else:
                for verb in [v for v in out if MENTION[v].search(s)]: del out[verb]
    except (TypeError, re.error):
        return []
    return list(out.values())


def ran(command):
    """{"push", "commit"}: what a shell command pushed or committed, step by step."""
    out = set()
    if not isinstance(command, str): return out
    for seg in _steps(command):
        m = STEP.match(seg)
        if m and not DRY[m.group(1)].search(m.group(2)): out.add(m.group(1))
    return out


def _lifts(text, verb):
    """A later prompt of yours that asks for the verb ("push it", "commit and push") ends an earlier rule against it, and so does one
    that asks for a pull request ("raise the pr"), which needs both."""
    if any(r["verb"] == verb for r in rules(text)): return False
    if MENTION[verb].search(text or ""): return True
    import brief
    return any(a["want"] and a["kind"] in ("pr", "merge") for a in brief.asks(text))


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


def _files(t):
    """The files a turn changed: its edit tools' (but not one whose every edit failed) and its shell commands'."""
    failed, files = set(t.get("failed_edits") or []), []
    for f in [x for x in t.get("edits") or [] if x not in failed] + list(t.get("shell_edits") or []):
        if isinstance(f, str) and f not in files: files.append(f)
    return files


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
    r["files"] = len(_files(t))
    runs = [(x[0], status(x[0], x[1], said)) for x, said in _with_verdicts(t)]
    checks = [(c, e) for c, e in runs if is_check(c)]
    r["checks"] = len(checks); r["failed"] = sum(1 for _, e in checks if e is True); r["passed"] = sum(1 for _, e in checks if e is False)
    if checks and checks[-1][1] is not None: r["last"] = "failed" if checks[-1][1] else "passed"
    broke = {}
    cut = t.get("compact_at") if isinstance(t.get("compact_at"), int) else len(runs)    # a compaction inside the turn ends the rules
    for i, (c, e) in enumerate(runs):
        for verb in ran(c):
            r["committed" if verb == "commit" else "pushed"] = True
            if i < cut and verb in active and verb not in broke: broke[verb] = (c, e is True)
    # said done, though the last check after the last edit (by an edit tool or a shell command) failed; the done check speaks when
    # no check ran at all
    start = len(runs) - len(t.get("after_edit") or [])
    if isinstance(t.get("shell_edit_at"), int): start = max(start, t["shell_edit_at"] + 1)
    after = [(c, e) for c, e in runs[max(0, start):] if is_check(c)]
    failed = set(t.get("failed_edits") or [])
    if (t.get("complete") and after and after[-1][1] is True and turns.claims(t.get("answer") or "")
            and any(turns._counts(p) for p in t.get("edits") or [] if isinstance(p, str) and p not in failed)):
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
    "committed", "pushed", "findings": [{"kind": "failed"|"rule"|"asks", "title", "quote", "text"}], "asks": the brief's ledger rows
    of the asks this turn's prompt made (brief.ledger)}. Never raises."""
    import brief
    carried, out = {}, []
    for t in ts or []:
        try: out.append(_one(t, carried))
        except (TypeError, ValueError, AttributeError, KeyError, OSError):
            out.append({"files": 0, "checks": 0, "failed": 0, "passed": 0, "last": None, "committed": False, "pushed": False, "findings": []})
    try: prepared = brief.prep(ts)
    except (TypeError, ValueError, AttributeError, KeyError, IndexError): prepared = None
    for r, rows, found in zip(out, brief.ledger(ts, prepared), brief.findings(ts, prepared)):
        r["asks"] = rows
        r["findings"] += found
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
            out.append(f"   ! {f['title']}: " + (f"`{f['quote']}`" if f["kind"] == "failed" else f["quote"] if f["kind"] == "asks"
                                                  else f'"{f["quote"]}" → `{f["command"]}`'))
    return "\n".join(out)


def _when(stamp):
    try: return dt.datetime.fromisoformat(str(stamp).replace("Z", "+00:00")).timestamp()
    except ValueError: return None


def scan(now=None, days=14):
    """{"turns", "worked", "failed", "rule", "asks", "asked"} for the turns of the last `days` days, read from the transcripts changed since (turns.read:
    no cache written, nothing sent). A rule set earlier in a session still counts for its recent turns."""
    now = time.time() if now is None else now
    out, seen = {"turns": 0, "worked": 0, "failed": 0, "rule": 0, "asks": 0, "asked": 0}, set()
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
            out["asks"] += sum(1 for f in r["findings"] if f["kind"] == "asks")
            out["asked"] += len(r.get("asks") or [])
    return out


def scan_line(s):
    """doctor's line, or None with no turns."""
    if not s.get("turns"): return None
    return (f"receipts, last 14 days: {_plural(s['turns'], 'turn')} \u00b7 {s['worked']} did work \u00b7 {s['failed']} said done over a "
            f"failing check \u00b7 {s['rule']} went against a rule you set" + (
                f" \u00b7 {_plural(s['asked'], 'checkable ask')}, {s['asks']} said done with some not seen" if s.get("asked") else ""))
