"""claude-editor: design_rules.py install under good and bad networks. Invented fonts, a server on 127.0.0.1.
No test measures time, so a busy machine can't fail them.
"""
import collections
import contextlib
import http.server
import importlib.util
import io
import os
import random
import re
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
import zipfile
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RULES = os.path.join(ROOT, ".claude", "skills", "claude-editor", "scripts", "design_rules.py")
FILES = {"Montserrat": ["Montserrat-ExtraBold.ttf", "Montserrat-Black.ttf"], "Inter": ["Inter.zip"],
         "Inter Display": ["Inter.zip"], "TeXGyreHeros": ["texgyreheros-bold.otf", "texgyreheros-regular.otf"],
         "Source Serif 4": ["SourceSerif4%5Bopsz%2Cwght%5D.ttf"]}
SIZES = {"Montserrat-ExtraBold.ttf": 455468, "Montserrat-Black.ttf": 462844, "texgyreheros-bold.otf": 135204,
         "texgyreheros-regular.otf": 133600, "SourceSerif4%5Bopsz%2Cwght%5D.ttf": 1209508}
IN_ZIP = [f"{f}-{w}.otf" for f in ("Inter", "InterDisplay") for w in ("Bold", "SemiBold", "ExtraBold", "Black")]
NAMES = sorted(list(SIZES) + IN_ZIP)
OK_LINES = [f"ok {f}" for f in FILES]


def fake_font(name, size):
    """Right first bytes and a one-table directory around random bytes."""
    magic = b"OTTO" if name.endswith(".otf") else b"\0\1\0\0"
    return magic + struct.pack(">HHHH", 1, 0, 0, 0) + b"glyf" + struct.pack(">III", 0, 28, size - 28) + \
        random.Random(name).randbytes(size - 28)


def content(scale=1.0, filler=31_600_000):
    """{served file: bytes}, sized like the real downloads (Inter zip: 34 MB, of which our 8 fonts take 2 MB)."""
    out = {n: fake_font(n, max(64, int(s * scale))) for n, s in SIZES.items()}
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as f:
        f.writestr("Inter.ttc", bytes(int(filler * scale)), zipfile.ZIP_STORED)
        f.writestr("web/Inter-Bold.otf", b"not ours: wrong folder")
        f.writestr("extras/otf/Inter-Regular.otf", b"not ours: wrong weight")
        for n in IN_ZIP:
            f.writestr("extras/otf/" + n, fake_font(n, max(64, int(257000 * scale))))
    out["Inter.zip"] = z.getvalue()
    return out


