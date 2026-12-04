"""verdict.py: pass or fail from a test runner's own summary, so a piped check (`pytest | tail`) still gets a result."""
import os, sys, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import verdict  # noqa: E402


class Summaries(unittest.TestCase):
    def test_unittest(self):
        self.assertEqual(verdict.of("....\n----\nRan 548 tests in 20.1s\n\nOK (skipped=1)\n"), "passed")
        self.assertEqual(verdict.of("Ran 12 tests in 0.3s\n\nFAILED (failures=2, errors=1)\n"), "failed")
        self.assertEqual(verdict.of("FAILED (errors=1)"), "failed")              # `| tail -1` keeps only the verdict line
        self.assertIsNone(verdict.of("OK"))                                       # a bare OK is anybody's
        self.assertIsNone(verdict.of("Ran 502 tests in 16.126s\n"))              # tail cut the verdict off

    def test_a_rerun_that_passed_decides(self):
        self.assertEqual(verdict.of("Ran 3 tests in 0.1s\n\nFAILED (failures=1)\n...\nRan 3 tests in 0.1s\n\nOK\n"), "passed")
        self.assertEqual(verdict.of("Ran 3 tests in 0.1s\n\nOK\n...\nRan 3 tests in 0.1s\n\nFAILED (failures=1)\n"), "failed")

    def test_pytest(self):
        self.assertEqual(verdict.of("========== 10 passed, 1 skipped in 0.52s ==========\n"), "passed")
        self.assertEqual(verdict.of("=== 2 failed, 10 passed in 1.20s ===\n"), "failed")
        self.assertEqual(verdict.of("1 error in 0.30s\n"), "failed")
        self.assertEqual(verdict.of("12 passed, 3 warnings in 2.0s"), "passed")
        self.assertIsNone(verdict.of("collected 0 items\n\nno tests ran in 0.01s\n"))

    def test_bun_and_claude_plugin_test(self):
        self.assertEqual(verdict.of("(pass) the pane opens [70ms]\n\n 97 pass\n 0 fail\nRan 97 tests across 1 file. [13.39s]\n"), "passed")
        self.assertEqual(verdict.of("(fail) rewrite lands doubled [69ms]\n 60 pass\n 9 fail\n"), "failed")

    def test_jest_vitest_mocha(self):
        self.assertEqual(verdict.of("Tests:       1 failed, 12 passed, 13 total\n"), "failed")
        self.assertEqual(verdict.of("Tests:       12 passed, 12 total\n"), "passed")
        self.assertEqual(verdict.of("      Tests  1 failed | 12 passed (13)\n"), "failed")
        self.assertEqual(verdict.of("      Tests  12 passed (12)\n"), "passed")
        self.assertEqual(verdict.of("  12 passing (30ms)\n  2 failing\n"), "failed")
        self.assertEqual(verdict.of("  12 passing (30ms)\n"), "passed")

    def test_go_cargo_rspec(self):
        self.assertEqual(verdict.of("ok  \texample.com/a\t0.01s\nFAIL\texample.com/b\t0.02s\nFAIL\n"), "failed")
        self.assertEqual(verdict.of("ok  \texample.com/a\t0.01s\nok  \texample.com/b\t(cached)\n"), "passed")
        self.assertEqual(verdict.of("test result: ok. 5 passed; 0 failed; 0 ignored\ntest result: FAILED. 1 passed; 1 failed;\n"), "failed")
        self.assertEqual(verdict.of("test result: ok. 5 passed; 0 failed; 0 ignored; 0 measured\n"), "passed")
        self.assertEqual(verdict.of("12 examples, 0 failures\n"), "passed")
        self.assertEqual(verdict.of("12 examples, 2 failures\n"), "failed")

    def test_two_runners_in_one_command(self):
        self.assertEqual(verdict.of("Ran 3 tests in 0.1s\n\nOK\n 4 pass\n 1 fail\n"), "failed")
        self.assertEqual(verdict.of("Ran 3 tests in 0.1s\n\nOK\n 4 pass\n 0 fail\n"), "passed")

    def test_words_in_a_log_are_no_summary(self):
        for text in ("FAILED", "ok", "error: something failed", "Found 34 errors in 2 files.", "src/a.ts(3,1): error TS2304",
                     "the test failed earlier", "FAIL: but this is prose", "", None, 42):
            self.assertIsNone(verdict.of(text), text)

    def test_only_the_end_is_read(self):
        self.assertIsNone(verdict.of("Ran 1 test in 0.1s\n\nFAILED (failures=1)\n" + "x\n" * 5000))

    def test_windows_line_ends(self):
        self.assertEqual(verdict.of("Ran 3 tests in 0.1s\r\n\r\nOK\r\n"), "passed")


if __name__ == "__main__":
    unittest.main()
