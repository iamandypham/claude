"""Research counts and quote checks that let wrong work through or blocked good work (audit, 25 Dec 2026). No network."""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import tempfile
import unittest
import zipfile
from unittest import mock

from property import ROOT

SCRIPT = os.path.join(ROOT, ".claude/skills/research/scripts/research.py")


def load(path):
    spec = importlib.util.spec_from_file_location("research_audit", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


R = load(SCRIPT)
A, B = "https://a.example/a", "https://b.example/b"
TRUE, FAKE = "They stop reading the alerts and go quiet", "I would pay double for this group today"
PAGE = "<p>" + (TRUE + ". ") * 20 + "</p>"
WORD = "word/document.xml"


class Case(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d = d.name
        self.runs = os.path.join(self.d, "runs", "runs.jsonl")
        env = mock.patch.dict(os.environ, RESEARCH_DIR=os.path.join(self.d, "research"), RESEARCH_RUNS=self.runs,
                              RESEARCH_PASSES=os.path.join(self.d, "passes", "p.jsonl"))
        env.start()
        self.addCleanup(env.stop)
        self.web(lambda url, tries=2: PAGE)

    def web(self, fetch):
        p = mock.patch.object(R, "fetch", fetch)
        p.start()
        self.addCleanup(p.stop)

    def run_(self, *a, script=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = (script or R).main(["research.py", *a])
        return code, out.getvalue()

    def file(self, name, text):
        path = os.path.join(self.d, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(text if isinstance(text, bytes) else text.encode())
        return path

    def office(self, name, parts, rels=None):
        """rels: {part: address its link rId1 goes to}"""
        path = os.path.join(self.d, name)
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:  # stored as plain bytes, code that never unpacks would pass
            for part, xml in parts.items():
                z.writestr(part, xml)
            for part, link in (rels or {}).items():
                z.writestr("%s/_rels/%s.rels" % tuple(part.rsplit("/", 1)), '<Relationships><Relationship Id="rId1" Target="%s"/></Relationships>' % link)
        return path

    def note(self, link, *more, fact="shows rose from 40 to 52 percent", use="moved the reminder"):
        return self.run_("note", link, fact, "--use", use, *more)

    def small(self, *files):
        return self.run_("check", "--small", *files)


class Quotes(Case):
    def test_a_note_or_the_draft_itself_does_not_prove_a_quote(self):
        self.run_("read", A)
        w = self.file("r.md", f'One said "{FAKE}" ({A}).')
        self.note(A, fact=f'Buyer: "{FAKE}"')
        self.assertIn("QUOTES NOT FOUND", self.small(w)[1])
        self.run_("read", w)
        self.assertEqual(self.small(w)[0], 1)
        self.note(A, "--via", "browser", fact=f'Buyer: "{FAKE}"')  # no saved text, so the note is the record
        self.assertEqual(self.small(w)[0], 0)

    def test_word_quote_with_a_clickable_source_is_checked(self):
        self.run_("read", A)
        xml = '<w:p><w:r><w:t>One said "%s" </w:t></w:r><w:hyperlink r:id="rId1"><w:r><w:t>a member</w:t></w:r></w:hyperlink></w:p>'
        for quote, code in ((FAKE, 1), (TRUE, 0)):
            self.assertEqual(self.small(self.office("r.docx", {WORD: xml % quote}, {WORD: A}))[0], code, quote)
        own = '<w:p><w:r><w:t>Say "%s" on the call.</w:t></w:r></w:p>' % FAKE  # names no source
        self.assertEqual(self.small(self.office("r.docx", {WORD: own + xml % TRUE}, {WORD: A}))[0], 0)

    def test_pdf_quote_with_a_clickable_source_is_checked_across_lines(self):
        self.run_("read", A)
        w = self.file("r.pdf", b"%%PDF-1.4 /URI (%s)" % A.encode())
        for quote, code in ((FAKE, 1), (TRUE, 0)):
            with mock.patch.object(R, "pdf", lambda raw: 'A member told us "%s" last week.' % quote.replace(" the ", "\n the ").replace(" for ", "\n for ")):
                self.assertEqual(self.small(w)[0], code, quote)

    def test_word_split_by_editing_is_one_word(self):
        self.run_("read", A)
        xml = '<w:p><w:r><w:t>"They stop rea</w:t></w:r><w:r><w:rPr><w14:ligatures w14:val="none"/></w:rPr><w:t>ding the alerts and go quiet" (%s)</w:t></w:r></w:p>' % A
        self.assertEqual(self.small(self.office("r.docx", {WORD: xml}))[0], 0)

    def test_word_table_row_with_the_source_in_the_next_cell_is_checked(self):
        self.run_("read", A)
        xml = '<w:tr><w:tc><w:p><w:r><w:t>"%s"</w:t></w:r></w:p></w:tc><w:tc><w:p><w:hyperlink r:id="rId1"><w:r><w:t>a member</w:t></w:r></w:hyperlink></w:p></w:tc></w:tr>'
        for quote, code in ((FAKE, 1), (TRUE, 0)):
            self.assertEqual(self.small(self.office("r.docx", {WORD: xml % quote}, {WORD: A}))[0], code, quote)

    def test_a_saved_page_with_a_stray_zero_byte_does_not_stop_the_check(self):
        self.web(lambda url, tries=2: PAGE + "\0")
        self.run_("read", A)
        self.assertEqual(self.small(self.file("r.md", f'One said "{TRUE}" ({A}).'))[0], 0)

    def test_footnotes_are_read(self):
        self.run_("read", A)
        notes = '<w:p><w:r><w:t>"%s" (%s)</w:t></w:r></w:p>' % (FAKE, A)
        for part in ("word/footnotes.xml", "word/endnotes.xml"):
            self.assertIn(FAKE, self.small(self.office("r.docx", {WORD: "<w:p/>", part: notes}))[1])


class Files(Case):
    def test_powerpoint_is_read(self):
        self.run_("read", A)
        s = "ppt/slides/slide1.xml"
        xml = '<a:p><a:r><a:rPr><a:hlinkClick r:id="rId1"/></a:rPr><a:t>"%s"</a:t></a:r></a:p></p:txBody></p:sp><p:clrMapOvr/>'
        out = self.small(self.office("d.pptx", {s: xml % FAKE}, {s: B}))[1]
        self.assertIn("NEVER OPENED", out)
        self.assertIn(FAKE, out)
        self.assertEqual(self.small(self.office("d.pptx", {s: xml % TRUE}, {s: A}))[0], 0)

    def test_a_file_that_is_not_text_is_refused(self):
        self.assertIn("CAN'T READ", self.small(self.file("d.key", b"PK\x03\x04\0\0"))[1])

    def test_a_folder_is_checked_without_the_saved_pages(self):
        self.web(lambda url, tries=2: PAGE + " https://other.example/z")
        self.run_("read", A)
        self.file("work/r.md", A)
        os.environ["RESEARCH_DIR"] = shutil.move(os.environ["RESEARCH_DIR"], os.path.join(self.d, "work", "research"))
        self.assertEqual(self.small(os.path.join(self.d, "work"))[0], 0)
        self.file("work/index.htm", f'<a href="{B}">x</a>')
        self.assertIn(B, self.small(os.path.join(self.d, "work"))[1])

    def test_a_folder_with_nothing_to_check_does_not_pass(self):
        self.file("empty/data.csv", "a,b")
        self.assertEqual(self.small(os.path.join(self.d, "empty"))[0], 1)

    def test_links_from_the_site_root_and_escaped_names_are_not_missing(self):
        self.file("a&b.html", "x")
        w = self.file("p.html", '<a href="/pricing">p</a> <a href="a&amp;b.html">b</a>')
        self.assertEqual(self.small(w)[0], 0)
        w = self.file("p.html", '<a href="gone.html">p</a>')
        self.assertEqual(self.small(w)[0], 1)

    def test_local_word_and_pdf_files_open_as_words(self):
        w = self.office("a.docx", {WORD: "<w:p><w:r><w:t>%s</w:t></w:r></w:p>" % TRUE})
        p = self.file("a.pdf", "%PDF-1.4 1 0 obj")
        with mock.patch.object(R, "pdf", lambda raw: TRUE + " after a month"):
            for f in (w, p):
                code, out = self.run_("read", f)
                self.assertEqual((code, TRUE in out), (0, True), f)
        self.assertEqual(self.run_("read", self.file("shot.png", b"\x89PNG"))[0], 2)


class Links(Case):
    def test_forum_threads_are_different_pages(self):
        f = "https://forum.example/showthread.php?"
        self.assertNotEqual(R.key(f + "t=100"), R.key(f + "t=200"))
        self.assertNotEqual(R.key(f + "100-a"), R.key(f + "200-b"))
        self.assertEqual(R.key("https://youtube.com/watch?v=a&t=5"), R.key("https://youtube.com/watch?v=a"))

    def test_one_post_under_two_addresses_is_one_source(self):
        for a, b in (("https://youtu.be/abc?t=5", "https://www.youtube.com/watch?v=abc"), ("https://youtube.com/shorts/abc", "https://youtu.be/abc?si=x"),
                     ("https://youtu.be/abc?feature=shared", "https://youtube.com/watch?v=abc"),
                     ("https://twitter.com/a/status/1?s=20", "https://x.com/a/status/1")):
            self.assertEqual((R.key(a), R.host(a), R.place(a)), (R.key(b), R.host(b), R.place(b)))
            self.assertTrue(R.social(a))
        self.assertNotEqual(R.key("https://youtu.be/abc"), R.key("https://youtu.be/abd"))

    def test_the_two_apple_places_are_apart(self):
        self.assertEqual(len({R.place("https://%s.apple.com/x" % h) for h in ("apps", "podcasts")}), 2)
        self.assertEqual(R.place("https://ux.stackexchange.com/q/1"), "stackexchange.com")

    def test_whop_store_named_like_a_whop_page(self):
        self.assertTrue(R.social("https://whop.com/trends-trading/"))
        for x in ("trends/", "blog/x", "blog", "docs?a=1"):
            self.assertFalse(R.social("https://whop.com/" + x), x)

    def test_links_are_cut_where_the_address_ends(self):
        wiki = "https://en.example/wiki/Churn_(business)"
        for text, link in ((f"**{A}**", A), (f"*{A}*", A), (f"\u201c{A}\u201d", A), (f"{A}\u2014then", A), (wiki, wiki), (f"[w]({wiki})", wiki), (f"({A})", A), (f"[a]({A}).", A)):
            self.assertEqual(list(R.cited([self.file("l.md", text)]).values()), [link], text)

    def test_pdf_from_the_web_keeps_its_signs(self):
        words = "p < 0.05 overall.\nShow rate rose twelve points.\nr > 0.3 & up. " * 8

        class Page(io.BytesIO):
            headers = None
        with mock.patch.object(R, "fetch", FETCH), mock.patch.object(R, "pdf", lambda raw: words), \
                mock.patch.object(R.urllib.request, "urlopen", lambda *a, **k: Page(b"%PDF-1.4")):
            text = R.open_one("https://s.example/study.pdf")
        self.assertIn("p < 0.05 overall.\nShow rate rose twelve points.\nr > 0.3 & up.", text)


FETCH = R.fetch


class Notes(Case):
    ZERO = [x for k in ("sources", "sites", "social", "places", "flops", "winners") for x in ("--" + k, "0")]

    def test_via_read_needs_the_page_opened(self):
        for via in ("read", "Read", "", " "):
            self.assertEqual(self.note(A, "--via", via)[0], 1, via)
        self.assertEqual(self.note(A, "--via", "virlo")[0], 0)
        self.run_("read", B)
        self.assertEqual(self.note(B, "--via", "read")[0], 0)

    def test_a_second_note_keeps_the_first_fact_and_mark(self):
        self.run_("read", A, B)
        self.note(A, "--winner", "Daniel Priestley")
        self.note(A, fact="one button on the whole page", use="cut our second button")
        self.note(B, "--flop")
        self.note(B)
        have = R.count()
        self.assertEqual((have["sources"], have["winners"], have["flops"]), (2, 1, 1))
        out = self.run_("table")[1]
        self.assertIn("52 percent", out)
        self.assertIn("one button", out)
        self.assertIn("winner: Daniel Priestley", out)
        self.note(A, "--flop")  # a page is never both
        self.assertEqual((R.count()["winners"], R.count()["flops"]), (0, 2))

    def test_the_next_job_does_not_pass_on_the_last_jobs_notes(self):
        want = [*self.ZERO, "--sources", "1", "--winners", "1"]
        one, two = self.file("one.md", "Our first page."), self.file("two.md", "Nothing was looked up.")
        self.run_("read", A, B)
        self.note(A, "--winner", "Daniel Priestley")
        self.assertEqual(self.run_("check", *want, one)[0], 0)
        code, out = self.run_("check", *want, two)
        self.assertEqual((code, "earlier job" in out), (1, True))
        self.file("one.md", "Our first page, fixed.")
        self.assertEqual(self.run_("check", *want, one)[0], 0)
        self.assertEqual(self.run_("check", *want, one, two)[0], 0)
        self.assertEqual(self.run_("check", *want, two)[0], 0)  # now of the same job, also on its own
        three = self.file("three.md", f"Built on {A}")
        self.assertEqual(self.run_("check", *want, three)[0], 0)
        four = self.file("four.md", "Another one.")
        self.note(B, "--winner", "Alex Hormozi")
        self.assertEqual(self.run_("check", *want, four)[0], 0)
        self.assertEqual(self.run_("check", *want, one)[0], 0)

    def test_an_app_without_reviews_is_not_a_source(self):
        app = {"trackViewUrl": "https://apps.apple.com/us/app/x/id1", "trackId": 1, "trackName": "X"}
        review = {"im:rating": {"label": "1"}, "updated": {"label": "2026-01-02"}, "title": {"label": "Bad"}, "content": {"label": "It logs me out"}}
        for feed, code in (({}, 2), ({"entry": review}, 0), ({"entry": [review, review]}, 0)):
            shutil.rmtree(os.environ["RESEARCH_DIR"], ignore_errors=True)
            self.web(lambda url, tries=2: json.dumps({"results": [app]} if "search" in url else {"feed": feed}))
            self.assertEqual(self.run_("reviews", "x")[0], code)
            self.assertEqual([x["kind"] for x in R.rows()], [] if code else ["open"])

    def test_reviews_with_the_web_down_is_a_failed_try(self):
        self.web(mock.Mock(side_effect=TimeoutError("slow")))
        self.assertEqual(self.run_("reviews", "x")[0], 2)
        self.assertEqual([x["kind"] for x in R.rows()], ["refused"])


class HeadRuns(Case):
    ASK = "do reminder texts lift shows on far bookings?"
    LINKS = ["https://a.com/1", "https://b.com/1", "https://news.ycombinator.com/item?id=1"]

    def start(self, ask=ASK):
        return self.run_("start", "show-head", "rerun", ask, "--first", "add a reminder in the morning")

    def done(self, *a, script=None):
        return self.run_("done", "show-head", "moved the reminder to the morning", *a, script=script)

    def keep(self, opened=True):
        for x in self.LINKS:
            if opened:
                R.add({"kind": "open", "link": x, "chars": 900, "file": "x"})
            R.add({"kind": "note", "link": x, "fact": "f", "use": "u", "flop": False, "winner": None, "via": "read"})

    def test_empty_searches_and_typos_are_not_the_web_being_down(self):
        self.start()
        self.web(lambda url, tries=2: '{"hits":[],"posts":[],"results":[]}')
        self.run_("search", "zzqx blorp")
        self.run_("read", *["typo%d.md" % n for n in range(5)])
        self.assertIn("not down: 0 failed", self.done("--down")[1])
        self.web(mock.Mock(side_effect=TimeoutError("slow")))
        self.run_("read", *["https://a.com/1"] * 5)
        self.assertIn("not down: 1 failed", self.done("--down")[1])
        self.run_("search", "cancel discord", "--in", "hn,bluesky,lemmy")
        self.assertIn("RESEARCH down", self.done("--down")[1])

    def test_a_broken_line_does_not_hide_the_log(self):
        self.start()
        self.keep()
        self.assertEqual(self.done("--changed", "yes")[0], 0)
        with open(self.runs, "a") as f:
            f.write('{"head": "show-h\n')
        code, out = self.start()
        self.assertEqual((code, "already asked" in out, "broken line" in out), (1, True, True))

    def test_old_pages_do_not_count_when_the_question_comes_back(self):
        self.file("runs/runs.jsonl", json.dumps({"head": "show-head", "question": self.ASK, "at": "2026-01-01T00:00:00+00:00", "sources": [R.key(x) for x in self.LINKS]}) + "\n")
        self.assertEqual(self.start()[0], 0)
        self.keep()
        self.assertIn("sources: 0 of 3", self.done("--changed", "yes")[1])

    def test_done_twice_in_one_run_keeps_its_own_pages(self):
        self.start()
        self.keep()
        self.assertEqual([self.done("--changed", "yes")[0] for _ in range(2)], [0, 0])

    def test_pages_opened_before_this_run_do_not_count(self):
        self.keep()
        self.start()
        self.keep(opened=False)
        self.assertIn("sources: 0 of 3", self.done("--changed", "yes")[1])

    def test_done_works_where_only_the_rules_kit_is_installed(self):
        path = os.path.join(self.d, "kit/.claude/skills/research/scripts/research.py")
        os.makedirs(os.path.dirname(path))
        shutil.copy(SCRIPT, path)
        self.start()
        self.keep()
        code, out = self.done("--changed", "yes", script=load(path))
        self.assertEqual(code, 0)
        self.assertRegex(out, r"build [0-9a-f]{8}")
