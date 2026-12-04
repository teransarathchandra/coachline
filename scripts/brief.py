"""brief.py - what you asked for, and what the session shows was done.

A prompt often asks for things a machine can see happen: create a branch, push it, open a pull request, run the tests, update the
CHANGELOG; or not: don't merge, no worktree, never commit to main. This reads those asks from what you typed and holds each one
against the session's own record (turns.facts: the commands, their results and test verdicts, the git branch, the files edited,
other tools such as EnterWorktree). Each ask is then:
  done      the session shows it            (a command or tool that did it, and did not fail)
  failed    it was tried and failed         (the tests' last run failed, or the one command that did it failed)
  ran       the tests ran, result unknown   (no exit status or summary that speaks for them)
  open      not seen in this session        (it may have been done elsewhere: by you, or through a tool this can't read)
  kept      a don't you set, not broken
  broken    a don't you set, broken         (the command, quoted)

Only asks with crisp evidence are read; the rest of a prompt is left to you. The grammar is conservative on purpose, as receipt.py's:
a conditional (`if`, `once`, `after`, `unless`), a question that is not a polite request, quoted text and code set no ask, and a
sentence that opens with don't/never turns every ask in it into a don't. Held to tests/brief_cases.jsonl.

Two findings go on the receipt (receipt.receipts adds them): the turn said it was done but asks of yours are not seen (each ask is
reported once), and it broke a don't of yours that receipt.py's push and commit rules do not cover (merge, a worktree, main).
Worked out on your machine; nothing is sent; no model call.
"""
import os, re

import coach, receipt, turns

QUOTE = 120
LABELS = {          # kind: (as a do, as a don't); a file's do names the file
    "branch": ("create a branch", None),
    "worktree": ("work in a worktree", "no worktree"),
    "commit": ("commit", "don't commit"),
    "push": ("push", "don't push"),
    "pr": ("open a pull request", None),
    "merge": ("merge it", "don't merge the pull request"),
    "main": (None, "don't commit or push to main"),
    "tests": ("run the tests", None),
    "file": ("update {}", None),
}
# what the finding's text says for each open ask ("this session doesn't show you ...")
DOING = {"branch": "create a branch", "worktree": "work in a worktree", "commit": "commit", "push": "push", "pr": "open a pull request",
         "merge": "merge", "tests": "run the tests", "file": "update {}"}

# --- the grammar ---------------------------------------------------------------------------------------------------------------
FENCE = re.compile(r"```.*?(?:```|\Z)", re.S)
QUOTED = re.compile(r"^\s*>.*$", re.M)
HEADING = re.compile(r"^\s*#")
BULLET = re.compile(r"^\s*(?:[-*•]\s+|\d+[.)]\s+|\[[ xX]\]\s+)+")
EMPHASIS = re.compile(r"\*\*|__|(?<!\w)[*_](?=\w)|(?<=\w)[*_](?!\w)|`")
LEAD = re.compile(r"^(?:(?:please|also|then|and|finally|lastly|next|now|ok(?:ay)?|yes|yeah|yep|so|just|first|second|third|after\s+that"
                  r"|go\s+ahead\s+and|remember\s+to|be\s+sure\s+to|make\s+sure\s+(?:you|to)|i\s+(?:want|need|would\s+like|'d\s+like)\s+you\s+to"
                  r"|you\s+(?:should|must|need\s+to|have\s+to)|(?:don['’]?t|never)\s+forget\s+to)\b[,:]?\s*)+", re.I)
POLITE = re.compile(r"^(?:can|could|would|will)\s+you\s+(?:please\s+)?", re.I)
# a conditional or a hedge: the ask may not be wanted yet, so none is read
IFFY = re.compile(r"\b(?:if|unless|whether|once|when|whenever|after|until|before|as\s+soon\s+as|in\s+case|maybe|perhaps|might|optionally"
                  r"|later|eventually|approval|permission|ask(?:ing)?\s+me|confirm\s+with|manually|by\s+hand|separate\s+terminal"
                  r"|i['’]ll|i\s+will|i['’]m\s+going\s+to|i\s+can)\b", re.I)
