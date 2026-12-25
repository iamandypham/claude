"""Every hook, run the way Claude Code runs it: the command in .claude/settings.json, in a shell. A guard that only works when
its Python is imported can be off for weeks without anyone noticing."""
import json
import os
import re
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOKS = json.load(open(os.path.join(ROOT, ".claude", "settings.json"), encoding="utf-8"))["hooks"]
POST = "mcp__hearthbot__post_message"


def run(event, script, data, project=ROOT, **env):
    cmd = next(h["command"] for g in HOOKS[event] for h in g["hooks"] if script in h["command"])
    # only the project folder may supply the script, so a copy elsewhere on the machine can't hide a missing one
    cmd = cmd.replace(" /home/user/claude/.claude/hooks/" + script, "")
    with tempfile.TemporaryDirectory() as home:
        return subprocess.run(["sh", "-c", cmd], input=json.dumps(dict(data, hook_event_name=event)), capture_output=True, text=True,
                              env=dict(os.environ, CLAUDE_PROJECT_DIR=project, HOME=home, **{"PLAN_FIRST_DIR": home, "PLAN_FIRST_WAIT": "0.2", "HOOK_CRASH_LOG": os.devnull, **env}))


class HooksLive(unittest.TestCase):
    def test_every_command_finds_its_file_or_says_so(self):
        for event, groups in HOOKS.items():
            for h in (h for g in groups for h in g["hooks"]):
                script = re.search(r"hooks/(\w+\.py)", h["command"]).group(1)
                self.assertTrue(os.path.exists(os.path.join(ROOT, ".claude", "hooks", script)), script)
                r = run(event, script, {"session_id": "x"}, project="/nowhere")
                self.assertEqual((r.returncode, "file missing: " + script in r.stderr), (1, True), event + " " + script)

    def test_a_repo_set_up_from_the_kit_has_every_rule(self):
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(["sh", os.path.join(ROOT, "kit", "project-rules", "install.sh"), d], check=True, capture_output=True)
            with open(os.path.join(d, ".claude", "settings.json"), encoding="utf-8") as f:
                hooks = json.load(f)["hooks"]
            self.assertIn("Stop", hooks)
            page, home = os.path.join(d, "report.md"), os.path.join(d, "home")
            with open(page, "w") as f:
                f.write("# Report")
            env = dict(os.environ, CLAUDE_PROJECT_DIR=d, HOME=home, PLAN_FIRST_DIR=os.path.join(d, "st"))
            fire = lambda ev, **data: [subprocess.run(["sh", "-c", h["command"]], input=json.dumps(dict(data, hook_event_name=ev, session_id="k", cwd=d)),
                                                      capture_output=True, text=True, env=env) for g in hooks[ev] for h in g["hooks"]]
            for r in fire("PreToolUse", tool_name="Write", tool_input={"file_path": "report.md"}):
                self.assertNotIn("crashed", r.stderr)
                self.assertNotIn("missing", r.stderr)
            self.assertIn("HO1", fire("Stop")[0].stderr)
            for n in os.listdir(os.path.join(d, ".claude", "hooks")):
                p = os.path.join(d, ".claude", "hooks", n)
                if os.path.isfile(p):
                    os.remove(p)
            for ev in hooks:
                for r in fire(ev, tool_name="Bash", tool_input={}):
                    self.assertEqual(r.returncode, 1)
                    self.assertIn("file missing", r.stderr)

    def test_a_crash_is_said_kept_and_told_to_claude(self):
        """Judge's finding, 24 Dec: a rule with a missing module let a refused action through with exit 0 and no words."""
        import shutil
        with tempfile.TemporaryDirectory() as d:
            log, hooks = os.path.join(d, "crash.log"), os.path.join(d, ".claude", "hooks")
            shutil.copytree(os.path.join(ROOT, ".claude", "hooks"), hooks)
            with open(os.path.join(hooks, "guard_rules.py"), "w") as f:
                f.write("import not_a_module\n")
            for script, fn in (("project_rules.py", "def check("), ("read_first.py", "def check("), ("weekday_check.py", "def problems("),
                               ("plan_first.py", "def on_tool(")):
                go = lambda tool: run("PreToolUse", script, {"session_id": "c", "tool_name": tool, "tool_input": {"text": "Is it done?", "update_type": "needs_you"},
                                                             "transcript_path": os.devnull}, project=d, HOOK_CRASH_LOG=log)
                if script == "project_rules.py":  # its helper file is broken, the file itself isn't
                    r = go("mcp__Project_Blue__send_reaction")
                    self.assertEqual((r.returncode, "can't be taken back" in r.stderr), (2, True), r.stderr)
                path = os.path.join(hooks, script)
                with open(path) as f:
                    src = f.read()
                self.assertIn(fn, src)
                with open(path, "w") as f:
                    f.write(src.replace(fn, "def " + fn[4:-1] + "(*a, **k):\n    raise RuntimeError('boom')\n\n\n" + fn[:-1] + "_old(", 1))
                r = go(POST)
                self.assertEqual((r.returncode, script + " crashed" in r.stderr), (1, True), script + r.stderr)
                self.assertIn(script + " crashed", open(log).read())
            fresh = os.path.join(d, "not-there-yet.log")
            env = dict(os.environ, HOOK_CRASH_LOG=log, PLAN_FIRST_DIR=d)
            pf = os.path.join(ROOT, ".claude", "hooks", "plan_first.py")
            say = lambda: subprocess.run(["python3", pf], input=json.dumps({"hook_event_name": "UserPromptSubmit", "session_id": "n", "prompt": "thanks"}),
                                         capture_output=True, text=True, env=env).stdout
            self.assertNotIn("crashed", say())  # old crashes aren't news
            env["HOOK_CRASH_LOG"], env["PLAN_FIRST_DIR"] = fresh, os.path.join(d, "s2")
            self.assertNotIn("crashed", say())
            with open(fresh, "a") as f:
                f.write("2026-12-24T00:00:00+00:00 project_rules.py crashed, rule not running: X: y\n")
            self.assertIn("project_rules.py crashed", say())  # the very first crash on a machine
            env["HOOK_CRASH_LOG"], env["PLAN_FIRST_DIR"] = log, d
            with open(log, "a") as f:
                f.write("2026-12-24T00:00:00+00:00 read_first.py crashed, rule not running: X: y\n")
            self.assertIn("read_first.py crashed", say())
            self.assertNotIn("crashed", say())

    def test_asking_before_opening_the_source_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            t = os.path.join(d, "t.jsonl")
            rows = [{"type": "user", "message": {"content": "do it"}},
                    {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "1", "name": "Read", "input": {}}]}}]
            with open(t, "w") as f:
                f.write("\n".join(json.dumps(x) for x in rows))
            r = run("PreToolUse", "read_first.py", {"session_id": "r", "tool_name": "mcp__hearthbot__request_decision", "transcript_path": t,
                    "tool_input": {"question": "Approve the Asana card 1221750503915799?", "context": "Still waiting on you.",
                                   "options": [{"label": "Yes"}, {"label": "No"}]}})
            self.assertEqual(r.returncode, 2, r.stderr)

    def test_wrong_weekday_is_refused(self):
        r = run("PreToolUse", "weekday_check.py", {"tool_name": POST, "tool_input": {"text": "See you Monday, 25 December 2026."}})
        self.assertEqual(r.returncode, 2, r.stderr)

    def test_change_without_a_plan_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            ask = '<wake reason="mention"><message trigger="true" from="human" trust="principal" author="A" id="cmsg_1">build it</message></wake>'
            out = json.loads(run("UserPromptSubmit", "plan_first.py", {"session_id": "l", "prompt": ask}, PLAN_FIRST_DIR=d).stdout)
            self.assertIn("PLAN FIRST", out["hookSpecificOutput"]["additionalContext"])
            r = run("PreToolUse", "plan_first.py", {"session_id": "l", "tool_name": "mcp__Slite__create-note", "tool_input": {}}, PLAN_FIRST_DIR=d)
            self.assertEqual(r.returncode, 2, r.stderr)

    def test_bad_input_does_not_block_but_says_so(self):
        for script in ("project_rules.py", "read_first.py", "weekday_check.py"):
            r = subprocess.run(["python3", os.path.join(ROOT, ".claude", "hooks", script)], input="{", capture_output=True, text=True,
                               env=dict(os.environ, HOOK_CRASH_LOG=os.devnull))
            self.assertEqual((r.returncode, "crashed" in r.stderr), (1, True), script + r.stderr)

    def test_resolving_without_a_report_is_refused(self):
        r = run("PreToolUse", "project_rules.py", {"session_id": "l", "tool_name": "mcp__hearthbot__set_thread_resolved",
                                                   "tool_input": {"resolved": True}, "transcript_path": os.devnull})
        self.assertEqual(r.returncode, 2, r.stderr)


if __name__ == "__main__":
    unittest.main()
