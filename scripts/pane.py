"""pane.py - the coachline panel for Claude Code's own pane (hooks/coachline.tsx): one tick, no drawing.

  python pane.py --json --session ID [--width N]   this thread's state as JSON; queues Claude's analysis when it is on
                                                   (--width 0: lines unwrapped, for a pane that wraps them itself)
  python pane.py --enhance KEY [--session ID]      ask Claude about one prompt now (the pane's Analyse button)
  python pane.py --rewrite [--session ID] [--project DIR]   hold rewrite: the draft on stdin -> Claude's better version (JSON)
  python pane.py --handoff [--session ID] [--project DIR] [--copy]   a next-session prompt of this thread (JSON); --copy copies it
  python pane.py --receipt [--session ID] [--project DIR]   the session's receipt in plain text (/coach receipt)
  python pane.py --brief [--session ID] [--project DIR]     what you asked and what the session shows, as markdown (/coach brief)
  python pane.py --proof --session ID [--project DIR]   the done check of the last turn (JSON or null); the turn.complete event's
                                                   {answer, aborted} on stdin
  python pane.py --install SLUG                    install a skill Claude drafted (the pane's Install button)
  python pane.py --mark dismissed|adopted ID       hide a web suggestion for good, or note that you use it (the pane's buttons)
  python pane.py --research KEY [--session ID]     search the web again for one analysed prompt (the pane's Look again button)

Each call is a fresh process, so what watch.py keeps in memory between frames (which prompts were sent, when the history review is
next due) is kept in ~/.claude/coach/pane-<session>.json. When a standalone panel (watch.py) is open, it does the background work.
"""
import argparse, json, os, re, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coach, discover, drafts, library, review, stackinfo, watch

LOCK_SECONDS = 30   # a tick holding the lock longer than this died; the next one takes over


def ui_path(session):
    return os.path.join(coach.STATE, "pane-" + (re.sub(r"[^0-9A-Za-z-]", "", session or "")[:64] or "none") + ".json")


def load_ui(session):
    ui = watch.new_ui()
    try:
        with open(ui_path(session), encoding="utf-8") as f: d = json.load(f)
        ui["pending"] = {str(k): float(t) for k, t in d.get("pending", {}).items()}
        ui["tried"] = set(map(str, d.get("tried", [])))
        ui["review_after"] = float(d.get("review_after", 0.0))
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return ui


def save_ui(session, ui):
    try:
        coach.write_json(ui_path(session), {"pending": ui["pending"], "tried": sorted(ui["tried"]), "review_after": ui["review_after"]})
    except OSError:
        pass


def lock_path(session):
    return ui_path(session)[:-len(".json")] + ".lock"


def take_lock(session):
    """True when this tick may do the background work for `session`: no other pane.py for it is mid-tick. Two overlapping ticks would
    both read the saved state before either wrote it, and send the same prompt twice."""
    p = lock_path(session)
    for _ in range(2):
        try:
            os.makedirs(coach.STATE, exist_ok=True)
            os.close(os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)); return True
        except FileExistsError:
            try:
                if time.time() - os.path.getmtime(p) < LOCK_SECONDS: return False
                os.remove(p)
            except OSError: return False
        except OSError:
            return False
    return False


def standalone_shows(session):
    """A standalone panel (watch.py) is open on this session, so it does the background work. One on another session does not."""
    if not coach.panel_alive(): return False
    try:
        with open(os.path.join(coach.STATE, "watch.session"), encoding="utf-8") as f: shown = f.read().strip()
    except OSError:
        return True                                     # a panel too old to say which session it shows: leave the work to it
    return shown in ("", session)


UNWRAPPED = 10 ** 6                    # --width 0: one line per paragraph; the Claude Code pane wraps each to its own width


LIBRARY_SHOWN = 50