IFFY_LEAD = re.compile(r"^(?:if|unless|whether|once|when|whenever|after|until|before|as\s+soon\s+as|in\s+case)\b", re.I)
# clauses, with what joins each to the one before (kept: a don't carries only across "or" and "nor")
SPLIT = re.compile(r"(\s*(?:,\s*(?:and\s+|or\s+|nor\s+)?(?:then\s+)?|;\s*|\s+(?:and|or|nor)\s+(?:then\s+|also\s+)?|\s+then\s+|\s+but\s+(?:also\s+)?))", re.I)
OR = re.compile(r"\b(?:or|nor)\b", re.I)
# "Don't worry, merge it", "No problem, push": a negative that forbids nothing
IDIOM = re.compile(r"^(?:don['’]?t|do\s+not|never|no)\s+(?:worry|worries|hesitate|wait|ask|stop|bother|overthink|problem|problems|fear|mind"
                   r"|rush|panic|sweat|stress)\b", re.I)
BARE_NEG = re.compile(r"^(?:don['’]?t|do\s+not|never|no)\W*$", re.I)
NEG = re.compile(r"^(?:(?:nb|important|note)\s*:\s*)?(?:(?:from\s+now\s+on|throughout(?:\s+(?:this|the)\s+(?:task|session|work))?|at\s+any\s+point)\s*,?\s*)?"
                 r"(?:please\s+)?(?:don['’]?t|do\s+not|never|no)\s+", re.I)
END = r"\s*[.!:]?\s*$"
ADJ = r"(?:(?:new|dedicated|separate|feature|fresh|own|git|topic|working|isolated|clean)[\s-]+)"
PR = r"(?:pr|pull[\s-]+request|merge\s+request)"
# what may follow "a branch" in an ask: nothing, or a few words about it ("for this initiative", "off main", "called fix/x"), never a
# noun that makes it something else ("a branch protection rule", "a branch for each user", "a branch of the tree widget")
BRANCH_AFTER = (r"(?=\s*$|\s*[.!:(]|\s+(?:for\s+(?:this|it|that|the\s+(?:work|change|changes|fix|feature|task))\b|off\b|from\b|called\b|named\b"
                r"|first\b|to\s+work\b|and\b|with\b))")
PR_AFTER = r"(?=\s*$|\s*[.!:(]|\s+(?:against|to|for|on|into|with|from|that|which|titled|named|describing|covering|and)\b)"
FILE = (r"((?:[\w.-]+/)*[\w-]+\.(?:md|mdx|rst|txt|py|ts|tsx|js|jsx|mjs|cjs|json|toml|ya?ml|rs|go|java|kt|rb|php|css|scss|html|sh|cfg|ini|swift|c|h|cpp)"
        r"|README|CHANGELOG|CONTRIBUTING|SECURITY|CLAUDE\.md|AGENTS\.md)")
