"""TC1 checks only the design records that could cover what is being sent (each check reads all of a record's pictures)."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path[:0] = [os.path.join(ROOT, ".claude", "hooks"), os.path.join(ROOT, ".claude", "skills", "taste-critic", "scripts")]
import project_rules  # noqa: E402
import taste_critic  # noqa: E402


class OnlyRecordsThatMatter(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.files = []
        for n in range(20):
            f = os.path.join(self.dir.name, f"chart-{n}.svg")
            with open(f, "w", encoding="utf-8") as out:
                out.write(f"<svg>{n}</svg>")
            taste_critic.exempt(f, "a chart of last week's numbers, nothing designed", self.dir.name, [f"slug-number-{n:02d}"])
            self.files.append(f)

    def ask(self, tool, inp):
        with mock.patch.object(taste_critic, "problems", wraps=taste_critic.problems) as checked, \
                mock.patch.object(project_rules, "_critic", return_value=taste_critic):
            return project_rules.tc1(tool, inp, self.dir.name), checked.call_count

    def send(self, ref, kind="file"):
        return self.ask("mcp__hearthbot__post_message", {"attached_outputs": [{"kind": kind, "ref": ref}]})

    def test_reads_one_record_of_twenty(self):
        self.assertEqual(self.send(self.files[7]), (None, 1))
        self.assertEqual(self.send("https://claude.ai/x/slug-number-19", "frame"), (None, 1))
        self.assertEqual(self.ask("mcp__claude-artifacts__edit_version", {"slug": "slug-number-03", "edits": [{"new_text": "<svg>3"}]}), (None, 1))

    def test_still_blocks(self):
        with open(self.files[7], "a", encoding="utf-8") as f:
            f.write("<!-- edited after the check -->")
        reason, checked = self.send(self.files[7])
        self.assertTrue(reason.startswith("TC1"))
        self.assertEqual(checked, 0)
        self.assertTrue(self.send("https://claude.ai/x/unknown", "frame")[0].startswith("TC1"))
        self.assertTrue(self.ask("mcp__claude-artifacts__edit_version", {"slug": "slug-number-03", "edits": [{"new_text": "new"}]})[0].startswith("TC1"))

    def test_a_record_that_covers_it_but_fails_does_not_count(self):
        path = next(p for p, r in taste_critic.records(self.dir.name) if self.files[7] in r["covers"])
        rec = taste_critic.load(path)
        rec["why"] = "short"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(rec, f)
        reason, checked = self.send(self.files[7])
        self.assertTrue(reason.startswith("TC1"))
        self.assertLessEqual(checked, 2)  # once for passing(), once for showable()


if __name__ == "__main__":
    unittest.main()
