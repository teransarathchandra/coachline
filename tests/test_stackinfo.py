import json, os, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import stackinfo  # noqa: E402


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f: f.write(text)


class Detect(unittest.TestCase):
    def setUp(self): self.tmp = tempfile.TemporaryDirectory(); self.d = self.tmp.name
    def tearDown(self): self.tmp.cleanup()

    def test_npm_public_names_with_major_versions_runtime_first(self):
        write(os.path.join(self.d, "package.json"), json.dumps({"name": "secret-project",
              "dependencies": {"next": "^15.1.0", "react": "19.0.0", "@acme/internal-ui": "1.0.0", "@tanstack/react-query": "~5.2",
                               "local-lib": "file:../lib", "shared": "workspace:*"},
              "devDependencies": {"@types/node": "22", "tailwindcss": "4.0.0", "my-fork": "github:me/fork"}}))
        self.assertEqual(stackinfo.detect(self.d), ["node", "next@15", "react@19", "@tanstack/react-query@5", "tailwindcss@4"])

    def test_only_well_known_public_packages_leave_the_machine(self):
        write(os.path.join(self.d, "package.json"), json.dumps({"dependencies": {"acme-billing-core": "^2.1.0", "acme-internal-auth": "*", "react": "19.0.0"}}))
        self.assertEqual(stackinfo.detect(self.d), ["node", "react@19"])
        write(os.path.join(self.d, "rs", "Cargo.toml"), '[dependencies]\nserde = "1.0"\nsecret-crate = { version = "1", registry = "corp" }\n')
        self.assertEqual(stackinfo.detect(os.path.join(self.d, "rs")), ["rust", "serde@1"])

    def test_python_pyproject_and_requirements(self):
        write(os.path.join(self.d, "pyproject.toml"), '[project]\nname = "secret"\nrequires-python = ">=3.11"\n'
              'dependencies = [\n  "Django>=5.0",\n  "psycopg[binary]==3.2.1",\n  "mylib @ file:///x",\n]\n')
        write(os.path.join(self.d, "requirements.txt"), "fastapi==0.115.0\n-e ./local\ngit+https://github.com/me/x\n# comment\nrequests\n")
        self.assertEqual(stackinfo.detect(self.d), ["python", "django@5", "psycopg@3", "fastapi@0", "requests"])

    def test_poetry_go_and_cargo(self):
        write(os.path.join(self.d, "py", "pyproject.toml"), '[tool.poetry.dependencies]\npython = "^3.12"\nflask = "^3.0"\n'
              'mine = { path = "../mine" }\n\n[tool.poetry.group.dev.dependencies]\npytest = "^8"\n')
        self.assertEqual(stackinfo.detect(os.path.join(self.d, "py")), ["python", "flask@3"])
        write(os.path.join(self.d, "go", "go.mod"), "module example.com/secret\n\ngo 1.22\n\nrequire github.com/acme/private v1.0.0\n")
        self.assertEqual(stackinfo.detect(os.path.join(self.d, "go")), ["go@1.22"])
        write(os.path.join(self.d, "rs", "Cargo.toml"), '[package]\nname = "secret"\n\n[dependencies]\n'
              'tokio = { version = "1.40", features = ["full"] }\nserde = "1.0"\nmine = { path = "../mine" }\n')
        self.assertEqual(stackinfo.detect(os.path.join(self.d, "rs")), ["rust", "tokio@1", "serde@1"])

    def test_walks_up_to_the_manifest_but_not_past_the_repository_root(self):
        write(os.path.join(self.d, "package.json"), json.dumps({"dependencies": {"vue": "3.4.0"}}))
        sub = os.path.join(self.d, "src", "components"); os.makedirs(sub)
        self.assertEqual(stackinfo.detect(sub), ["node", "vue@3"])
        repo = os.path.join(self.d, "inner"); os.makedirs(os.path.join(repo, ".git"))
        self.assertEqual(stackinfo.detect(repo), [])

    def test_missing_folders_and_broken_files_give_nothing(self):
        self.assertEqual(stackinfo.detect(os.path.join(self.d, "gone")), [])
        self.assertEqual(stackinfo.detect(""), [])
        self.assertEqual(stackinfo.detect(None), [])
        write(os.path.join(self.d, "package.json"), "{not json")
        self.assertEqual(stackinfo.detect(self.d), [])

    def test_long_dependency_lists_are_capped_and_keep_the_language(self):
        write(os.path.join(self.d, "package.json"), json.dumps({"dependencies": {f"@tanstack/lib{i}": f"{i}.0.0" for i in range(1, 41)}}))
        got = stackinfo.detect(self.d)
        self.assertEqual((len(got), got[0], got[1]), (12, "node", "@tanstack/lib1@1"))