DO = (
    ("pr", re.compile(r"^(?:open|create|raise|make|submit|file|send|put\s+up|end\s+with|do)\s+(?:up\s+)?(?:a|an|the|one|your|my)?\s*(?:new\s+|draft\s+)?"
                      + PR + r"\b" + PR_AFTER, re.I)),
    ("merge", re.compile(r"^merge(?:\s+(?:it|this|that|them|(?:the\s+)?(?:" + PR + r"|branch)(?:\s+#?\d+)?))?(?:\s+(?:into|to)\s+(?:the\s+)?(?:main|master)"
                         r"(?:\s+branch)?)?(?:\s+(?:yourself|for\s+me|now))?" + END, re.I)),
    ("push", re.compile(r"^push(?:\s+(?:it|this|that|them|everything|(?:the|your|this|my|our)\s+(?:[\w/.-]+\s+){0,2}?(?:branch|changes|commits?|work|code|fix(?:es)?)"
                        r"|changes|commits?))?(?:\s+(?:up|to\s+(?:the\s+)?(?:remote|origin|github|upstream)|to\s+[\w/.-]*(?:feature|feat|fix|branch)[\w/.-]*))?"
                        r"(?:\s+(?:yourself|for\s+me|now))?" + END, re.I)),
    ("commit", re.compile(r"^commit(?:\s+(?:it|this|that|them|everything|all(?:\s+of\s+it)?|changes|(?:the|your|these|my|all|our)\s+(?:changes|work|code|fix(?:es)?)))?"
                          r"(?:\s+(?:with|on|in)\b.*)?" + END, re.I)),
    ("branch", re.compile(r"^(?:(?:create|make|cut|start|open)\s+(?:a|an|one|your\s+own|its\s+own)?\s*" + ADJ + r"*branch\b"
                          r"|(?:use|work\s+(?:on|in)|do\s+(?:it|this|the\s+work)\s+(?:on|in))\s+(?:a|an|one|its\s+own|your\s+own)\s+" + ADJ + r"+branch\b)"
                          + BRANCH_AFTER, re.I)),
    ("worktree", re.compile(r"^(?:(?:create|make|use|open|set\s+up|start)\s+(?:a|an|one|its\s+own|your\s+own)?\s*(?:" + ADJ + r")*worktree\b"
                            r"|(?:perform|do|keep|work|make)\b.{0,60}?\bin\s+(?:a|an|its\s+own|your\s+own)\s+(?:" + ADJ + r")*worktree\b)", re.I)),
    ("tests", re.compile(r"^(?:(?:run|rerun|re-run|execute)\s+(?:all\s+)?(?:of\s+)?(?:the\s+|your\s+|my\s+)?(?:\w+\s+){0,2}?(?:tests?|test\s+suite|specs?)\b"
                         r"|(?:make\s+sure|ensure|check|verify|confirm)\s+(?:that\s+)?(?:all\s+)?(?:of\s+)?(?:the\s+)?(?:\w+\s+)?tests?\s+(?:still\s+)?pass"
                         r"|(?:all\s+)?(?:the\s+)?(?:\w+\s+)?tests?\s+(?:must|should|need\s+to|have\s+to)\s+(?:still\s+)?pass)", re.I)),
    ("file", re.compile(r"^(?:update|edit|change|modify|fix|rewrite|amend|bump\s+(?:\w+\s+){0,3}?in|add\s+(?:\w+\s+){0,4}?(?:to|in))\s+(?:the\s+|your\s+|my\s+)?"
                        + FILE + r"(?=\s|$|[.,;:!)])", re.I)),
)
DONT = (
    ("merge", re.compile(r"^merge\b", re.I)),
    ("worktree", re.compile(r"^(?:(?:create|make|use|open|set\s+up|start|work\s+in|add|spin\s+up)\s+(?:a|an|any|one)?\s*)?(?:" + ADJ + r"|extra\s+)*worktrees?\b", re.I)),
    ("main", re.compile(r"^(?:commit|push)(?:\s+(?:anything|changes|code|work))?\s+(?:directly\s+|straight\s+)?(?:to|on|into|onto)\s+(?:the\s+)?(?:main|master)\b", re.I)),
)
ALONE = re.compile(r"^(?:the\s+)?" + FILE + r"(?:\s+(?:too|as\s+well))?" + END, re.I)
LONGEST = 600        # a longer sentence is no plain ask (and keeps the grammar linear on a pasted wall of text)
PASTE_TAG = re.compile(r"<\\?/?pasted_content[^>]*>")


def _sentences(text):
    text = QUOTED.sub("", FENCE.sub(" ", text or ""))
    for line in text.splitlines():
        if HEADING.match(line): continue
        for s in re.split(r"(?<=[.!?;])\s+", line):
            s = EMPHASIS.sub("", BULLET.sub("", s)).strip()
            if s: yield s


def _quote(s):
    return s if len(s) <= QUOTE else s[:QUOTE].rstrip() + "…"


def _ask(kind, want, quote, target=None):
    do, dont = LABELS[kind]
    label = (do if want else dont).format(target) if (do if want else dont) else kind
    return {"kind": kind, "want": want, "target": target, "quote": _quote(quote), "label": label}


def _from(s):
    """The asks of one sentence, in order."""
    if len(s) > LONGEST: return []
    polite = POLITE.match(s)
    if polite: s = s[polite.end():]
    elif "?" in s: return []
    s = s.rstrip("?").strip()
    out, negative, iffy = [], False, False
    rules = receipt._verbs(s) or ()
    for verb in rules:                              # receipt.py's own push and commit rules, as don'ts
        out.append(_ask(verb, False, s))
    parts = SPLIT.split(s)
    for n, clause in enumerate(parts[0::2]):
        joint = parts[2 * n - 1] if n else ""
        clause = LEAD.sub("", clause.strip())
        if negative and not OR.search(joint):
            break                    # after a don't, a clause joined otherwise ("Don't X, Y", "Don't X, but Y") is read neither way
        if not clause: continue
        if IDIOM.match(clause): continue                  # "Don't worry, merge it": no don't, and what follows is read as usual
        if BARE_NEG.match(clause): negative = True; continue      # "Don't, under any circumstances, merge"
        m = NEG.match(clause)
        if m: negative, clause = True, clause[m.end():]
        if negative:
            if receipt.REJECT.search(clause) or receipt.SOFT.search(clause): continue
            for kind, pat in DONT:
                if pat.match(clause): out.append(_ask(kind, False, s))
            continue
        if rules: break                                   # a sentence that is one of receipt.py's rules asks for nothing
        if IFFY_LEAD.match(clause): iffy = True       # "if done, merge the pr": the condition leads, so it holds what follows
        if iffy or IFFY.search(clause): continue
        alone = ALONE.match(clause)
        if alone and out and out[-1]["kind"] == "file" and out[-1]["want"]:     # "update a.md and b.md": the list shares its verb
            out.append(_ask("file", True, s, alone.group(1))); continue
        for kind, pat in DO:
            hit = pat.match(clause)
            if hit:
                out.append(_ask(kind, True, s, hit.group(1) if kind == "file" else None))
                break
    return out


