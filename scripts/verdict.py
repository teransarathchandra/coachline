"""verdict.py - pass or fail from a test runner's own summary in a command's output.

A command's exit status often says nothing about its tests: `pytest | tail -5` exits with tail's status, and `a; b` with b's. The
runner's summary line still says what happened, and `tail` keeps it. This reads the last summary of each runner it knows (unittest,
pytest, bun and `claude plugin test`, jest, vitest, mocha, go test, cargo test, rspec) and gives "failed" when any says a test failed,
"passed" when every one it found passed, else None. Only summaries: a typecheck's or a linter's errors are not read, so a project's
standing type errors never become a failed check. Only the output's end is read, where runners print their summary. Never raises.
"""
import re

TAIL = 6000          # the end of the output, where every runner it knows prints its summary

# (runner, line pattern, failed(match)): the last match of each runner decides it. Each pattern is a whole summary line, never a
# word in a log ("FAILED" alone, "ok" alone), so a command that only prints those words gets no verdict
_N = r"[1-9]\d*"
SUMMARIES = (
    # unittest: "FAILED (failures=2, errors=1)" alone is enough; "OK" only after its "Ran N tests in" line
    ("unittest", re.compile(r"^FAILED \((?:failures|errors|unexpected successes)=\d+[^)\n]*\)\s*$", re.M), lambda m: True),
    ("unittest", re.compile(r"^Ran \d+ tests? in [\d.]+s[ \t]*\n(?:[ \t]*\n)*(OK|FAILED)\b[^\n]*$", re.M), lambda m: m.group(1) == "FAILED"),
    # pytest: "=== 2 failed, 10 passed in 1.20s ===", "10 passed, 1 skipped in 0.5s" (-q)
    ("pytest", re.compile(r"^=*[ \t]*(?:\d+ (?:passed|failed|errors?|skipped|xfailed|xpassed|deselected|warnings?)(?:, )?)+ in [\d.]+s\b.*$", re.M),
     lambda m: bool(re.search(r"\b" + _N + r" (?:failed|errors?)\b", m.group(0)))),
    # bun test, which `claude plugin test` runs: " 97 pass" then " 0 fail" on lines of their own
    ("bun", re.compile(r"^[ \t]*(\d+) pass[ \t]*\n[ \t]*(\d+) fail[ \t]*$", re.M), lambda m: m.group(2) != "0"),
    # jest "Tests:       1 failed, 12 passed, 13 total"; vitest "      Tests  1 failed | 12 passed (13)"
    ("jest", re.compile(r"^[ \t]*Tests:?[ \t]+(?:\d+ \w+(?:,[ \t]*|[ \t]*\|[ \t]*))*\d+ (?:passed|failed)\b.*$", re.M),
     lambda m: bool(re.search(r"\b" + _N + r" failed\b", m.group(0)))),
    # mocha: "  12 passing (30ms)", then "  2 failing" when any failed
    ("mocha", re.compile(r"^[ \t]*\d+ passing \([\w.]+\)[ \t]*$(?:\n[ \t]*\d+ pending[ \t]*$)?(?:\n[ \t]*(\d+) failing[ \t]*$)?", re.M),
     lambda m: bool(m.group(1)) and m.group(1) != "0"),
    # go test: "ok  	pkg	0.01s" or "FAIL	pkg	0.02s" / a lone "FAIL"
    ("go", re.compile(r"^(ok|FAIL)[ \t]+\S+[ \t]+(?:[\d.]+s|\(cached\)|\[[^\]]+\])[ \t]*$|^(FAIL)[ \t]*$", re.M),
     lambda m: "FAIL" in (m.group(1) or "", m.group(2) or "")),
    # cargo test: "test result: ok. 5 passed; 0 failed; ..." / "test result: FAILED. ..."
    ("cargo", re.compile(r"^test result: (ok|FAILED)\. \d+ passed; (\d+) failed\b.*$", re.M), lambda m: m.group(1) == "FAILED"),
    # rspec: "12 examples, 0 failures"
    ("rspec", re.compile(r"^\d+ examples?, (\d+) failures?\b.*$", re.M), lambda m: m.group(1) != "0"),
)


def of(output):
    """"passed", "failed" or None: what the test runners' summaries in a command's output say. go test and cargo print one line per
    package or crate, so any failing one fails the run there."""
    if not isinstance(output, str) or not output: return None
    text = output[-TAIL:].replace("\r\n", "\n")
    seen = {}       # runner: [(where, failed)] of every summary line of it
    try:
        for runner, pat, failed in SUMMARIES:
            for m in pat.finditer(text): seen.setdefault(runner, []).append((m.start(), bool(failed(m))))
    except (re.error, TypeError, IndexError):
        return None
    if not seen: return None
    # a runner's last summary decides it (a rerun that passed after one that failed), except go's and cargo's per-package lines
    bad = [any(f for _, f in xs) if r in ("go", "cargo") else max(xs)[1] for r, xs in seen.items()]
    return "failed" if any(bad) else "passed"