class Server(http.server.ThreadingHTTPServer):
    """delay: s before each answer. rate: bytes/s shared by all connections. dead: files that never answer.
    cut: files whose connection drops halfway. html: files answered with a web page. meet: a Barrier every request
    waits at. ranges: honour Range (True), ignore it (False), "whole" (206, whole file), "wrong" (206, other bytes).
    drops: how many of the next answers for the zip drop halfway."""
    daemon_threads = True
    request_queue_size = 64

    def __init__(self, files):
        super().__init__(("127.0.0.1", 0), Handler)
        self.files, self.delay, self.rate, self.ranges = files, 0, None, True
        self.dead, self.cut, self.html, self.hits, self.sent = set(), set(), set(), [], 0
        self.zip_ranges = collections.Counter()  # the Range header of every request for the zip (None = all of it)
        self.lock, self.free, self.stop = threading.Lock(), 0.0, threading.Event()
        self.hang, self.meet, self.drops = 5, None, 0
        self.base = f"http://127.0.0.1:{self.server_address[1]}/"
        threading.Thread(target=self.serve_forever, args=(0.01,), daemon=True).start()

    def handle_error(self, *a):
        pass  # clients that give up are part of the tests


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        s, name = self.server, os.path.basename(self.path)
        with s.lock:
            s.hits.append(name)
            if name == "Inter.zip":
                s.zip_ranges[self.headers.get("Range")] += 1
        if s.meet:
            with contextlib.suppress(threading.BrokenBarrierError):
                s.meet.wait(10)
        if name in s.dead:
            s.stop.wait(s.hang)
            return
        time.sleep(s.delay)
        body, status = (b"<html>Not here</html>", 200) if name in s.html else (s.files[name], 200)
        m = re.fullmatch(r"bytes=(\d+)-(\d+)", self.headers.get("Range", "")) if s.ranges else None
        if m:
            a, b = int(m[1]), int(m[2]) + 1
            body, status = {"whole": body, "wrong": body[:b - a]}.get(s.ranges, body[a:b]), 206
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        with s.lock:
            drop = name == "Inter.zip" and s.drops > 0
            s.drops -= drop
        if drop or name in s.cut:
            body = body[:len(body) // 2]
        for i in range(0, len(body), 16384):
            part = body[i:i + 16384]
            if s.rate:
                with s.lock:
                    s.free = max(s.free, time.monotonic()) + len(part) / s.rate
                    wait = s.free - time.monotonic()
                time.sleep(max(0, wait))
            self.wfile.write(part)
            with s.lock:
                s.sent += len(part)


def load(path, base, zip_bytes):
    """design_rules.py from path, its downloads pointed at the local server. Works for the old code too."""
    spec = importlib.util.spec_from_file_location("rules_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    new = hasattr(mod, "ZIP_FONTS")
    mod.FONTS = {fam: ("free", [("zip:" if f.endswith(".zip") and not new else "") + base + f for f in files]
                       if new or fam != "Inter Display" else [], "") for fam, files in FILES.items()}
    if new:
        z = zipfile.ZipFile(io.BytesIO(zip_bytes))
        entries = sorted(z.infolist(), key=lambda i: i.header_offset)
        ends = [i.header_offset for i in entries[1:]] + [z.start_dir]
        mod.ZIP_FONTS = {base + "Inter.zip": {
            os.path.basename(i.filename): (i.header_offset, end - i.header_offset, i.CRC)
            for i, end in zip(entries, ends) if os.path.basename(i.filename) in IN_ZIP and "/otf/" in i.filename}}
    return mod


def expected(files):
    z = zipfile.ZipFile(io.BytesIO(files["Inter.zip"]))
    return {**{n: files[n] for n in SIZES}, **{n: z.read("extras/otf/" + n) for n in IN_ZIP}}


class Install(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = content(0.01)
        cls.want = expected(cls.files)

    def setUp(self):
        self.srv = Server(self.files)
        self.d = tempfile.mkdtemp()
        self.mod = load(RULES, self.srv.base, self.files["Inter.zip"])

    def tearDown(self):
        self.srv.stop.set()
        self.srv.shutdown()
        self.srv.server_close()
        shutil.rmtree(self.d)

    def run_install(self, *flags):
        """(exit code, stdout lines, stderr). An uncaught error counts as a crash, not as a report."""
        out, err, real = io.StringIO(), io.StringIO(), urllib.request.urlopen

        def urlopen(req, timeout=None):
            """The real one, but a dead file's time limit (if the code sets one) passes at once."""
            url = getattr(req, "full_url", req)
            return real(req, timeout=0.2 if timeout and os.path.basename(url) in self.srv.dead else timeout)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
                mock.patch.object(urllib.request, "urlopen", urlopen):
            try:
                code = self.mod.main(["design_rules.py", "install", self.d, *flags])
            except Exception as e:
                code = f"crashed: {e!r}"
        return code, out.getvalue().splitlines(), err.getvalue()

    def on_disk(self):
        out = {}
        for n in os.listdir(self.d):
            with open(os.path.join(self.d, n), "rb") as f:
                out[n] = f.read()
        return out

    def put(self, name, data):
        with open(os.path.join(self.d, name), "wb") as f:
            f.write(data)

    def test_same_files_as_before_and_only_the_needed_bytes(self):
        code, out, _ = self.run_install()
        self.assertEqual((code, out), (0, OK_LINES))
        self.assertEqual(self.on_disk(), self.want)
        self.assertLess(self.srv.sent, len(self.files["Inter.zip"]) / 2)

    def test_file_mode_follows_umask(self):
        self.run_install()
        self.put("plain", b"")
        modes = {os.stat(os.path.join(self.d, n)).st_mode for n in ("plain", *NAMES)}
        self.assertEqual(len(modes), 1)

    def test_downloads_run_side_by_side(self):
        self.srv.meet = threading.Barrier(len(NAMES))  # opens only when all 13 requests are open at the same moment
        self.assertEqual(self.run_install()[0], 0)
        self.assertFalse(self.srv.meet.broken)

    def test_bad_range_answers_fall_back_to_the_whole_zip_once(self):
        for ranges in (False, "whole", "wrong"):
            with self.subTest(ranges=ranges):
                self.srv.ranges = ranges
                self.srv.zip_ranges.clear()
                self.assertEqual(self.run_install("--force")[0], 0)
                self.assertEqual(self.on_disk(), self.want)
                self.assertEqual(self.srv.zip_ranges[None], 1)

    def test_a_dropped_piece_is_asked_for_once_more(self):
        self.srv.drops = 1
        self.assertEqual(self.run_install()[0], 0)
        self.assertEqual(self.on_disk(), self.want)
        self.assertEqual(sorted(self.srv.zip_ranges.values()), [1] * (len(IN_ZIP) - 1) + [2])
        self.assertNotIn(None, self.srv.zip_ranges)

    def test_range_answer_is_not_read_past_the_size_asked_for(self):
        self.srv.ranges, self.srv.cut = "whole", {"Inter.zip"}  # reading on would end in "connection dropped"
        with self.assertRaisesRegex(ValueError, "more than"):
            self.mod.fetch(self.srv.base + "Inter.zip", 0, 100)

    def test_second_run_downloads_nothing_and_force_downloads_again(self):
        self.run_install()
        self.srv.hits.clear()
        code, out, _ = self.run_install()
        self.assertEqual((code, out[:5], self.srv.hits), (0, OK_LINES, []))
        self.assertEqual(self.run_install("--force")[0], 0)
        self.assertEqual(set(self.srv.hits), set(self.files))

    def test_empty_cut_and_missing_files_are_downloaded_again(self):
        self.run_install()
        self.srv.hits.clear()
        self.put("Montserrat-Black.ttf", b"")
        self.put("texgyreheros-bold.otf", self.want["texgyreheros-bold.otf"][:-9])
        self.put("Inter-Black.otf", self.want["Inter-Black.otf"][:-9])
        os.remove(os.path.join(self.d, "InterDisplay-Bold.otf"))
        self.assertEqual(self.run_install()[0], 0)
        self.assertEqual(self.on_disk(), self.want)
        self.assertEqual(sorted(self.srv.hits),
                         ["Inter.zip", "Inter.zip", "Montserrat-Black.ttf", "texgyreheros-bold.otf"])

    def test_failed_download_never_touches_a_good_font(self):
        for kind in ("cut", "html", "dead"):
            for bad in ("Montserrat-ExtraBold.ttf", "Inter.zip"):
                with self.subTest(kind=kind, file=bad):
                    self.srv.cut, self.srv.html, self.srv.dead = set(), set(), set()
                    self.run_install()
                    getattr(self.srv, kind).add(bad)
                    self.srv.zip_ranges.clear()
                    code, out, err = self.run_install("--force")
                    self.assertEqual(self.on_disk(), self.want)
                    self.assertEqual(code, 1)
                    self.assertIn(bad, err)
                    if bad == "Inter.zip" and kind != "html":  # each piece: dropped = tried twice, silent = once
                        self.assertNotIn(None, self.srv.zip_ranges)
                        self.assertEqual(max(self.srv.zip_ranges.values()), 2 if kind == "cut" else 1)

    def test_dead_host_ends_in_time_names_it_and_the_rest_arrive(self):
        self.srv.dead = {"Montserrat-ExtraBold.ttf"}
        code, out, err = self.run_install()
        self.assertEqual((code, out), (1, OK_LINES[1:]))
        self.assertIn("FAILED Montserrat ", err)
        self.assertRegex(err, "Montserrat-ExtraBold.ttf.*timed out")
        self.assertEqual(sorted(self.on_disk()), [n for n in NAMES if n != "Montserrat-ExtraBold.ttf"])

    def test_trickling_host_hits_the_total_limit(self):
        self.mod.LIMIT = 0.05
        self.srv.rate = 80_000
        code, _, err = self.run_install()
        self.assertEqual(code, 1)
        self.assertIn("not finished", err)

    def test_readers_see_whole_fonts_while_two_installs_run(self):
        self.run_install()
        name = "SourceSerif4%5Bopsz%2Cwght%5D.ttf"
        args = (self.d, True) if hasattr(self.mod, "ZIP_FONTS") else (self.d,)  # the old code always downloads
        failed = []
        runs = [threading.Thread(target=lambda: failed.extend(self.mod.install(*args) for _ in range(3)))
                for _ in range(2)]
        seen = set()
        with contextlib.redirect_stdout(io.StringIO()):
            for t in runs:
                t.start()
            while any(t.is_alive() for t in runs):
                with open(os.path.join(self.d, name), "rb") as f:
                    seen.add(f.read() == self.want[name])
        self.assertEqual(failed, [0] * 6)
        self.assertEqual(seen, {True})
        self.assertEqual(self.on_disk(), self.want)

    def test_ctrl_c_ends_it_with_downloads_still_running(self):
        self.srv.dead, self.srv.hang = {"Montserrat-ExtraBold.ttf", "Inter.zip"}, 60
        self.put("Montserrat-ExtraBold.ttf", b"")
        child = ("import signal, sys; sys.path.insert(0, sys.argv[1]); import test_font_install as t; "
                 "signal.signal(signal.SIGINT, signal.default_int_handler); "  # ignored in a shell's background job
                 "m = t.load(t.RULES, sys.argv[2], t.content(0.01)['Inter.zip']); m.STALL = 60; "
                 "sys.exit(m.main(['', 'install', sys.argv[3]]))")
        p = subprocess.Popen([sys.executable, "-c", child, os.path.dirname(__file__), self.srv.base, self.d],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            while p.poll() is None and (len(self.srv.hits) < len(NAMES) or len(os.listdir(self.d)) < 5):
                time.sleep(0.01)
            p.send_signal(signal.SIGINT)
            err = p.communicate(timeout=30)[1]  # half of what the downloads would take
        finally:
            p.kill()
            p.wait()
        self.assertEqual((p.returncode, err), (130, b"stopped; run install again for the rest\n"))
        got = self.on_disk()
        self.assertEqual(got.pop("Montserrat-ExtraBold.ttf"), b"")
        self.assertEqual(got, {n: self.want[n] for n in SIZES if n in got})

    def test_read_only_folder(self):
        # whole fonts in a read-only folder are fine; a missing one is an error before anything is downloaded
        self.run_install()
        self.srv.hits.clear()
        os.chmod(self.d, 0o555)
        self.assertEqual(self.as_plain_user(), 0)
        os.chmod(self.d, 0o755)
        os.remove(os.path.join(self.d, "Inter-Bold.otf"))
        os.chmod(self.d, 0o555)
        self.assertEqual(self.as_plain_user(), 1)
        os.chmod(self.d, 0o755)
        self.assertEqual(self.srv.hits, [])

    def as_plain_user(self):
        root = os.getuid() == 0  # root may write anywhere
        if root:
            os.setresuid(65534, 65534, 0)
        try:
            return self.run_install()[0]
        finally:
            if root:
                os.setresuid(0, 0, 0)

    def test_folder_that_cannot_be_made(self):
        self.put("file", b"")
        self.d, d = os.path.join(self.d, "file", "fonts"), self.d
        code, _, err = self.run_install()
        self.d = d
        self.assertEqual(code, 1)
        self.assertIn("FAILED every font", err)


class Pins(unittest.TestCase):
    def test_every_zip_in_fonts_has_its_pins(self):
        sys.path.insert(0, os.path.dirname(RULES))
        import design_rules as d
        zips = {u for _, us, _ in d.FONTS.values() for u in us if u.endswith(".zip")}
        self.assertEqual(zips, set(d.ZIP_FONTS))
        for fonts in d.ZIP_FONTS.values():
            self.assertEqual(sorted(fonts), sorted(IN_ZIP))
            spans = sorted((o, o + n) for o, n, _ in fonts.values())
            self.assertTrue(all(a[1] <= b[0] for a, b in zip(spans, spans[1:])))


if __name__ == "__main__":
    unittest.main()