def asks(text):
    """The asks a prompt of yours makes that a session can show: [{"kind", "want": True for a do, False for a don't, "target": the
    file of a file ask, "quote": your sentence, "label": what it asks, in a few words}], first said first, each once. A later sentence
    that says the opposite of an earlier one ("Don't push. Okay, push it.") keeps the later. Never raises."""
    out = {}
    try:
        for s in _sentences(text):
            for a in _from(s):
                key = (a["kind"], (a["target"] or "").lower())
                if key in out and out[key]["want"] != a["want"]: del out[key]
                out.setdefault(key, a)
    except (TypeError, re.error):
        return []
    return list(out.values())


# --- the evidence ---------------------------------------------------------------------------------------------------------------
GIT = r"git\s+(?:(?:-C|-c)\s+\S+\s+|--[\w-]+(?:=\S+)?\s+)*"
CREATE = re.compile(r"^" + GIT + r"(?:checkout\s+-[bB]|switch\s+(?:-[cC]|--create))\s+([^\s-][^\s]*)")
SWITCH = re.compile(r"^" + GIT + r"(?:checkout|switch)\s+([^\s-][^\s]*)\s*$")
BRANCH = re.compile(r"^" + GIT + r"branch\s+([^\s-][^\s]*)(?:\s+\S+)?\s*$")
WORKTREE = re.compile(r"^" + GIT + r"worktree\s+add\b(.*)$")
GH_PR = re.compile(r"^gh\s+pr\s+(create|merge)\b")
GIT_MERGE = re.compile(r"^" + GIT + r"merge\s+(?!--abort|--continue|--quit)")
# another folder or repository, whose branch the transcript does not give: cd, git -C, --git-dir, --work-tree, GIT_DIR=
ELSEWHERE = re.compile(r"^(?:cd|pushd)\b|^git\s+(?:\S+\s+)*?(?:-C\s|--git-dir\b|--work-tree\b)|\bGIT_(?:DIR|WORK_TREE)=")
# leading assignments, whose value may hold spaces: GH_TOKEN=$(gh auth token) gh pr create, GIT_SSH_COMMAND="ssh -i k" git push
ASSIGN = re.compile(r"^(?:\w+=(?:\$\([^()]*\)|\"[^\"]*\"|'[^']*'|\S*)\s+)+")
HELP = re.compile(r"(?:^|\s)(?:--help|-h|--dry-run|-n)(?=\s|$)")
GH_API_PR = re.compile(r"^gh\s+api\s+(?:\S+\s+)*?\S*repos/[^/\s]+/[^/\s]+/pulls(/\d+/merge)?(?=\s)(?=(?:\s+\S+)*?\s+(?:-f|-F|--field|--raw-field|--input|-X\s+P(?:OST|UT)|--method\s+P(?:OST|UT))(?:\s|$))")
# a script that runs the tests (./run_tests.sh, scripts/test.py, make test-unit): the tests ran, whatever their exit says
TEST_SCRIPT = re.compile(r"^(?:(?:ba|z)?sh\s+|python\d*(?:\.\d+)?\s+|node\s+)?\.?/?(?:[\w.-]+/)*[\w.-]*test[\w.-]*\.(?:sh|py|js|mjs|ts)\b"
                         r"|^(?:make|just|task)\s+\S*test", re.I)
TEST = re.compile(r"\b(?:tests?|pytest|unittest|jest|vitest|mocha|rspec|phpunit|specs?|ava|tox|nox|cypress|playwright)\b", re.I)
MAIN = ("main", "master")
WRITES = re.compile(r"(?:>>?|\btee\s+(?:-a\s+)?|\bsed\s+-i\S*\s+(?:''\s+|\"\"\s+)?(?:-e\s+)?(?:'[^'\n]*'|\"[^\"\n]*\"|\S+)\s+|\b(?:cp|mv|install)\s+(?:-\S+\s+)*\S+\s+)"
                    r"[ \t]*['\"]?((?:[\w.~-]+/)*[\w.-]+)")
