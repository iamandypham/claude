"""research.py on a bad network and on malformed pages (Andy 25 Dec 2026: "Test the bad conditions too: huge accounts, slow networks, old
devices, a dropped connection"). A server on 127.0.0.1 plays the bad pages; the time limit is shortened."""
import contextlib
import html
import importlib.util
import io
import os
import random
import re
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.environ.get("RESEARCH_PY") or os.path.join(ROOT, ".claude/skills/research/scripts/research.py")
spec = importlib.util.spec_from_file_location("research_net", SCRIPT)
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)
PAGE = b"<html><h1>Why members leave</h1><p>" + b"They stop reading the alerts and go quiet. " * 20 + b"</p></html>"


class Bad(BaseHTTPRequestHandler):
    hits, stop = [], threading.Event()

    def log_message(self, *a):
        pass

    def head(self, **h):
        self.send_response(200)
        for k, v in h.items():
            self.send_header(k.replace("_", "-"), str(v))
        self.end_headers()

    def do_GET(self):
        self.hits.append(self.path)
        kind = self.path.split("/")[1]
        with contextlib.suppress(OSError):
            if kind == "endless":  # no stated length; it would go on, 3 s is enough here
                self.head()
                for _ in range(150):
                    self.wfile.write(b"<p>and so on</p>")
                    if self.stop.wait(0.02):
                        break
            elif kind == "cut" or kind == "cutonce" and self.hits.count(self.path) == 1:
                self.head(Content_Length=len(PAGE))
                self.wfile.write(PAGE[:500])
            elif kind == "cutchunk" or kind == "cutchunkonce" and self.hits.count(self.path) == 1:
                self.head(Transfer_Encoding="chunked")
                self.wfile.write(b"1f4\r\n" + PAGE[:300])
            elif kind == "slow":  # steady, whole after 0.2 s
                self.head(Content_Length=len(PAGE))
                for i in range(0, len(PAGE), 90):
                    self.wfile.write(PAGE[i:i + 90])
                    self.stop.wait(0.02)
            else:
                self.head(**({} if kind == "nolength" else {"Content_Length": len(PAGE)}))
                self.wfile.write(PAGE)


class BadNetwork(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Bad)
        cls.server.daemon_threads, cls.server.block_on_close = True, False
        threading.Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        cls.base = "http://127.0.0.1:%d/" % cls.server.server_port

    @classmethod
    def tearDownClass(cls):
        Bad.stop.set()
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        Bad.hits.clear()
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        env = {"RESEARCH_DIR": d.name, "RESEARCH_PASSES": os.path.join(d.name, "passes.jsonl"), "RESEARCH_RUNS": os.path.join(d.name, "runs.jsonl"), "no_proxy": "127.0.0.1"}
        for p in (mock.patch.dict(os.environ, env), mock.patch.object(R.time, "sleep")):  # no 2 s wait before a second try
            p.start()
            self.addCleanup(p.stop)

    def run_(self, *a):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = R.main(["research.py", *a])
        return code, out.getvalue()

    def read(self, *paths):
        return self.run_("read", *(self.base + p for p in paths))

    def test_a_page_that_never_ends_is_given_up(self):
        t = time.monotonic()
        with mock.patch.object(R, "LIMIT", 0.4, create=True):
            code, out = self.read("endless/1", "slow/1")
        self.assertLess(time.monotonic() - t, 1.5)
        self.assertIn("NOT OPENED " + self.base + "endless/1: TimeoutError: still loading", out)
        self.assertEqual((code, Bad.hits.count("/endless/1"), [r["link"] for r in R.rows() if r["kind"] == "open"]), (0, 1, [self.base + "slow/1"]))

    def test_a_silent_server_gets_25_s_twice(self):
        with mock.patch.object(R.urllib.request, "urlopen", side_effect=TimeoutError("timed out")) as ask:
            self.assertEqual(self.read("dead/1")[0], 2)
        self.assertEqual([c.kwargs["timeout"] for c in ask.call_args_list], [25, 25])

    def test_a_page_cut_off_halfway_is_not_opened(self):
        for path in ("cut/1", "cutchunk/1"):
            code, out = self.read(path)
            self.assertEqual((code, "cut off after" in out, Bad.hits.count("/" + path)), (2, True, 2), path)
        self.assertEqual(self.read("cutonce/1", "cutchunkonce/1", "nolength/1")[0], 0)
        opened = [r["file"] for r in R.rows() if r["kind"] == "open"]
        self.assertEqual(len(opened), 3)
        for name in opened:
            with open(os.path.join(R.folder(), name)) as f:
                self.assertEqual(f.read().count("They stop reading"), 20)

    def test_cut_off_pages_are_failed_tries_and_one_whole_page_means_the_web_is_up(self):
        self.run_("start", "show-head", "rerun", "why do people cancel the day before?", "--first", "add a reminder that morning")
        self.read("cut/1", "cut/2", "cut/3")
        down = ("done", "show-head", "every page broke off halfway", "--down")
        self.assertEqual(self.run_(*down)[0], 1)
        self.read("cut/4")
        self.assertEqual(self.run_(*down)[0], 0)
        self.run_("start", "show-head", "rerun", "which reminder lifts far bookings?", "--first", "add a reminder that morning")
        self.read("cut/1", "cut/2", "cut/3", "cut/4", "ok/1")
        self.assertIn("1 pages opened", self.run_(*down)[1])

    def test_check_reads_the_ledger_as_often_for_many_links_as_for_few(self):
        reads = []
        for n in (2, 40):
            w = os.path.join(R.folder(), "work.md")
            for i in range(n):
                R.add({"kind": "note", "link": f"https://a{i}.test/p", "fact": "42% leave", "use": "moved it", "flop": False, "via": "browser"})
            with open(w, "w") as f:
                f.write("\n".join(f"https://a{i}.test/p" for i in range(n)))
            with mock.patch.object(R, "rows", side_effect=R.rows) as rows:
                self.assertEqual(self.run_("check", "--small", w)[0], 0)
            reads.append(rows.call_count)
        self.assertEqual(reads[0], reads[1])