class Check(unittest.TestCase):
    def setUp(self): self.tmp = tempfile.TemporaryDirectory(); self.d = self.tmp.name
    def tearDown(self): self.tmp.cleanup()
    def at(self, name, text): write(os.path.join(self.d, name), text)
    def pkg(self, scripts): self.at("package.json", json.dumps({"scripts": scripts}))
    PY = "python" if os.name == "nt" else "python3"

    def test_package_json_runner_from_the_lockfile(self):
        self.pkg({"test": "vitest"})
        self.assertEqual(stackinfo.check(self.d), "npm test")
        self.at("yarn.lock", ""); self.assertEqual(stackinfo.check(self.d), "yarn test")
        os.remove(os.path.join(self.d, "yarn.lock")); self.at("pnpm-lock.yaml", "")
        self.assertEqual(stackinfo.check(self.d), "pnpm test")
        os.remove(os.path.join(self.d, "pnpm-lock.yaml")); self.at("bun.lockb", "")
        self.assertEqual(stackinfo.check(self.d), "bun run test")
        os.remove(os.path.join(self.d, "bun.lockb")); self.at("bun.lock", "")
        self.assertEqual(stackinfo.check(self.d), "bun run test")

    def test_npm_default_test_is_none_then_typecheck_then_build(self):
        self.pkg({"test": 'echo "Error: no test specified" && exit 1', "typecheck": "tsc --noEmit", "build": "vite build"})
        self.assertEqual(stackinfo.check(self.d), "npm run typecheck")
        self.pkg({"type-check": "tsc", "build": "x"}); self.assertEqual(stackinfo.check(self.d), "npm run type-check")
        self.pkg({"tsc": "tsc", "build": "x"}); self.assertEqual(stackinfo.check(self.d), "npm run tsc")
        self.pkg({"build": "vite build"}); self.assertEqual(stackinfo.check(self.d), "npm run build")

    def test_makefile_first_within_a_kind(self):
        self.pkg({"test": "jest"}); self.at("Makefile", "build:\n\tcc x\ntest: build\n\t./run\n")
        self.assertEqual(stackinfo.check(self.d), "make test")
        self.at("Makefile", "check:\n\t./run\n"); self.assertEqual(stackinfo.check(self.d), "make check")
        self.at("Makefile", "all:\n\tcc x\n"); self.assertEqual(stackinfo.check(self.d), "npm test")

    def test_python(self):
        self.at("pyproject.toml", "[tool.pytest.ini_options]\naddopts = '-q'\n"); self.assertEqual(stackinfo.check(self.d), "pytest")
        self.at("pyproject.toml", '[project]\ndependencies = ["pytest>=8"]\n'); self.assertEqual(stackinfo.check(self.d), "pytest")
        self.at("pyproject.toml", "[tool.mypy]\nstrict = true\n"); self.assertEqual(stackinfo.check(self.d), "mypy .")
        self.at("conftest.py", ""); self.assertEqual(stackinfo.check(self.d), "pytest")

    def test_test_before_build_across_sources(self):
        self.pkg({"build": "vite build"}); self.at("pyproject.toml", "[tool.pytest.ini_options]\n")
        self.assertEqual(stackinfo.check(self.d), "pytest")

    def test_unittest_with_no_manifest(self):
        os.makedirs(os.path.join(self.d, ".git")); self.at(os.path.join("tests", "test_x.py"), "")
        self.assertEqual(stackinfo.check(self.d), f"{self.PY} -m unittest discover -s tests")

    def test_go_and_cargo(self):
        self.at(os.path.join("g", "go.mod"), "module x\n"); self.assertEqual(stackinfo.check(os.path.join(self.d, "g")), "go test ./...")
        self.at(os.path.join("r", "Cargo.toml"), "[package]\n"); self.assertEqual(stackinfo.check(os.path.join(self.d, "r")), "cargo test")

    def test_nothing_known_never_raises(self):
        self.assertIsNone(stackinfo.check(None))
        self.assertIsNone(stackinfo.check(os.path.join(self.d, "missing")))
        self.assertIsNone(stackinfo.check(self.d))
        self.at("package.json", "{not json"); self.assertIsNone(stackinfo.check(self.d))
        self.at("package.json", "[1, 2]"); self.assertIsNone(stackinfo.check(self.d))

    def test_says_check_needs_a_check_not_a_verb(self):
        for t in ("fix it until the tests pass", "make sure it builds", "run the tests after", "then npm test", "done when the build passes",
                  "it must typecheck", "prove it works", "check with pytest"):
            self.assertTrue(stackinfo.says_check(t, "npm test"), t)
        for t in ("Build a settings page with tabs", "verify the email on signup", "fix the bug where the form passes empty values",
                  "add login"):
            self.assertFalse(stackinfo.says_check(t, "npm test"), t)

    def test_check_line(self):
        self.assertEqual(stackinfo.check_line("npm test"), "Done when `npm test` passes: show me its output.")
        self.assertEqual(stackinfo.check_line(None), "Done when: show me the command output that proves it works [ASK: how to check].")


if __name__ == "__main__":
    unittest.main()