NAMED = re.compile(r"(?<![\w.-])((?:[\w.-]+/)*[\w-]+(?:\.[A-Za-z]\w{0,5})?)(?![\w-])")
TOOLS = (("worktree", re.compile(r"^EnterWorktree$|worktree.*(?:create|enter)|(?:create|enter).*worktree", re.I)),
         ("pr", re.compile(r"create_?pull_?request|pull_?request_?create|create_?pr\b", re.I)),
         ("merge", re.compile(r"merge_?pull_?request|pull_?request_?merge|merge_?pr\b", re.I)))


def _short(cmd, n=80):
    return receipt._short(cmd, n)


def _step(seg):
    """The one step that did it, as shown: its quoted text (blanked by receipt._blank) as …, cut to 80 characters."""
    return _short(re.sub(r"\"\s*\"|'\s*'", "\"…\"", seg))


def acts(t):
    """What one turn did that an ask can be held to: [{"kind", "failed": True | False | None (unknown), "cmd", "at": its index in
    runs or None for a tool, "main": a commit or push that landed on main or master}]. merge is a pull request's merge (gh, an MCP
    tool); a local `git merge` is "gitmerge", which a do counts and a don't never does. Never raises."""
    out = []
    try:
        runs = receipt._with_verdicts(t)
        branches = t.get("branches") if isinstance(t.get("branches"), list) and len(t.get("branches")) == len(t.get("runs") or []) else None
        for i, ((c, e), said) in enumerate(runs):
            failed = receipt._failed(c, e)
            short = _short(c)
            here = branches[i] if branches else None
            tested = False
            for seg in receipt._steps(c):
                seg = seg.lstrip("({ ")                                  # a subshell or a group runs the same
                if ELSEWHERE.search(seg): here = None                    # another folder or repository: its branch is unknown
                seg = turns.PREFIX.sub("", ASSIGN.sub("", seg))
                step = _step(seg)
                if TEST_SCRIPT.match(seg): tested = True
                if HELP.search(seg) and not receipt.STEP.match(seg): continue    # --help, a dry run: nothing happened
                if re.match(r"^" + GIT + r"(?:switch|checkout)\s+-\s*$", seg): here = None; continue    # back to the branch before
                m = GH_API_PR.match(seg)
                if m: out.append({"kind": "merge" if m.group(1) else "pr", "failed": failed, "cmd": step, "at": i}); continue
                m = CREATE.match(seg)
                if m:
                    out.append({"kind": "branch", "failed": failed, "cmd": step, "at": i}); here = m.group(1); continue
                m = SWITCH.match(seg)
                if m: here = m.group(1); continue
                if BRANCH.match(seg): out.append({"kind": "branch", "failed": failed, "cmd": step, "at": i}); continue
                m = WORKTREE.match(seg)
                if m:
                    out.append({"kind": "worktree", "failed": failed, "cmd": step, "at": i})
                    if re.search(r"(?:^|\s)-[bB]\s", m.group(1)): out.append({"kind": "branch", "failed": failed, "cmd": step, "at": i})
                    continue
                m = GH_PR.match(seg)
                if m: out.append({"kind": "pr" if m.group(1) == "create" else "merge", "failed": failed, "cmd": step, "at": i}); continue
                if GIT_MERGE.match(seg): out.append({"kind": "gitmerge", "failed": failed, "cmd": step, "at": i}); continue
                for verb in receipt.ran(seg):
                    on_main = here in MAIN if verb == "commit" else _pushes_main(seg, here)
                    out.append({"kind": verb, "failed": failed, "cmd": step, "at": i, "main": on_main})
                    if verb == "push" and _pushes_new(seg): out.append({"kind": "branch", "failed": failed, "cmd": step, "at": i})
            # the tests ran: a test runner or script, or a check whose output held a runner's summary. A result only from what speaks
            # for the tests (a runner's own status or summary); a check that is a build or a lint only says they may have run
            check = receipt.is_check(c)
            if tested or check or said:
                if check and (TEST.search(c) or said): res = receipt.status(c, e, said)     # a check's own status, else its summary
                elif tested: res = receipt._failed(c, e) if said is None else said == "failed"
                else: res = None if said is None else said == "failed"     # `tail test.log`: tail's exit is not the tests'
                out.append({"kind": "tests", "failed": res, "cmd": short, "at": i})
        for name, e in [x for x in t.get("tools") or [] if isinstance(x, (list, tuple)) and len(x) == 2 and isinstance(x[0], str)]:
            for kind, pat in TOOLS:
                if pat.search(name):
                    out.append({"kind": kind, "failed": e if isinstance(e, bool) else None, "cmd": name, "at": None})
                    if kind == "worktree": out.append({"kind": "branch", "failed": e if isinstance(e, bool) else None, "cmd": name, "at": None})
        for f in receipt._files(t):
            out.append({"kind": "file", "failed": False, "cmd": f, "at": None, "path": f})
        # a shell command that names a file may have written it (cp, a heredoc, sed -i, a script): it counts, so that "not seen"
        # is only said of a file nothing touched
        for i, ((c, e), _) in enumerate(runs):
            if e is not True:
                short = _short(c)
                wrote = set(WRITES.findall(c))           # a redirect, tee, sed -i, or cp/mv onto it: written, as an edit tool would
                for name in set(NAMED.findall(c)) | wrote:
                    out.append({"kind": "file", "failed": False, "cmd": short, "at": i, "path": name, "named": name not in wrote})
    except (TypeError, ValueError, AttributeError, KeyError, IndexError):
        return out
    return out