def plain_before(t):
    """plain() as it was until 25 Dec 2026: right on every page, but its time grew with the square of a malformed one."""
    t = re.sub(r"(?s)<(script|style|svg|noscript|template)\b.*?</\1>", " ", t or "")
    t = re.sub(r"(?i)<(p|h\d|li|br|div|tr|blockquote|section|article)\b[^>]*>", "\n", t)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    return re.sub(r"\n\s*\n+", "\n", re.sub(r"[ \t\r\f\v]+", " ", t)).strip()


class Plain(unittest.TestCase):
    PARTS = ["<p>One &amp; two</p>", "<P CLASS=X>Upper</P>", "<!-- a <b>note</b> > here -->", "<!-- <script> -->", "<![CDATA[ x < y > z ]]>", "3 < 4 and 5 > 2",
             "<div><div><ul><li>deep</li></ul></div></div>", '<a title="a > b" href="/x">link</a>', "<script>if (a<b) go('</p>')</script>", "<SCRIPT>big()</SCRIPT>",
             "<style>p{}</style>", "<svg><script>1</script><path/></svg>", "<script>", "</script>", "<svg", "<template><p>t</p></template>", "<noscript>no</noscript>",
             "<", ">", "<>", "< p>", "</", "\n\n \n", "\xa0\n\xa0", "&lt;script&gt;", "&#39;&bogus;", "<br/>", "<h2\n>Head</h2\n>", "<pre>  a\tb</pre>", "<scripts>s</scripts>", "\u00e9\u4e2d", ""]

    def test_same_text_as_before(self):
        rnd = random.Random(25)
        pages = self.PARTS + ["<html><body>%s</body></html>" % x for x in self.PARTS]
        pages += ["".join(rnd.choices(self.PARTS, k=rnd.randint(2, 25))) for _ in range(1500)]
        for p in pages + [None]:
            self.assertEqual(R.plain(p), plain_before(p), p)

    def test_a_malformed_page_does_not_take_minutes(self):
        for bit in ("<script>", "< ", "<p ", "<svg><style>"):
            t = time.process_time()
            R.plain(bit * (100_000 // len(bit)))
            self.assertLess(time.process_time() - t, 0.3, bit)


if __name__ == "__main__":
    unittest.main()
