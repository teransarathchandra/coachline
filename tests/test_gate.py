"""The gate: which prompts Claude analyses (they lack something) and which it skips, with a one-word reason. Made-up prompts only
(tests/gate_cases.jsonl), never real history."""
import json, os, sys, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import coach  # noqa: E402

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "gate_cases.jsonl"), encoding="utf-8") as f:
    CASES = [json.loads(l) for l in f if l.strip()]


def fails(t):
    return [n for n, fn in coach.RULES if not fn(t, None)]


class Gate(unittest.TestCase):
    def test_cases(self):
        wrong = [(c["text"], c["reason"], coach.gate(c["text"], fails(c["text"]))[1]) for c in CASES
                 if coach.gate(c["text"], fails(c["text"]))[1] != c["reason"]]
        self.assertEqual(wrong, [])

    def test_every_reason_is_covered(self):
        self.assertEqual({c["reason"] for c in CASES}, set(coach.GATE_REASONS))

    def test_analyses_only_what_lacks_something(self):
        for c in CASES:
            self.assertEqual(coach.gate(c["text"], fails(c["text"]))[0], c["reason"] in ("complaint", "vague"), c["text"])

    def test_advisable_follows_gate(self):
        for c in CASES:
            self.assertEqual(coach.advisable(c["text"], fails(c["text"])), coach.gate(c["text"], fails(c["text"]))[0], c["text"])

    def test_a_failing_rule_analyses_a_clear_prompt(self):
        t = "Rename getUserById to findUser in src/users.ts and update its 3 callers"
        self.assertEqual(coach.gate(t, ["dont-touch"]), (True, "vague"))

    def test_gate_error_analyses(self):
        with mock.patch.object(coach, "vagueness", side_effect=RuntimeError("boom")):
            self.assertTrue(coach.advisable("something odd here", []))


if __name__ == "__main__":
    unittest.main()