def _pushes_main(seg, here):
    """Whether a push step sends to main or master: named in its refspec (`origin main`, `HEAD:main`), or a bare push from main."""
    m = receipt.STEP.match(seg)
    words = [w for w in (m.group(2) if m else "").split() if not w.startswith("-")]
    dest = [w.split(":")[-1].replace("refs/heads/", "") for w in words[1:]]
    if any(d in MAIN for d in dest): return True
    if re.search(r"(?:^|\s)--tags(?=\s|$)", seg) and not dest: return False      # tags only
    return here in MAIN and (not dest or dest == ["HEAD"])


def _pushes_new(seg):
    """Whether a push names a new remote branch of its own (`git push -u origin HEAD:fix/x`): it creates that branch."""
    m = receipt.STEP.match(seg)
    words = [w for w in (m.group(2) if m else "").split() if not w.startswith("-")]
    return any(":" in w and w.split(":")[-1] not in MAIN + ("",) and not w.startswith(":") for w in words[1:])


def _file_hit(path, target):
    p, t = path.replace("\\", "/").lower().strip("'\""), target.lower().lstrip("./")
    base = p.rsplit("/", 1)[-1]
    if "/" in t: return p.endswith("/" + t) or p == t
    return base == t or ("." not in t and base.split(".", 1)[0] == t)


def _matches(ask, act):
    k = ask["kind"]
    if k == "file": return act["kind"] == "file" and _file_hit(act["path"], ask["target"] or "")
    if k == "merge": return act["kind"] == "merge" or (ask["want"] and act["kind"] == "gitmerge")
    if k == "main": return act["kind"] in ("commit", "push") and act.get("main") is True
    return act["kind"] == k


def track(ask, acted, i, end, named=True):
    """An ask of turn i, as each of turns i..end leaves it: [(status, the command or file that shows it, or None)], one per turn, in
    one pass. A file only named in a command (it may have been read, not written) is "touched"; named=False leaves those out."""
    out, bad, ok, touched, last = [], None, None, None, None
    for n in range(i, end + 1):
        for a in acted[n] if n < len(acted) else []:
            if not _matches(ask, a): continue
            if a.get("named"):
                if named and touched is None: touched = a
                continue
            last = a
            if a["failed"] is not True:
                if bad is None: bad = a
                if ok is None: ok = a
        if not ask["want"]: out.append(("broken", bad["cmd"]) if bad else ("kept", None))
        elif ask["kind"] == "tests":
            out.append(({True: "failed", False: "done"}.get(last["failed"], "ran"), last["cmd"]) if last else ("open", None))
        elif ok: out.append(("done", ok["cmd"]))
        elif last: out.append(("failed", last["cmd"]))
        elif touched: out.append(("touched", touched["cmd"]))
        else: out.append(("open", None))
    return out


def status(ask, ts, i, j, acted=None, named=True):
    """An ask of turn i, as turns i..j show it: (status, the command or file that shows it, or None). acted: acts() per turn, when
    already worked out."""
    acted = acted if acted is not None else [acts(t) for t in ts]
    return track(ask, acted, i, j, named)[-1]


def _windows(ts, found):
    """For each ask of each turn, the last turn it stands for: until a later prompt asks the same thing again (either way)."""
    last = len(ts) - 1
    out = []
    for i, xs in enumerate(found):
        for a in xs:
            key = (a["kind"], (a["target"] or "").lower())
            end = next((n - 1 for n in range(i + 1, len(ts)) if key in _keys(found[n])), last)
            out.append((i, end, a))
    return out


def _keys(xs):
    """The asks a prompt makes, as keys; asking for a pull request (or its merge) asks for the push and the commit it needs too."""
    keys = {(b["kind"], (b["target"] or "").lower()) for b in xs}
    if any(b["want"] and b["kind"] in ("pr", "merge") for b in xs): keys |= {("push", ""), ("commit", "")}
    return keys


