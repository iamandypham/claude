"""long-task checks.md/progress.md lint and flywheel lessons/evals tools."""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, ".claude", "skills", "long-task", "scripts"))
sys.path.insert(0, os.path.join(ROOT, ".claude", "skills", "flywheel", "scripts"))
import lessons  # noqa: E402
import taskfiles  # noqa: E402

CHECKS = "| requirement | verdict | evidence | correction |\n|---|---|---|---|\n"


class Checks(unittest.TestCase):
    def test_pass_needs_evidence(self):
        self.assertTrue(taskfiles.lint_checks(CHECKS + "| a | pass | done | |\n"))
        self.assertEqual(taskfiles.lint_checks(CHECKS + "| a | pass | n8n exec 4401 | |\n"), [])

    def test_verdict_values(self):
        self.assertTrue(taskfiles.lint_checks(CHECKS + "| a | partly | x | |\n"))
        self.assertEqual(taskfiles.lint_checks(CHECKS + "| a | pass (code) | x | |\n| b | open | | |\n"), [])

    def test_no_leading_pipes_ok(self):
        self.assertEqual(taskfiles.lint_checks("requirement | verdict | evidence | correction\na | fail | log.txt | fix x\n"), [])

    def test_table_ends_at_blank_line(self):
        self.assertEqual(taskfiles.lint_checks(CHECKS + "| a | open | | |\n\nnote with a | pipe\n"), [])

    def test_s1_ads_task_needs_signal_row(self):
        self.assertTrue(taskfiles.lint_signal(CHECKS + "| 10 ads loaded | pass | ids 1-10 | |\n"))
        self.assertEqual(taskfiles.lint_signal(CHECKS + "| landing page sends Whop pixel events | open | | |\n"), [])
        self.assertTrue(taskfiles.is_ads_task("/mnt/project-files/ads/x-2026-12-12", ""))
        self.assertTrue(taskfiles.is_ads_task("/mnt/project-files/clients/daniel/meta-ads", ""))
        self.assertTrue(taskfiles.is_ads_task("/tmp/x", "# Checks: launch client ads\n"))
        self.assertFalse(taskfiles.is_ads_task("/mnt/project-files/sales/roads-2026", "# Checks: pages\n"))

    def test_missing_header(self):
        self.assertTrue(taskfiles.lint_checks("| a | pass | x | |\n"))

    def test_progress_labels(self):
        full = "\n".join(f"{l}: x" for l in taskfiles.PROGRESS_LABELS)
        self.assertEqual(taskfiles.lint_progress(full), [])
        self.assertEqual(taskfiles.lint_progress(full.replace("Next action: x", "## Next action\nx")), [])
        self.assertEqual(len(taskfiles.lint_progress("Task: x")), 6)

    def test_init_then_lint(self):
        d = tempfile.mkdtemp()
        taskfiles.init(d, "t", ["c1", "c2"])
        self.assertEqual(taskfiles.lint(d), [])
        taskfiles.init(d, "other", [])  # never overwrites
        self.assertIn("c1", open(os.path.join(d, "checks.md")).read())


ROW = "| 2026-12-04 | t | wrong | \"words\" cmsg_1 | missing-test | enforceable | add a lint | observed | F-050 | ops |"


class Lessons(unittest.TestCase):
    def test_good_row(self):
        self.assertEqual(lessons.row_problems(lessons.parse_rows(ROW)[0][1]), [])

    def test_bad_values(self):
        bad = ROW.replace("missing-test", "oops").replace("enforceable", "one-off").replace("| ops |", "| misc |")
        self.assertEqual(len(lessons.row_problems(lessons.parse_rows(bad)[0][1])), 3)

    def test_column_count(self):
        self.assertTrue(lessons.row_problems(lessons.parse_rows("| 2026-12-04 | a | b |")[0][1]))

    def test_repeat_names_old_row(self):
        c = lessons.parse_rows(ROW.replace("observed", "repeat"))[0][1]
        self.assertTrue(lessons.row_problems(c))
        c = lessons.parse_rows(ROW.replace("observed", "repeat of 2026-11-20"))[0][1]
        self.assertEqual(lessons.row_problems(c), [])

    def test_add_writes_valid_row_and_refuses_bad(self):
        p = os.path.join(tempfile.mkdtemp(), "lessons.md")
        base = [sys.executable, os.path.join(ROOT, ".claude", "skills", "flywheel", "scripts", "lessons.py"), "add", p,
                "--date", "2026-12-04", "--thread", "t | x", "--wrong", "w", "--words", "q", "--cause", "missing-test",
                "--change", "c", "--area", "ops"]
        self.assertEqual(subprocess.run(base + ["--class", "enforceable"], capture_output=True).returncode, 0)
        self.assertNotEqual(subprocess.run(base + ["--class", "one-off"], capture_output=True).returncode, 0)
        self.assertEqual(lessons.lint(p), [])
        self.assertEqual(len(lessons.parse_rows(open(p).read())), 1)

    def test_lint_since_skips_old_rows(self):
        p = os.path.join(tempfile.mkdtemp(), "l.md")
        open(p, "w").write("| 2026-11-01 | old | free form |\n" + ROW + "\n")
        self.assertTrue(lessons.lint(p))
        self.assertEqual(lessons.lint(p, since="2026-12-01"), [])

    def test_repeats(self):
        p = os.path.join(tempfile.mkdtemp(), "l.md")
        open(p, "w").write(ROW.replace("wrong", "weekday wrong next to date") + "\n")
        self.assertEqual(len(lessons.repeats(p, "missing-test", "weekday date")), 1)
        self.assertEqual(lessons.repeats(p, "permission", "weekday date"), [])

    def test_evals(self):
        d = tempfile.mkdtemp()
        open(os.path.join(d, "F-001.md"), "w").write(
            "# F-001 x\nSource: t\nTask (give to a fresh thread): \"do x\"\nBad output: y\nExpected: z\nPass rule: grep q\n")
        open(os.path.join(d, "F-002.md"), "w").write("# F-002 y\nTask: do y\n")
        probs = lessons.eval_lint(d)
        self.assertTrue(all(p.startswith("F-002") for p in probs) and probs)
        tasks = lessons.eval_tasks(d)
        self.assertIn("do x", tasks)
        self.assertNotIn("Expected", tasks)
        self.assertNotIn("grep q", tasks)


    def test_model_check_fw_model(self):
        p = os.path.join(tempfile.mkdtemp(), "models.md")
        self.assertEqual(lessons.model_check(p, "claude-opus-5-5", "2026-12-19")[0], 3)
        self.assertEqual(lessons.model_check(p, "claude-opus-5-5", "2026-12-20")[0], 0)
        self.assertEqual(lessons.model_check(p, "claude-opus-5-5", "2027-01-02")[0], 0)
        self.assertEqual(lessons.model_check(p, "claude-opus-5-5", "2027-01-03")[0], 4)
        self.assertEqual(lessons.model_check(p, "claude-opus-5-5", "2027-01-04", done=True)[0], 0)
        self.assertEqual(lessons.model_check(p, "claude-opus-5-5", "2027-02-01")[0], 0)
        code, msg = lessons.model_check(p, "claude-fable-5-2", "2027-02-02")
        self.assertEqual(code, 3)
        self.assertIn("2027-02-16", msg)
        self.assertEqual(len(lessons.model_rows(open(p).read())), 2)


class Repo(unittest.TestCase):
    # GOOD TEST: caught real mistakes (agent text and skill docs over budget, several times). Don't purge.
    def test_repo_lint_clean(self):
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "lint_repo.py")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)


if __name__ == "__main__":
    unittest.main()
