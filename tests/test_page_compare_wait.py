"""page_compare.py on pages that never go quiet, load late or break (Andy 24 Dec 2026: "Test the bad conditions too")."""
import concurrent.futures
import contextlib
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, ".claude/skills/house-rules/scripts/page_compare.py")
BASE = "<!doctype html><style>body{margin:0;font:18px sans-serif}form{height:80px}</style><h1>See where members leave</h1><form>x</form>"
POLL = "<script>setInterval(() => fetch('/ping?' + Date.now()), 300)</script>"
ADD = "document.querySelector('h1').insertAdjacentHTML('beforebegin', '<div style=\"height:200px\">New</div>')"
PAGES = {
    "quiet": BASE,
    "poll": BASE + POLL,
    "hang-font": "<style>@font-face{font-family:F;src:url(/dead)}h1{font-family:F,sans-serif}</style>" + BASE,
    "hang-head-script": "<script src='/dead'></script>" + BASE,
    "late-2s": BASE + "<script>fetch('/ping?wait=2').then(() => %s)</script>" % ADD,
    "cut-css": "<link rel=stylesheet href='/cut'>" + BASE,
}


class Site(BaseHTTPRequestHandler):
    """/<name of a PAGES entry>, /ping (?wait=seconds), /dead never answers, /cut breaks halfway."""

    def log_message(self, *a):
        pass

    def do_GET(self):
        name, _, query = self.path.lstrip("/").partition("?")
        if name == "dead":
            return self.server.over.wait(200)
        if query.startswith("wait="):
            time.sleep(float(query[5:]))
        kind, body = ("text/css", b"form{height:90px}") if name == "cut" else ("text/html", PAGES.get(name, "ok").encode())
        with contextlib.suppress(OSError):
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body) + (999 if name == "cut" else 0)))
            self.end_headers()
            self.wfile.write(body)


@contextlib.contextmanager
def site():
    s = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    s.daemon_threads, s.over = True, threading.Event()
    threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{s.server_port}/"
    finally:
        s.over.set()
        s.shutdown()
        s.server_close()


def load(path=TOOL):
    spec = importlib.util.spec_from_file_location("page_compare_wait", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def browser():
    r = subprocess.run(["node", "-e", "require('playwright').chromium.launch().then(b=>b.close())"], capture_output=True)
    return r.returncode == 0


class Waits(unittest.TestCase):
    """Every page runs at the same time with short waits, so the whole class takes one slow page's time."""
    SHORT = {"still": 1.2, "first": 3, "moving": 3, "missing": 1.5, "answer": 1.5, "cap": 5, "frozen": 8}
    RUN = ("quiet", "poll", "hang-font", "hang-head-script", "late-2s", "cut-css", "dead")

    @classmethod
    def setUpClass(cls):
        if not browser():
            raise unittest.SkipTest("no Playwright browser on this machine")
        P = load()
        P.WAIT = cls.SHORT
        with site() as url, tempfile.TemporaryDirectory() as d, concurrent.futures.ThreadPoolExecutor(len(cls.RUN)) as pool:
            jobs = {n: pool.submit(P.shoot, url + n, {"h1": "h1", "form": "form"}, 800, 600, os.path.join(d, n + ".png")) for n in cls.RUN}
            cls.got = {n: j.result() for n, j in jobs.items()}

    def test_quiet_page_has_no_note(self):
        self.assertEqual(self.got["quiet"]["notes"], [])

    def test_polling_page_is_measured_like_the_quiet_one_and_says_so(self):
        self.assertEqual(self.got["poll"]["m"], self.got["quiet"]["m"])
        self.assertEqual((self.got["poll"]["early"], self.got["quiet"]["early"]), ("polling", ""))
        self.assertRegex(self.got["poll"]["notes"][0], "before the page went quiet; still busy with http.*/ping")

    def test_request_that_never_answers_still_gives_a_result(self):
        self.assertEqual(self.got["hang-font"]["m"]["form"]["height_px"], 80)
        self.assertIn("/dead", self.got["hang-font"]["notes"][0])
        self.assertEqual(self.got["hang-font"]["early"], "unanswered")

    def test_script_that_blocks_the_page_is_named(self):
        self.assertRegex(self.got["hang-head-script"]["error"], "still blank after .* waiting for http.*/dead")

    def test_first_answer_is_waited_for_longer_than_polling(self):
        self.assertEqual(self.got["late-2s"]["m"]["h1"]["top_px"], self.got["quiet"]["m"]["h1"]["top_px"] + 200)
        self.assertEqual(self.got["late-2s"]["notes"], [])

    def test_broken_stylesheet_is_named(self):
        self.assertRegex(self.got["cut-css"]["notes"][0], "connection broke while loading .*/cut")

    def test_page_that_never_answers_is_an_error(self):
        self.assertIn("no answer after", self.got["dead"]["error"])


class Output(unittest.TestCase):
    def run_main(self, shoot, *more):
        P, out = load(), io.StringIO()
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(out), mock.patch.object(P, "shoot", shoot), \
                mock.patch("sys.argv", ["page_compare.py", "http://ours.test", "http://ref.test", "--block", "h=h1", "--out", d, *more]):
            code = P.main()
            saved = None
            with contextlib.suppress(FileNotFoundError), open(os.path.join(d, "page_compare.json")) as f:
                saved = json.load(f)
            return code, out.getvalue(), saved

    def test_one_plain_line_for_each_dead_page(self):
        code, out, _ = self.run_main(lambda *a: {"error": "no answer after 30 s"})
        self.assertEqual((code, out), (2, "could not measure http://ours.test: no answer after 30 s\ncould not measure http://ref.test: no answer after 30 s\n"))

    def early(self, ours, ref, *more):
        def shoot(url, sels, vw, vh, png):
            from PIL import Image
            Image.new("RGB", (4, 4)).save(png)
            how = ref if "ref" in url else ours
            return {"m": {"h": {"width_pct": 50, "font_px": 20, "height_px": 30, "top_px": 0}}, "notes": ["still busy"] if how else [], "early": how}
        code, out, saved = self.run_main(shoot, *more)
        self.assertEqual(saved["passed"], code == 0)
        self.assertEqual("PASS" in out, code == 0)
        return code, out, saved["notes"]

    def test_page_measured_early_is_never_a_pass(self):
        code, out, notes = self.early("", "polling")
        self.assertEqual((code, notes), (3, ["reference: still busy"]))
        self.assertIn("note: reference: still busy\nside by side", out)
        self.assertIn("NOT FINISHED", out)

    def test_named_polling_covers_one_page_only(self):
        chat = ("--ok", "busy-reference=the chat polls")
        self.assertEqual(self.early("", "polling", *chat)[0], 0)
        self.assertEqual(self.early("polling", "polling", *chat)[0], 3)
        self.assertEqual(self.early("polling", "", *chat)[0], 3)

    def test_unanswered_address_cannot_be_named(self):
        for who in ("ours", "reference"):
            busy = {"ours": "", "ref": "", ("ref" if who == "reference" else who): "unanswered"}
            self.assertEqual(self.early(busy["ours"], busy["ref"], "--ok", f"busy-{who}=the chat polls")[0], 3)


if __name__ == "__main__":
    unittest.main()