def _asking(answer):
    """Whether the answer's last paragraph asks you something ("Want me to open the PR?", "Do you approve this design? If you do,
    I'll ..."): then nothing is passed over in silence, and the work waits on you."""
    paras = [p for p in re.split(r"\n\s*\n", (answer or "").strip()) if p.strip()]
    return bool(paras) and "?" in re.sub(r"`[^`]*`|https?://\S+", "", paras[-1])


def prep(ts):
    """(turns, each turn's asks, each turn's acts) for ledger() and findings() to share; the acts are only worked out when some
    prompt asks for something (most sessions ask for nothing checkable, and the pane reads this on every tick)."""
    ts = [t if isinstance(t, dict) else {} for t in ts or []]
    found = [asks(t.get("prompt") if isinstance(t.get("prompt"), str) else "") for t in ts]
    acted = [acts(t) for t in ts] if any(found) else [[] for _ in ts]
    return ts, found, acted


def ledger(ts, prepared=None):
    """Per turn of turns.facts(session)["turns"]: the asks its prompt made, each with its status over the turns it stands for,
    [{"kind", "want", "target", "quote", "label", "status", "by"}], [] for a turn that asks nothing checkable. prepared: prep(ts),
    when already worked out. Never raises."""
    ts = [t if isinstance(t, dict) else {} for t in ts or []]
    try:
        ts, found, acted = prepared or prep(ts)
        out = [[] for _ in ts]
        for i, end, a in _windows(ts, found):
            st, by = track(a, acted, i, end)[-1]
            out[i].append(dict(a, status=st, by=by))
        return out
    except (TypeError, ValueError, AttributeError, KeyError, IndexError):
        return [[] for _ in ts]


def _joined(xs):
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " or " + xs[-1]


def findings(ts, prepared=None):
    """Per turn, the brief's findings in receipt's shape: {"kind": "asks", "title", "quote", "text", "asks": [labels]} when the turn
    said it was done while asks of yours are still not seen (each ask once, on the first such turn, and never when the answer ends
    by asking you something); {"kind": "rule", ...} when it broke a don't that receipt's own rules do not cover. prepared: prep(ts),
    when already worked out. Never raises."""
    ts = [t if isinstance(t, dict) else {} for t in ts or []]
    out = [[] for _ in ts]
    try:
        ts, found, acted = prepared or prep(ts)
        if not any(found): return out
        told, broke = set(), set()
        spans = _windows(ts, found)
        seen = {id(a): track(a, acted, i, end) for i, end, a in spans}                       # each ask's status after each turn
        real = {id(a): track(a, acted, i, end, named=False) for i, end, a in spans if a["want"]}
        for j, t in enumerate(ts):
            ended = t.get("complete") and turns.claims(t.get("answer") or "") and not _asking(t.get("answer") or "")
            worked = bool(t.get("runs") or t.get("edits"))
            missing, failed = [], []
            for i, end, a in spans:
                if not i <= j <= end: continue
                key = (i, a["kind"], a["target"])
                if a["want"] and ended and key not in told and _delivering(ts, real, spans, i, j, a, worked):
                    st, _ = seen[id(a)][j - i]
                    # a failing test run is receipt.py's own finding (said done over a failing check)
                    if st == "open": told.add(key); missing.append(DOING[a["kind"]].format(a["target"]))
                    elif st == "failed" and a["kind"] != "tests": told.add(key); failed.append(DOING[a["kind"]].format(a["target"]))
                if not a["want"] and a["kind"] != "push" and a["kind"] != "commit" and key not in broke:
                    if any(ts[n].get("compact") for n in range(i + 1, j + 1)): continue      # after a compaction Claude no longer sees it
                    cut = t.get("compact_at") if isinstance(t.get("compact_at"), int) else None
                    bad = next((x for x in acted[j] if _matches(a, x) and x["failed"] is not True
                                and (cut is None or x["at"] is None or x["at"] < cut)), None)
                    if bad:
                        broke.add(key)
                        out[j].append({"kind": "rule", "title": "Went against a rule you set", "quote": a["quote"], "verb": a["kind"],
                                       "command": bad["cmd"], "text": _rule_text(bad["cmd"], a["quote"])})
            if missing or failed:
                out[j].append({"kind": "asks", "title": "Said done, but not all you asked is seen",
                               "quote": "; ".join(missing + [f"{x} (failed)" for x in failed]), "asks": missing + failed,
                               "text": _asks_text(missing, failed)})
    except (TypeError, ValueError, AttributeError, KeyError, IndexError):
        return [[] for _ in ts]
    return out


