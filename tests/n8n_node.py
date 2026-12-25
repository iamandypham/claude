"""Run a Code node copied from n8n (tests/fixtures/n8n/<workflow>.json) through node.js."""
import atexit
import datetime as dt
import json
import os
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "fixtures", "n8n")
_proc = None


def _close(proc):
    proc.stdin.close()
    proc.wait(timeout=5)
    proc.stdout.close()


def node_available():
    return shutil.which("node") is not None


def iso(ms, frac=""):
    """Unix ms as UTC text; pass frac=".000" for the services that send milliseconds."""
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S") + frac + "Z"


def fixture(workflow_id):
    with open(os.path.join(FIX, workflow_id + ".json")) as f:
        return json.load(f)


def code(workflow_id, node_name):
    return fixture(workflow_id)["codeNodes"][node_name]


def luxon_available():
    return os.path.isdir(os.path.join(HERE, "node_modules", "luxon"))


needs_node = unittest.skipUnless(node_available(), "node.js not installed")
needs_luxon = unittest.skipUnless(node_available() and luxon_available(), "node.js or luxon missing: npm install --prefix tests")


def run(js, nodes=None, input_items=None, now_ms=None, static=None, execution=None, full=False):
    """Execute Code-node source with stubbed upstream nodes; returns the list of output item json
    (or the whole reply, with staticData, when full=True)."""
    global _proc
    if _proc is None or _proc.poll() is not None:
        _proc = subprocess.Popen(["node", os.path.join(HERE, "n8n_harness.js")], stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, text=True, bufsize=1)
        atexit.register(_close, _proc)
    _proc.stdin.write(json.dumps({"code": js, "nodes": nodes or {}, "input": input_items or [], "nowMs": now_ms,
                                 "staticData": static, "execution": execution}) + "\n")
    _proc.stdin.flush()
    reply = json.loads(_proc.stdout.readline())
    if not reply["ok"]:
        raise RuntimeError(reply["error"])
    return reply if full else reply["out"]
