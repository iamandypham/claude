#!/usr/bin/env python3
"""Run every test file in its own process, one per CPU core. tools/check.sh calls this.

Usage: python3 tools/run_tests.py all [workers]          (no arguments prints this)
       python3 tools/run_tests.py piece DIR FILE 1/3     every third test of one file

One process for all of tests/ kept three of CI's four cores idle. New test files are found by name (tests/**/test_*.py,
.claude/hooks/test_*.py, kit/project-rules/hooks/test_*.py), so nothing has to be listed here. A file that runs no tests
fails, because Python's unittest exits 5 for that.
SHARD=1/3 in the environment runs every third entry: CI starts one machine per part. Without it, everything runs.
"""
import glob
import os
import re
import subprocess
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Longest first, so no core is left finishing a long file alone. A name that no longer exists does no harm.
SLOW = ["test_project_rules.py", "test_house_rules.py", "test_n8n_fixes.py", "test_b1_outcome.py", "test_close_head.py",
        "test_plan_first.py", "test_page_look.py", "test_sentinel.py", "test_swarm.py", "test_ads_head.py", "test_editor.py",
        "test_truth_gate.py", "test_head_review.py"]
# Files so long that one of them alone would set the time of the whole run. Each is cut in PIECES by dealing out its tests.
CUT = SLOW[:6]
PIECES = 4


def suites(root=ROOT):
    """[(name, command)] for every test file, slowest first."""
    found = {(os.path.basename(p), "tests") for p in glob.glob(os.path.join(root, "tests", "**", "test_*.py"), recursive=True)
             if "node_modules" not in p}
    for d in (".claude/hooks", "kit/project-rules/hooks"):
        found |= {(os.path.basename(p), d) for p in glob.glob(os.path.join(root, d, "test_*.py"))}
    out = []
    for name, d in sorted(found):
        if name in CUT:
            out += [(name, ["tools/run_tests.py", "piece", d, name, f"{k}/{PIECES}"]) for k in range(1, PIECES + 1)]
        elif d == "tests":
            out.append((name, ["-m", "unittest", "discover", "-s", d, "-p", name, "-q"]))
        else:
            out.append((name, [d + "/" + name, "-q"]))
    return sorted(out, key=lambda s: SLOW.index(s[0]) if s[0] in SLOW else len(SLOW))


def part(found, shard):
    """Part k of n ("k/n"), dealt out in turn so the parts take about as long."""
    k, n = (int(x) for x in (shard or "1/1").split("/"))
    if not 1 <= k <= n:
        raise SystemExit(f"FAIL: SHARD={shard} is not k/n with k from 1 to n")
    return found[k - 1::n]


def flat(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            yield from flat(t)
        else:
            yield t


def piece(folder, name, k_of_n):
    tests = list(flat(unittest.defaultTestLoader.discover(folder, name)))  # a file that can't be imported is a failing test here
    mine = part(tests, k_of_n)
    ok = unittest.TextTestRunner(verbosity=0).run(unittest.TestSuite(mine)).wasSuccessful()
    return 5 if not tests else 0 if ok else 1


def run(suite, root=ROOT):
    t = time.time()
    r = subprocess.run([sys.executable] + suite[1], cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                       env=dict(os.environ, HYPOTHESIS_PROFILE="ci"))
    return suite, r.returncode, r.stdout, time.time() - t


def main(argv, root=ROOT):
    if len(argv) == 4 and argv[0] == "piece":
        return piece(*argv[1:])
    if not argv or argv[0] != "all":
        print(__doc__)
        return 2
    t, total, failed = time.time(), 0, []
    with ThreadPoolExecutor(int(argv[1]) if len(argv) > 1 else os.cpu_count() or 2) as pool:
        for (name, cmd), code, log, secs in pool.map(lambda s: run(s, root), part(suites(root), os.environ.get("SHARD"))):
            n = sum(int(x) for x in re.findall(r"^Ran (\d+) tests?", log, re.M))
            total += n
            skipped = re.search(r"skipped=\d+", log)
            label = name + (" " + cmd[-1] if "piece" in cmd else "")
            print(f"{'ok  ' if code == 0 else 'FAIL'} {secs:5.1f}s {n:4d} tests  {label}{'  ' + skipped.group() if skipped else ''}", flush=True)
            if code:
                failed.append((name, log))
    for name, log in failed:  # last, so the end of the output says what broke
        print(f"\n== {name}\n{log}\nFAIL: {name}")
    print(f"{total} tests in {time.time() - t:.1f}s, {len(failed)} files failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