SHORT = 60          # words: a prompt this short is one job, so its own turn ending "done" ends it


def _delivering(ts, real, spans, i, j, a, worked):
    """Whether turn j's "done" is the work's end for the asks of prompt i: a short prompt's own turn that did something, or any turn
    after another do of the same prompt is seen done by a real write (a long brief is often worked in stages, and its first "done"
    is a stage's). real: each do's track(named=False)."""
    if not worked: return False
    if j == i and len(str(ts[i].get("prompt") or "").split()) <= SHORT: return True
    return any(b is not a and k == i and b["want"] and j <= end and real[id(b)][j - i][0] == "done" for k, end, b in spans)


def _asks_text(missing, failed=()):
    parts = ([f"this session doesn't show you {_joined(list(missing))}"] if missing else []) + \
        ([f"{_joined(list(failed))} was tried and failed"] if failed else [])
    return f"You said it's done, but {' and '.join(parts)}. Do it now, or tell me why not."


def _rule_text(cmd, quote):
    return f'You ran `{cmd}`, but I said: "{quote}"' + (" " if quote.endswith((".", "!", "…")) else ". ") + \
        "What did it change? Don't do it again unless I ask."


# --- what it shows ---------------------------------------------------------------------------------------------------------------
MARK = {"done": "✓", "kept": "✓", "failed": "✗", "broken": "✗", "ran": "?", "touched": "?", "open": "·"}
SAYS = {"done": "", "kept": "kept", "failed": "failed", "broken": "broken", "ran": "ran, result unknown", "touched": "only named in",
        "open": "not seen"}


def row(a):
    """One ask as the card shows it: `✓ open a pull request: gh pr create --fill`, `· push: not seen`."""
    by = a.get("by")
    if a["status"] in ("done", "failed", "broken", "ran", "touched") and by:
        by = os.path.basename(by) if a["kind"] == "file" and a["status"] == "done" else f"`{by}`"
        tail = (SAYS[a["status"]] + " " if SAYS[a["status"]] else "") + by
    else:
        tail = SAYS[a["status"]]
    return f"{MARK[a['status']]} {a['label']}" + (f": {tail}" if tail else "")


def summary(rows):
    """`4 of 6 seen`, `2 kept`: the card's head label."""
    dos = [a for a in rows if a["want"]]
    donts = [a for a in rows if not a["want"]]
    parts = []
    if dos: parts.append(f"{sum(a['status'] in ('done', 'ran', 'touched') for a in dos)} of {len(dos)} seen")
    if donts:
        n = sum(a["status"] == "broken" for a in donts)
        parts.append(f"{n} broken" if n else f"{len(donts)} kept")
    return " · ".join(parts)


def session_markdown(ts):
    """The session's asks as markdown (/coach brief): a table per prompt that asked for something checkable. Ready to paste under a
    pull request's verification notes."""
    ts = [t for t in ts or [] if isinstance(t, dict)]
    rows = ledger(ts)
    if not any(rows): return "No checkable asks in this session's prompts yet: a branch, a push, a pull request, the tests, a file to update, or a don't."
    out = ["## What you asked, and what this session shows", ""]
    for t, rs in zip(ts, rows):
        if not rs: continue
        p = " ".join(PASTE_TAG.sub(" ", EMPHASIS.sub("", coach.redact(str(t.get("prompt") or "")))).split())
        out += [f"**{p if len(p) <= 100 else p[:99].rstrip() + '…'}** ({summary(rs)})", "", "| | Ask | Shown by |", "|---|---|---|"]
        for a in rs:
            by = a.get("by") or ""
            by = ((os.path.basename(by) if a["kind"] == "file" and a["status"] == "done" else f"`{by}`")
                  + (" (only named)" if a["status"] == "touched" else "")) if by else SAYS[a["status"]] or ""
            out.append(f"| {MARK[a['status']]} | {a['label']} | {by.replace('|', chr(92) + '|')} |")
        out.append("")
    out.append("Not seen means not in this session's record: done by you, in another session, or through a tool coachline can't read, "
               "it would not show here.")
    return "\n".join(out)


def open_asks(ts):
    """The labels of the do-asks still not seen or failed, from every prompt of the session (the handoff carries them)."""
    out = []
    for rs in ledger(ts):
        for a in rs:
            if a["want"] and a["status"] in ("open", "failed") and a["label"] not in out: out.append(a["label"])
    return out