def tick(session, width=80, io=None, now=None, project=None):
    work = coach.auto_open_on()                         # auto-open off: the pane never shows, so nothing is sent and no notice used up
    st = watch.build(coach.HIST, session=session, notice=work, folder=project)
    ui = load_ui(session)
    if work and not standalone_shows(session) and take_lock(session):
        try:
            ui = load_ui(session)                       # what the tick before ours saved
            watch.autopilot(st, ui, io=io, now=now)
            save_ui(session, ui)
        finally:
            try: os.remove(lock_path(session))
            except OSError: pass
    iw = UNWRAPPED if width <= 0 else max(20, min(width, watch.MAX_WIDTH) - 4)
    entries = []
    for i, e in enumerate(st["entries"]):
        state, glyph, _kind, words = watch.status(e, st, ui)
        entries.append({"key": e["key"], "stamp": watch.stamp(e["ts"]), "glyph": glyph, "state": state, "words": words,
                        "text": e["text"], "after": e["after"], "lines": [list(l) for l in watch.card_lines(st, ui, i, e, iw, acts=True)]})
    unsent = None
    hist = coach.load_full(coach.HIST)
    sent = [r for r in hist if r[3] == st["session"]] if st["session"] else []
    d = drafts.pending(st["session"], max(r[0] for r in sent) if sent else None, [r[2] for r in sent]) if st["session"] else None
    if d:
        e = dict(watch.entry_for(float(d.get("ts", 0)), "", d.get("text", ""), None, {"advice": d["advice"]}, {}, "unsent"), unsent=True)
        state, glyph, _kind, words = watch.status(e, st, ui)
        unsent = {"key": e["key"], "stamp": watch.stamp(e["ts"]), "glyph": glyph, "state": state, "words": words, "text": e["text"],
                  "after": e["after"], "lines": [list(l) for l in watch.card_lines(st, ui, len(st["entries"]) - 1, e, iw, acts=True)]}
    skill = next((x["slug"] for x in st["insights"] if x.get("slug")), None)
    handoffs = None
    if project and st["session"] and not st["entries"] and not sent:   # a new session: a resumed one has prompts
        import handoff
        handoffs = {"continue": [{"id": r["id"], "date": handoff.day(r["ts"]), "goal": r["goal"], "text": r["text"]} for r in handoff.recent(project)],
                    "suggest": handoff.suggestion(project), "offer": handoff.offer(st["session"], project, hist)}
    import turns
    cmd = stackinfo.check(turns.project(turns.facts(session), project))
    check = {"command": cmd, "line": stackinfo.check_line(cmd)}
    proof = st["entries"][-1].get("proof") if st["entries"] else None
    import wasted
    try: waste = wasted.line(hist, now)
    except (OSError, ValueError, TypeError, KeyError, AttributeError): waste = None     # evidence is a bonus: never fail the pane over it
    return {"ai": st["ai"], "hold": hold_for(project), "check": check, "proof": proof, "wasted": waste, "research": coach.research_on(), "researching": discover.researching(session), "auto_open": coach.auto_open_on(), "hints": coach.hints_on(), "session": st["session"], "entries": entries, "unsent": unsent, "handoffs": handoffs,
            "patterns": watch.pattern_texts(st), "skill": skill, "notice": st["notice"],
            "library": [{k: e[k] for k in ("id", "text", "uses")} for e in library.entries(library.scope(project))[:LIBRARY_SHOWN]]}


def hold_for(project=None):
    """The hold mode in effect here. 'rewrite' is its own opt-in to Claude on each prompt, whatever panel AI (the automatic analysis) is
    set to; only a project in llm-off.txt, which never reaches Claude, holds vague prompts instead."""
    m = coach.hold_mode()
    # no project named: the folder this runs in, which is the session's (the pane module runs pane.py there)
    if m == "rewrite" and coach.llm_off(project or os.getcwd()): return "vague"
    return m


def draft_check(draft, project=None, session=None):
    """The project's check for a draft that does not say how to check yet, else None. Reads only the cached turn facts, never the
    transcript: Enter must not wait on it."""
    import turns
    cmd = stackinfo.check(turns.project(turns.cached(session) if session else None, project))
    return None if not cmd or stackinfo.says_check(draft, cmd) else cmd


