"""Research that counts what the maker really opened (Andy 24 Dec 2026: "finding numerically more sources especially using
social media to research"). No network: every place is faked."""
import contextlib
import importlib.util
import io
import os
import tempfile
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("research", os.path.join(ROOT, ".claude/skills/research/scripts/research.py"))
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)
PAGE = "<html><script>x()</script><h1>Why members leave</h1><p>" + "They stop reading the alerts &amp; go quiet. " * 20 + "</p></html>"


class Research(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        old, fetch = os.environ.get("RESEARCH_DIR"), R.fetch
        os.environ["RESEARCH_DIR"] = d.name
        os.environ["RESEARCH_PASSES"] = os.path.join(d.name, "passes.jsonl")
        self.addCleanup(os.environ.pop, "RESEARCH_PASSES", None)
        self.addCleanup(lambda: os.environ.pop("RESEARCH_DIR") if old is None else os.environ.__setitem__("RESEARCH_DIR", old))
        self.addCleanup(lambda: setattr(R, "fetch", fetch))
        R.fetch = lambda url, tries=2: PAGE

    def test_head_run_research(self):
        """SW-RESEARCH (Andy 24 Dec 2026: "use our research model in every single run")."""
        os.environ["RESEARCH_RUNS"] = log = os.path.join(os.environ["RESEARCH_DIR"], "runs.jsonl")
        self.addCleanup(os.environ.pop, "RESEARCH_RUNS", None)
        ask, first = "do reminder texts lift shows on far bookings?", "add a reminder the morning of the call"
        def cmd(*a):
            code, out = self.run_(*a)
            return code, out
        self.assertEqual(cmd("done", "show-head", "kept the move after reading three", "--changed", "no")[0], 1)  # no start
        self.assertEqual(cmd("start", "show-head", "rerun", "reminders", "--first", first)[0], 1)  # not a question
        self.assertEqual(cmd("start", "show-head", "rerun", ask, "--first", first)[0], 0)
        links = ["https://a.com/1", "https://b.com/1", "https://news.ycombinator.com/item?id=1"]
        def keep(ls):
            for x in ls:
                R.add({"kind": "open", "link": x, "chars": 900, "file": "x"})
                R.note(x, "shows rose from 40 to 52 percent", "moved the reminder earlier", False, None)
        keep(links[:2])
        self.assertIn("social: 0 of 1", cmd("done", "show-head", "moved the reminder to the morning", "--changed", "yes")[1])
        keep(links[2:])
        code, out = cmd("done", "show-head", "moved the reminder to the morning", "--changed", "yes")
        self.assertEqual((code, "RESEARCH ok show-head rerun" in out), (0, True))
        self.assertTrue(os.path.exists(os.path.join(os.path.dirname(os.environ["RESEARCH_PASSES"]), "research-runs.jsonl")))
        self.assertIn("already asked", cmd("start", "show-head", "rerun", ask.upper(), "--first", first)[1])
        self.assertEqual(cmd("start", "show-head", "rerun", "why do people cancel the day before calls?", "--first", first)[0], 0)
        keep(links)
        self.assertIn("sources: 0 of 3", cmd("done", "show-head", "nothing new came out of it", "--changed", "no")[1])  # old pages
        self.assertEqual(cmd("done", "show-head", "the web is out for this run", "--down")[0], 1)  # pages did open
        self.assertEqual(cmd("start", "ads-head", "daily", "which hooks hold cost per call this month?", "--first", first)[0], 0)
        self.assertIn("sources: 3 of 20", (keep(links), cmd("done", "ads-head", "three pages is a light run", "--changed", "no"))[1][1])
        self.assertEqual(cmd("start", "data-head", "rerun", "why do two trackers disagree on spend?", "--first", first)[0], 0)
        for n in range(4):
            self.assertEqual(cmd("done", "data-head", "every search failed for this run", "--down")[0], 1)
            R.add({"kind": "refused", "link": f"https://x.com/{n}", "why": "blocked"})
        self.assertEqual(cmd("done", "data-head", "every search failed for this run", "--down")[0], 0)
        self.assertEqual(len(R.jsonl(log)), 2)
        self.assertRegex(out, r"changed: yes \u00b7 build [0-9a-f]{8}")
        self.assertEqual(cmd("start", "close-head", "rerun", "why do partners say no after the call?", "--first", first)[0], 0)
        keep(["https://c.com/9"])  # one page opened, then the web failed
        for n in range(4):
            self.assertEqual(cmd("done", "close-head", "only one page opened today", "--short")[0], 1)
            R.add({"kind": "refused", "link": f"https://y.com/{n}", "why": "blocked"})
        self.assertEqual(cmd("done", "close-head", "only one page opened today", "--down")[0], 1)
        self.assertIn("RESEARCH short", cmd("done", "close-head", "only one page opened today", "--short")[1])
        self.assertTrue(R.jsonl(log)[-1]["down"])

    def run_(self, *a):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = R.main(["research.py", *a])
        return code, out.getvalue()

    def test_note_needs_a_page_that_was_opened(self):
        n = ("note", "https://x.example/a", "42% leave in month two", "--use", "moved the save offer to week 5")
        self.assertEqual(self.run_(*n)[0], 1)
        self.assertEqual(self.run_("read", "https://x.example/a")[0], 0)
        self.assertEqual(self.run_(*n)[0], 0)
        self.assertEqual(self.run_("note", "https://tiktok.com/@a/video/1", "top comment: nobody reads it", "--use", "opening line", "--via", "virlo")[0], 0)
        self.assertEqual(R.count(), {"sources": 2, "sites": 2, "social": 1, "places": 1, "all_social": 1, "flops": 0, "winners": 0})

    def test_note_needs_a_fact_and_a_use(self):
        self.run_("read", "https://x.example/a")
        self.assertEqual(self.run_("note", "https://x.example/a", "good", "--use", "moved the offer")[0], 1)
        self.assertEqual(self.run_("note", "https://x.example/a", "42% leave in month two", "--use", "n/a")[0], 1)

    def test_finished_work_names_the_high_performer_it_is_ripped_from(self):
        """Andy 24 Dec: "always rip from high performing references no matter what it is, ads sites etc"; a big name is enough."""
        zero = [x for k in ("sources", "sites", "social", "places", "flops") for x in ("--" + k, "0")]
        self.run_("read", "https://x.example/a")
        n = ("note", "https://x.example/a", "score page with one button", "--use", "our section order")
        self.run_(*n)
        code, out = self.run_("check", *zero)
        self.assertEqual(code, 1)
        self.assertIn("NO WINNER", out)
        self.assertEqual(self.run_(*n, "--winner", "it looks nice")[0], 1)
        self.assertEqual(self.run_(*n, "--winner", "Daniel Priestley", "--flop")[0], 1)
        self.assertEqual(self.run_(*n, "--winner", "Daniel Priestley")[0], 0)
        self.assertEqual(self.run_("check", *zero)[0], 0)

    def test_same_page_twice_is_one_source(self):
        for link in ("https://www.x.example/a/", "http://x.example/a?utm_source=t", "https://x.example/a"):
            self.run_("read", link)
            self.run_("note", link, "42% leave in month two", "--use", "moved the save offer")
        self.assertEqual(R.count()["sources"], 1)
        self.assertNotEqual(R.key("https://youtube.com/watch?v=a"), R.key("https://youtube.com/watch?v=b"))

    def test_wall_is_not_a_source(self):
        R.fetch = lambda url, tries=2: "<h1>Just a moment...</h1>" + "Verify you are human. " * 15
        code, out = self.run_("read", "https://x.example/a")
        self.assertEqual(code, 2)
        self.assertIn("NOT OPENED", out)

    def test_binary_and_unreadable_pdfs_are_not_sources(self):
        R.fetch = lambda url, tries=2: "\ufffd\x01" * 900
        self.assertIn("NOT OPENED", self.run_("read", "https://x.example/a.pdf")[1])
        with self.assertRaises(ValueError):
            R.pdf(b"%PDF-1.4 broken")

    def test_check_names_what_is_missing(self):
        code, out = self.run_("check")
        self.assertEqual(code, 1)
        self.assertIn("social: 0 of 6", out)
        self.assertEqual(self.run_("check", "--sources", "0", "--sites", "0", "--social", "0", "--places", "0", "--flops", "0", "--winners", "0")[0], 0)
        self.assertEqual(self.run_("check", "--small")[0], 0)

    def test_one_place_down_does_not_hide_the_others(self):
        def fetch(url, tries=2):
            if "algolia" in url:
                raise TimeoutError("slow")
            return '{"posts":[{"uri":"at://d/app.bsky.feed.post/9","author":{"handle":"a.b"},"record":{"text":"cancel after a month"}}]}'
        R.fetch = fetch
        code, out = self.run_("search", "cancel", "--in", "hn,bluesky")
        self.assertEqual(code, 0)
        self.assertIn("FAILED TimeoutError", out)
        self.assertIn("https://bsky.app/profile/a.b/post/9", out)

    def test_check_reads_the_finished_work(self):
        self.run_("read", "https://x.example/a", "https://whop.com/some-group/")
        w = os.path.join(os.environ["RESEARCH_DIR"], "report.md")
        with open(w, "w") as f:
            f.write('Members "stop reading the alerts & go quiet" [page](https://x.example/a), [reviews](https://whop.com/some-group/).\n'
                    'One said "I would pay double for this group" (https://x.example/a). Also https://never.example/b.\n'
                    'The word "effect" is common, and he found a "large" one after all that (https://x.example/a).\n')
        code, out = self.run_("check", w)
        self.assertEqual(code, 1)
        self.assertIn("Sources: 2 used (1 social", out)
        self.assertIn("NEVER OPENED", out)
        self.assertIn("https://never.example/b", out)
        self.assertIn("I would pay double", out)
        self.assertNotIn("DON'T EXIST", out)
        with open(w, "a") as f:
            f.write("The [count](data/reviews.csv), [this](report.md) and [there](#there).\n")
        self.assertIn("DON'T EXIST where the reader gets the work: data/reviews.csv\n", self.run_("check", w)[1])
        self.assertNotIn("- stop reading the alerts", out)
        self.assertNotIn("is common", out)

    def test_one_site_cannot_fill_the_social_count(self):
        links = ["https://whop.com/store-%d/" % n for n in range(9)] + ["https://ux.stackexchange.com/q/1", "https://money.stackexchange.com/q/1"]
        self.run_("read", *links)
        w = os.path.join(os.environ["RESEARCH_DIR"], "r.md")
        with open(w, "w") as f:
            f.write("\n".join(links))
        have = R.count([w])
        self.assertEqual((have["social"], have["places"], have["all_social"]), (5, 2, 11))
        self.assertIn("places: 2 of 3", self.run_("check", w)[1])

    def test_only_a_passed_check_is_kept_and_a_loose_quote_fails(self):
        self.run_("read", "https://x.example/a")
        w = os.path.join(os.environ["RESEARCH_DIR"], "r.md")
        with open(w, "w") as f:
            f.write('One said "I would pay double for this group" (https://x.example/a).')
        self.assertEqual(self.run_("check", "--small", w)[0], 1)
        self.assertFalse(os.path.exists(os.environ["RESEARCH_PASSES"]))
        with open(w, "w") as f:
            f.write('They "stop reading the alerts & go quiet" (https://x.example/a).')
        self.assertEqual(self.run_("check", "--small", w)[0], 0)
        self.assertIn(os.path.abspath(w), open(os.environ["RESEARCH_PASSES"]).read())

    def test_word_and_pdf_files_are_read_or_refused(self):
        d = os.environ["RESEARCH_DIR"]
        self.run_("read", "https://x.example/a")
        w = os.path.join(d, "r.docx")

        def docx(link, quote):
            with zipfile.ZipFile(w, "w") as z:
                z.writestr("word/_rels/document.xml.rels", '<Relationships><Relationship Target="%s"/></Relationships>' % link)
                z.writestr("word/document.xml", "<w:p><w:r><w:t>They said \u201c%s\u201d (https://x.example/a)</w:t></w:r></w:p>" % quote)
        docx("https://never.example/b", "I would pay double for this group")
        code, out = self.run_("check", "--small", w)
        self.assertEqual(code, 1)
        self.assertIn("https://never.example/b", out)
        self.assertIn("I would pay double", out)
        docx("https://x.example/a", "stop reading the alerts &amp; go quiet")
        self.assertEqual(self.run_("check", "--small", w)[0], 0, out)
        p = os.path.join(d, "r.pdf")
        with open(p, "wb") as f:
            f.write(b"%PDF-1.4 broken")
        code, out = self.run_("check", "--small", p)
        self.assertEqual((code, "CAN'T READ" in out), (1, True))

    def test_a_pictures_bytes_are_not_links(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "shot.png")
            with open(f, "wb") as h:
                h.write(b"\x89PNG](nope.md) href='gone.html'")
            self.assertEqual(R.missing_files([f]), [])

    def test_help_pages_are_not_social(self):
        self.assertFalse(R.social("https://docs.discord.com/a") or R.social("https://developers.facebook.com/a") or R.social("https://support.discord.com/a"))

    def test_busy_posts_are_opened_with_their_comments(self):
        def fetch(url, tries=2):
            if "/items/" in url:
                return '{"title":"Leaving","children":[{"author":"z","text":"%s"}]}' % ("I cancelled because nobody answered me in chat. " * 6)
            return '{"hits":[{"objectID":"5","num_comments":9,"points":3,"title":"Why I cancelled the chat","created_at":"2026-01-02"}]}'
        R.fetch = fetch
        out = self.run_("search", "cancelled chat", "--in", "hn")[1]
        self.assertIn("## comments, https://news.ycombinator.com/item?id=5", out)
        self.assertIn("nobody answered me", out)

    def test_hits_that_share_one_word_are_hidden(self):
        self.assertTrue(R.on_topic("cancel discord", ("l", "", "", "Cancelling my Discord", "")))
        self.assertFalse(R.on_topic("cancel discord", ("l", "", "", "Discord raises money", "")))
        self.assertTrue(R.on_topic("churn", ("l", "", "", "", "our churn")))

    def test_whop_store_is_reviews_but_its_blog_is_not(self):
        self.assertTrue(R.social("https://whop.com/some-group/") and R.social("https://whop.com/marketplace/some-group/reviews/"))
        self.assertFalse(R.social("https://whop.com/blog/x/") or R.social("https://whop.com/discover/") or R.social("https://docs.whop.com/a"))

    def test_social_places(self):
        for link in ("https://old.reddit.com/r/a", "https://www.tiktok.com/@a/video/1", "https://ux.stackexchange.com/q/1", "https://bsky.app/x"):
            self.assertTrue(R.SOCIAL.search(R.host(link)), link)
        for link in ("https://notreddit.com/a", "https://stripe.com/x.com"):
            self.assertFalse(R.SOCIAL.search(R.host(link)), link)

    def test_usage_and_find(self):
        self.assertIn("usage:", self.run_()[1])
        self.assertIn("alerts & go quiet", self.run_("read", "https://x.example/a", "--find", "go quiet")[1])


if __name__ == "__main__":
    unittest.main()
