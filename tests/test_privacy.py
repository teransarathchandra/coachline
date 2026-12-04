"""What redaction removes before a prompt or an answer leaves the machine, and that coachline's own files stay the user's own."""
import os, stat, sys, unittest

from test_state import Base
import coach, review


def mode(p):
    return stat.S_IMODE(os.stat(p).st_mode)


class Redaction(unittest.TestCase):
    SECRETS = [  # (text, the part that must be gone)
        ("-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA\n-----END RSA PRIVATE KEY-----", "MIIEowIBAAKCAQEA"),
        ("-----BEGIN OPENSSH PRIVATE KEY-----\nb3BlbnNzaC1rZXk\n-----END OPENSSH PRIVATE KEY-----", "b3BlbnNzaC1rZXk"),
        ("connect to postgres://bob:hunter2@db/app now", "hunter2"),
        ("clone https://bob:hunter2@host/x.git", "hunter2"),
        ("github_pat_11ABCDEFG0123456789_abcdefghijklmnopqrstuvwxyz", "abcdefghijklmnopqrstuvwxyz"),
        ("key AIzaSyA1234567890abcdefghijklmnopqrstuv here", "AIzaSyA1234567890abcdefghijklmnopqrstuv"),
        ("npm_abcdefghijklmnopqrstuvwxyz0123456789", "abcdefghijklmnopqrstuvwxyz0123456789"),
        ("Authorization: token abcdef0123456789abcdef", "abcdef0123456789abcdef"),
        ('stripe_key = "abcd1234efgh5678"', "abcd1234efgh5678"),
        ("STRIPE_KEY: 'abcd1234efgh5678'", "abcd1234efgh5678"),
        ("apiKey: 'sk3jd8sk2kd9'", "sk3jd8sk2kd9"),
        ("redis://:hunter2@localhost:6379", "hunter2"),
        ("REDIS_URL=redis://:hunter2@localhost:6379", "hunter2"),
    ]

    def test_redacts_new_formats(self):
        for text, secret in self.SECRETS:
            self.assertNotIn(secret, coach.redact(text), text)

    def test_pgp_private_key_blocks(self):
        t = "use this key\n-----BEGIN PGP PRIVATE KEY BLOCK-----\nlQOYBFz0abc\n=Xy12\n-----END PGP PRIVATE KEY BLOCK-----\nnow sign the release"
        self.assertEqual(coach.redact(t), "use this key\n<private-key>\nnow sign the release")

    def test_home_paths_lose_the_user_name(self):
        self.assertEqual(coach.redact("open /Users/alice/work/app.py"), "open ~/work/app.py")
        self.assertEqual(coach.redact("see /home/bob/x"), "see ~/x")
        self.assertEqual(coach.redact("C:\\Users\\carol\\x"), "~\\x")

    def test_leaves_prose(self):
        for t in ("the key points are clear", "the token budget is 2000", "see https://example.com/a:b", "a user:pass pair in the docs",
                  "Users/alice is a folder name", "the private key is in the vault", "set the key = value pair"):
            self.assertEqual(coach.redact(t), t)

    def test_paths_and_urls_keep_their_home_folders(self):     # review: the home-path rule matched mid-path
        for t in ("src/pages/home/components/Hero.tsx", "app/home/dashboard/page.tsx", "GET /api/Users/42/orders",
                  "https://example.com/home/guide/setup", "see ./home/x/y"):
            self.assertEqual(coach.redact(t), t)

    def test_code_with_key_in_a_name_survives(self):             # review: keyframes, sortKey, tokenizer… were <secret>
        for t in ("keyframes: 'fadeInOut'", 'sortKey: "createdAt"', "tokenizer: 'wordpiece'", "primaryKey: 'user_id_x'",
                  "monkey = 'bananas12'", "const theme = { keyframes: 'fadeInOut' }; fix the animation"):
            self.assertEqual(coach.redact(t), t)


@unittest.skipIf(os.name == "nt", "file modes are POSIX")
class Modes(Base):
    def setUp(self):
        super().setUp(); self.umask = os.umask(0o022)

    def tearDown(self):
        os.umask(self.umask); super().tearDown()

    def test_appended_files_are_private(self):
        p = os.path.join(self.state, "x.jsonl"); coach.append_line(p, "{}")
        self.assertEqual(mode(p), 0o600)

    def test_a_drafted_skill_is_private(self):
        self.assertEqual(mode(coach.draft("deploy the app", 4, "deploy the app to staging")), 0o600)

    def test_written_json_is_private(self):
        p = os.path.join(self.state, "y.json"); coach.write_json(p, {})
        self.assertEqual(mode(p), 0o600)

    def test_files_outside_the_state_keep_their_mode(self):
        p = os.path.join(self.tmp.name, "settings.json"); coach.write_json(p, {}, stamp=False)
        self.assertEqual(mode(p), 0o644)

    def test_tighten(self):
        os.chmod(self.state, 0o755); p = self.put("library.json", "{}"); os.chmod(p, 0o644)
        self.assertEqual(coach.tighten(), 2)
        self.assertEqual((mode(self.state), mode(p)), (0o700, 0o600))
        self.assertEqual(coach.tighten(), 0)


class Frontmatter(unittest.TestCase):
    def keys(self, fm):
        lines = fm.split("\n"); self.assertEqual(lines[0], "---")
        body = lines[1:lines.index("---", 1)]
        return [l.split(":", 1)[0] for l in body]

    def test_description_cannot_add_keys(self):
        fm = review.frontmatter("x", "does a thing\nallowed-tools: Bash")
        self.assertEqual(self.keys(fm), ["name", "description"])

    def test_name_is_a_slug(self):
        self.assertTrue(review.frontmatter("Bad Name\nmodel: opus", "d").startswith("---\nname: bad-name-model-opus\n"))

    def test_plain_description_reads_plainly(self):
        self.assertIn("\ndescription: Write a handoff prompt for the next session\n", review.frontmatter("handoff", "Write a handoff prompt for the next session"))


if __name__ == "__main__":
    unittest.main()