def score(draft, project=None, session=None):
    """The hint under the prompt box for a draft being typed, a saved prompt like it, and the project's check: local only, no lock,
    no state."""
    words = len(coach.body(draft).split())
    command = draft.lstrip()[:1] in ("!", "#") or coach.BUILTIN.match(draft.strip())   # a shell line, a memory note, a setting
    mode = hold_for(project)
    if not words or command or not coach.hints_on():
        return {"meter": None, "hint": None, "words": 0, "hold": False, "match": None, "mode": mode, "check": None}
    return {"meter": watch.meter(draft), "hint": coach.hint_for(draft, beginner=coach.level() == "beginner"), "words": words,
            "hold": mode == "vague", "match": library.match(draft, library.scope(project)), "mode": mode,   # hold rides with the draft
            "check": draft_check(draft, project, session) if words >= 3 else None}


def main(argv):
    ap = argparse.ArgumentParser(description="coachline panel state for the Claude Code pane")
    ap.add_argument("--json", action="store_true"); ap.add_argument("--session"); ap.add_argument("--width", type=int, default=80)
    ap.add_argument("--enhance", metavar="KEY"); ap.add_argument("--install", metavar="SLUG")
    ap.add_argument("--mark", nargs=2, metavar=("STATUS", "ID")); ap.add_argument("--research", metavar="KEY")
    ap.add_argument("--outcome", choices=("aborted", "next", "done"), help="from the pane module: a turn you interrupted (the prompt on stdin), "
                    "your next prompt ({prev, text} JSON on stdin), or a turn that ended normally ({text, project}); recorded locally, nothing "
                    "is printed or sent")
    ap.add_argument("--rewrite", action="store_true", help="hold rewrite: the draft on stdin -> Claude's better version as JSON {after, advice}, "
                    "saved for the pane; refused unless hold rewrite is on here")
    ap.add_argument("--score", action="store_true", help="the draft on stdin -> its meter and hint as JSON (nothing is saved or sent)")
    ap.add_argument("--project", help="with --score, --rewrite or --json: the session's folder, for its saved prompts")
    ap.add_argument("--handoff", action="store_true", help="write a next-session prompt of --session (default: this folder's newest "
                    "session) and print it as JSON; --copy also puts it on the clipboard")
    ap.add_argument("--copy", action="store_true", help="with --handoff: copy the handoff's text")
    ap.add_argument("--proof", action="store_true", help="the done check of --session's last turn as JSON (or null); the turn.complete "
                    "event's {answer, aborted} on stdin, else read from the transcript")
    ap.add_argument("--receipt", action="store_true", help="the receipt of --session (default: this folder's newest session): what each "
                    "turn edited, checked, committed and pushed, and what went against your rules (read locally, nothing is sent)")
    ap.add_argument("--brief", action="store_true", help="the asks of --session (default: this folder's newest session) that a "
                    "session can show, and what it shows, as markdown (read locally, nothing is sent)")
    ap.add_argument("--acted", nargs=2, metavar=("KEY", "use|copy"), help="the pane's Use or Copy of a prompt's analysis (counted in /coach doctor)")
    ap.add_argument("--library", nargs=2, metavar=("used|forget", "ID"), help="a saved prompt was used from the Library, or is to be forgotten")
    a = ap.parse_args(argv)
    if a.acted:
        key, event = a.acted
        if event not in coach.ACTED: print("event must be use or copy", file=sys.stderr); return 2
        coach.log_acted(key, event); return 0
    if a.library:
        what, i = a.library
        if what not in ("used", "forget"): print("usage: pane.py --library used|forget ID", file=sys.stderr); return 2
        try: return 0 if (library.used(i) if what == "used" else library.forget(i)) else 1
        except OSError: return 1                              # Windows: another tab holds the file this instant
    if a.outcome:
        raw = sys.stdin.buffer.read().decode("utf-8", "replace")
        try:
            if a.outcome == "aborted": coach.record_outcome("aborted", raw)
            else:
                d = json.loads(raw)
                if not isinstance(d, dict): return 0
                if a.outcome == "done": library.candidate(str(d.get("text", "")), str(d.get("project", "")))
                else:
                    try:                                      # one failing must not skip the other
                        if coach.is_correction(str(d.get("text", ""))): coach.record_outcome("corrected", str(d.get("prev", "")))
                    finally:
                        library.followup(str(d.get("text", "")), prev=str(d.get("prev", "")), project=d.get("project"))
        except (ValueError, OSError): pass                    # evidence is a bonus: never fail the pane over it
        return 0
    if a.proof:
        import turns
        try: ev = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace") or "{}")
        except ValueError: ev = None
        if not isinstance(ev, dict) or not a.session: sys.stdout.write("null"); return 0
        answer = ev.get("answer") if isinstance(ev.get("answer"), str) else None
        pr = turns.proof(a.session, a.project or os.getcwd(), answer, bool(ev.get("aborted")))
        if not pr:                                            # no done check: the receipt's finding, if the turn has one
            import receipt
            pr = receipt.newest(a.session, answer, bool(ev.get("aborted")))
        if pr and pr.get("kind", "failed") == "failed":       # said done unproven, or over a failing check: a wasted turn
            try: coach.record_outcome("unproven", pr["prompt"], key=pr["key"])     # once per turn, however often asked
            except (ValueError, OSError): pass
        sys.stdout.write(json.dumps(pr)); return 0
    if a.receipt or a.brief:
        import brief, receipt, turns
        folder = a.project or os.getcwd()
        session = a.session or next((r[3] for r in reversed(coach.load_full(coach.HIST)) if r[1] == folder and r[3]), "")
        ts = turns.facts(session)["turns"] if session else []
        sys.stdout.write((brief.session_markdown(ts) if a.brief else receipt.session_text(ts)) + "\n"); return 0
    if a.handoff:
        import handoff
        folder = a.project or os.getcwd()
        session = a.session or next((r[3] for r in reversed(coach.load_full(coach.HIST)) if r[1] == folder and r[3]), "")
        if not session: print("no session in this folder to hand off", file=sys.stderr); return 1
        try: rec = handoff.make(session, folder)
        except (RuntimeError, OSError) as e: print(str(e)[:160] or "the handoff failed", file=sys.stderr); return 1
        if a.copy: rec["copied"] = bool(coach.copy_text(rec["text"]))
        sys.stdout.write(json.dumps(rec)); return 0
    if a.rewrite:
        draft = sys.stdin.buffer.read().decode("utf-8", "replace")
        if hold_for(a.project) != "rewrite": print("rewrite is off here", file=sys.stderr); return 1
        if not draft.strip(): print("nothing to rewrite", file=sys.stderr); return 1
        import drafts
        try: sys.stdout.write(json.dumps(drafts.rewrite(draft, a.session or "", a.project))); return 0
        except (RuntimeError, ValueError, OSError) as e: print(str(e)[:120] or "the rewrite failed", file=sys.stderr); return 1
    if a.score:
        # bytes in, ASCII out: right whatever the console code page (cp1252 on Windows), and JSON.parse reads the escapes
        sys.stdout.write(json.dumps(score(sys.stdin.buffer.read().decode("utf-8", "replace"), a.project, a.session))); return 0
    if a.enhance:
        coach.spawn_key(a.enhance)
        if a.session:                                   # so the pane shows it as being analysed, and the autopilot does not send it again
            ui = load_ui(a.session); ui["pending"][a.enhance] = time.time(); ui["tried"].add(a.enhance); save_ui(a.session, ui)
        print("asking Claude in the background (about 20 seconds)"); return 0
    if a.install:
        ok, msg = review.install_skill(a.install); print(msg); return 0 if ok else 1
    if a.mark:
        import memory
        status, iid = a.mark
        if status not in memory.STATUSES: print("status must be dismissed or adopted", file=sys.stderr); return 2
        if not memory.mark(iid, status): print("could not save that choice", file=sys.stderr); return 1
        print("hidden: it will not be suggested again" if status == "dismissed" else "noted: it will not be suggested again"); return 0
    if a.research:
        why = discover.research_refusal(a.research)
        if why: print(why, file=sys.stderr); return 1
        coach.spawn_research(a.research)
        print("searching the web for this task in the background (up to ~4 minutes)"); return 0
    if a.json and a.session:
        sys.stdout.write(json.dumps(tick(a.session, a.width, project=a.project), ensure_ascii=False)); return 0
    ap.print_help(); return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
