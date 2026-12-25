"""Audit of 24 Dec 2026, batch S2: who wrote and what was opened in a consultant review, and what the page check sees."""
import contextlib
import functools
import http.server
import io
import json
import os
import tempfile
import threading
import time
import unittest
import unittest.mock

import test_consultant as tc  # noqa: E402
import test_page_look as tp  # noqa: E402

C, P = tc.C, tp.P
ME = ("S", None)       # the session that asked for the review
HELPER = ("S", "a1")
NEW = "python3 x/consultant.py new --topic design"


class Case(tc.Base):
    def setUp(self):
        super().setUp()
        self.verdict = os.path.join(self.job, "verdict-1.json")
        self.sources = [s["link"] for s in tc.research(self.d)["sources"]]

    def did(self, *calls, new=NEW):
        self.log([(*ME, "Bash", {"command": new}, self.job)] + [(*who, tool, inp, out) for who, tool, inp, out in calls])

    def bash(self, who, cmd, out="ok"):
        return who, "Bash", {"command": cmd.replace("JOB", self.job)}, out

    def wrote(self, who, name="verdict-1.json"):
        return who, "Write", {"file_path": os.path.join(self.job, name), "content": "{}"}, "ok"

    def author(self, *calls, **kw):
        self.did(*calls, **kw)
        return C.evidence(self.job, "verdict-1.json", {})[1]

    def opened(self, link, *calls):
        self.did(*calls, self.wrote(HELPER, "research.json"))
        return C.evidence(self.job, "research.json", {1: link})[0][1]

    def round(self, **kw):
        """A sealed job with a good helper verdict for round 1."""
        self.ran()
        self.assertEqual(C.seal(self.job), [])
        self.reveal(work=[__file__])
        C.write(self.verdict, tc.verdict(scored=False, **kw))
        self.ran()


class WhoWroteIt(Case):
    def test_reading_or_naming_the_verdict_is_not_writing_it(self):  # B012
        for call in (self.bash(ME, "python3 -c \"import json; print(json.dumps(json.load(open('JOB/verdict-1.json'))))\""),
                     self.bash(ME, "jq .fixes JOB/verdict-1.json | tee /tmp/x"),
                     self.bash(ME, "cp JOB/verdict-1.json /tmp/ 2>/dev/null; cp JOB/verdict-1.json JOB/kept.json"),
                     self.bash(ME, "echo 'write-up -> JOB/verdict-1.json' >> progress.md"),
                     self.bash(ME, "python3 - <<E\nv = json.load(open('JOB/verdict-1.json')); open('/tmp/y', 'w').write(v['why'])\nE"),
                     (ME, "Write", {"file_path": "/w/progress.md", "content": "Waiting for " + self.verdict}, "ok")):
            self.assertEqual(self.author(self.wrote(HELPER), call), "helper", call)

    def test_every_way_of_writing_it_counts(self):  # B012, B069
        for cmd in ("cp /tmp/mine.json JOB/verdict-1.json 2>/dev/null", "mv /tmp/verdict-1.json JOB/", "J=JOB; cp /tmp/mine.json $J/verdict-1.json",
                    "J=JOB; V=$J/verdict-1.json; echo {} > \"$V\"", "J=JOB; jq . /tmp/a > \"$J\"/verdict-1.json", "curl -s u -o JOB/verdict-1.json",
                    "python3 -c \"import shutil; shutil.copy('/tmp/a', 'JOB/verdict-1.json')\"", "cd JOB && cat > verdict-1.json <<E\n{}\nE",
                    "python3 - <<E\np = 'JOB' + '/verdict-1.json'\nwith open(p, 'w') as f: json.dump(v, f)\nE",
                    "python3 - <<E\nimport os\njson.dump(v, open(os.path.join('JOB', 'verdict-1.json'), 'w'))\nE",
                    "python3 - JOB/verdict-1.json <<E\nopen(sys.argv[1], 'w').write(x)\nE",
                    "python3 - <<E\n(Path('JOB') / 'verdict-1.json').write_text(x)\nE",
                    "python3 - <<E\ndef put(p, d): open(p, 'w').write(d)\nput('JOB/verdict-1.json', x)\nE", "sed -i.bak s/a/b/ JOB/verdict-1.json"):
            self.assertEqual(self.author(self.bash(ME, cmd)), "builder", cmd)

    def test_a_long_line_does_not_hang_the_check(self):
        start = time.time()
        self.author(self.bash(ME, "echo JOB/verdict-1.json " + "some words here " * 4000))
        self.assertLess(time.time() - start, 5)

    def test_maker_is_found_when_the_tool_sits_in_a_variable(self):  # B069
        self.assertEqual(self.author(self.wrote(ME), new="C=x/consultant.py; python3 $C new --topic design --ask 'a b'"), "builder")
        self.assertEqual(self.author(self.wrote(HELPER), new="C=x/consultant.py; python3 $C new --topic design --ask 'a b'"), "helper")

    def test_checking_elsewhere_keeps_the_known_author(self):  # B072
        self.round()
        self.did(self.wrote(ME))
        self.assertIn("CJ-AUTHOR", " ".join(C.check(self.job)[0]))
        self.log([])
        self.assertIn("CJ-AUTHOR", " ".join(C.check(self.job)[0]))
        C.write(self.verdict, tc.verdict(scored=False, why="A different verdict, by nobody we can see."))
        self.assertEqual(C.check(self.job)[0], [])  # a new file has no known author

    def test_jobs_with_similar_names_do_not_share_evidence(self):  # B198
        self.assertEqual(self.author((HELPER, "Write", {"file_path": self.job + "-2/verdict-1.json", "content": "{}"}, "ok")), "unchecked")
        with contextlib.redirect_stdout(self.out):
            other = C.new("design", tc.ASK)
        self.assertEqual(other, self.job + "-2")
        b2 = ("S", "b2")
        self.did(*[self.bash(b2, "curl " + u) for u in self.sources], (b2, "Write", {"file_path": other + "/research.json", "content": "{}"}, "ok"),
                 self.wrote(HELPER, "research.json"))
        self.assertIn("CJ-OPEN", " ".join(C.seal(self.job)))


class WhatWasOpened(Case):
    def test_a_refused_page_is_not_opened(self):  # B070
        u, v = "https://www.trustpilot.com/review/a.com", "https://stripe.com/p1"
        for out in ("HTTP 403 Forbidden", "<html><title>Just a moment...</title>" + "x" * 9000, "curl: (22) The requested URL returned error: 403"):
            self.assertFalse(self.opened(u, self.bash(HELPER, "curl " + u, out)), out[:60])
        both = f"\n## NOT OPENED {u}: HTTP Error 403: Forbidden\n\n## {v}  (900 characters, full text: a.txt)\n" + "words " * 700
        self.assertFalse(self.opened(u, self.bash(HELPER, f"research.py read {u} {v}", both)))
        self.assertTrue(self.opened(v, self.bash(HELPER, f"research.py read {u} {v}", both)))
        self.assertFalse(self.opened(u, self.bash(HELPER, "page_look.py " + u, f"\n## 1. {u}\nNOT OPENED: Error: HTTP 403")))
        self.assertTrue(self.opened(u, self.bash(HELPER, "curl " + u, "HTTP 403 Forbidden"), self.bash(HELPER, "research.py read " + u, "4.1 stars")))

    def test_a_page_about_errors_is_still_opened(self):  # B070, the other way
        for out in ("page", "", "404 members joined. https://a.com 500 calls a month", "Buyers saw access denied after a refund. " + "words " * 200, "The guide explains http status codes. " * 200 + "404 not found"):
            self.assertTrue(self.opened("https://stripe.com/p1", self.bash(HELPER, "curl https://stripe.com/p1", out)), out[:60])

    def test_app_store_reviews_count_as_opened(self):  # B070
        app = "https://apps.apple.com/us/app/discord/id985746746"
        self.assertTrue(self.opened(app, self.bash(HELPER, 'research.py reviews "Discord"', f"Discord  {app}  4.7/5 from 99\n5/5 great")))
        self.assertFalse(self.opened(app, self.bash(HELPER, 'research.py search "Discord"', f"Discord  {app}  2026-12-01")))

    def test_longer_addresses_are_other_pages_and_short_links_the_same(self):  # B200
        for link, asked, want in (("https://stripe.com/p", "https://stripe.com/pricing", False), ("https://stripe.com/p", "https://stripe.com/p/two", False),
                                  ("https://stripe.com/", "https://stripe.com/pricing", False), ("https://stripe.com", "https://notstripe.com", False),
                                  ("https://www.youtube.com/watch?v=abc1", "https://www.youtube.com/watch?v=abc12", False),
                                  ("https://youtu.be/dQw4w9WgXcQ?si=x", "https://www.youtube.com/watch?v=dQw4w9WgXcQ", True),
                                  ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "https://youtu.be/dQw4w9WgXcQ", True),
                                  ("https://www.reddit.com/r/a/comments/b/c/", "https://www.reddit.com/r/a/comments/b/c.json?limit=9", True),
                                  ("https://www.trustpilot.com/review/a.com", "https://uk.trustpilot.com/review/a.com", True),
                                  ("https://stripe.com/p", "https://www.stripe.com/p/?utm_source=x", True), ("https://stripe.com", "'https://stripe.com/'", True),
                                  ("https://stripe.com/p/a.html", "a\nstripe.com/p/a.html\nb", True)):
            self.assertEqual(self.opened(link, self.bash(HELPER, "curl " + asked)), want, (link, asked))
        self.assertTrue(self.opened("https://stripe.com/p/two", self.bash(HELPER, "B=https://stripe.com; for p in /p/one /p/two; do curl $B$p; done")))

    def test_links_opened_by_the_maker_do_not_count_for_the_helper(self):  # B199
        maker = [self.bash(ME, "curl " + u) for u in self.sources]
        wrote = self.bash(HELPER, "cat > JOB/research.json <<E\n{}\nE\nconsultant.py seal JOB")
        self.did(*maker)
        self.assertEqual(C.seal(self.job), [])  # who wrote it isn't in the transcript yet
        self.did(*maker, wrote)
        with self.assertRaises(SystemExit) as e:
            self.reveal(work=[__file__])
        self.assertIn("CJ-OPEN", str(e.exception))
        self.did(*maker, wrote, *[self.bash(HELPER, "curl " + u) for u in self.sources])
        self.assertEqual(C.seal(self.job), [])  # the helper opened them and can seal again
        self.assertEqual(self.reveal(work=[__file__]), 1)


class WhatTheFilesSay(Case):
    def probs(self, change):
        r = tc.research(self.d)
        change(r)
        return " ".join(C.research_problems(r, True))

    def test_a_source_is_a_web_address_or_a_real_file(self):  # B071
        for link, ok in (("/no/such/file.md", False), ("www.stripe.com/p", False), (__file__, True), ("https://stripe.com/new", True)):
            self.assertEqual("CJ-SOURCE" not in self.probs(lambda r: r["sources"][8].update(link=link)), ok, link)

    def test_both_tools_agree_on_social_sites(self):  # B197
        links = ["https://lemmy.world/post/1", "https://capterra.com/p/1", "https://podcasts.apple.com/us/podcast/x/id1", "https://apps.apple.com/us/app/x/id9"]

        def change(r):
            for n, s in enumerate(r["sources"]):
                s["link"] = links[n] if n < len(links) else "https://site%d.com/a" % n
        self.assertEqual(self.probs(change), "")

    def test_two_sources_for_one_point_is_explained(self):  # B201
        self.assertIn("CJ-BAR", self.probs(lambda r: r["bar"][0].update(source=[1, 2])))
        self.assertIn("CJ-FLOP", self.probs(lambda r: r["examples"][4].update(source=[1, 2])))
        self.assertIn("CJ-SOURCE", self.probs(lambda r: r["sources"][0].update(n=[1])))
        fix = {"must": True, "problem": "Text is tiny", "evidence": "22 px at full size", "source": [1, 2], "fix": "Set it at 48 px or cut it"}
        self.assertIn("CJ-FIX", " ".join(C.verdict_problems(tc.verdict(verdict="fix", fixes=[fix]), tc.research(self.d))))

    def test_fixes_must_be_a_list_of_objects(self):  # B202
        r = tc.research(self.d)
        for fixes in (["MUST: body text is 9 px"], "none", None):
            self.assertIn("CJ-FIX", " ".join(C.verdict_problems(tc.verdict(fixes=fixes), r)), fixes)
        self.assertEqual(C.verdict_problems(tc.verdict(fixes=[]), r), [])

    def test_broken_json_is_explained(self):  # B203
        self.round()
        with open(self.verdict, "w") as f:
            f.write('{"bar": [}')
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(C.main(["consultant.py", "check", self.job]), 1)
        self.assertIn("CJ-FILES", out.getvalue())
        os.remove(os.path.join(self.job, "sealed.json"))
        with open(os.path.join(self.job, "research.json"), "w") as f:
            f.write("{")
        self.assertIn("CJ-FILES", " ".join(C.seal(self.job)))


H = tp.HEAD % ""
TOP = "<h1>See where members leave</h1><p>Answer six questions.</p>"
BUTTON = "<button>Start the check</button>"
TALL = "<div style='height:3000px'></div>"
REVEAL = ("<script>new IntersectionObserver((es, o) => es.forEach(e => { if (e.isIntersecting) { e.target.style.opacity = 1; o.disconnect(); } }))"
          ".observe(document.getElementById('late'))</script>")
PHOTO = "<img style='position:absolute;inset:0;width:100%;height:100%' src=\"data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' width='9' height='9'><rect width='9' height='9'/></svg>\">"


class PageCheck(tp.InBrowser):
    test_good_page_passes = test_bad_page_names_each_problem = None  # they run in test_page_look

    def setUp(self):
        quick = unittest.mock.patch.object(P, "NODE", P.NODE.replace("waitForTimeout(900)", "waitForTimeout(150)").replace("waitForTimeout(400)", "waitForTimeout(100)"))
        quick.start()
        self.addCleanup(quick.stop)

    def finds(self, page, *want, tells=()):
        """The must-fix rules found are exactly these."""
        code, out = self.look(page)
        self.assertEqual({line.split()[1].rstrip(":") for line in out.splitlines() if line.startswith("MUST")}, set(want), out)
        for t in tells:
            self.assertIn("tell, " + t, out)
        return out

    def test_white_text_on_a_photo_is_not_a_contrast_fault(self):  # B119
        text = "<div style='position:relative;color:#fff%s'><h1>See where members leave</h1><p>Answer six questions.</p></div>" + BUTTON
        for more in ("", ";pointer-events:none"):
            self.finds(H + "<div style='position:relative;height:400px'>" + PHOTO + text % more + "</div>")
        layer = "<div style='position:absolute;inset:0;background:%s'></div>"
        self.finds(H + "<div style='position:relative;height:400px'>" + layer % "#111" + text % "" + "</div>")
        self.finds(H + "<div style='position:relative;height:400px'>" + layer % "#fff" + text % "" + "</div>", "PL-CONTRAST")
        self.finds(H + "<div style='position:relative;height:400px'>" + PHOTO + layer % "#fff;opacity:.15" + text % "" + "</div>")
        self.finds(H + "<div style='position:relative;height:400px'>" + PHOTO + "</div>" + TOP + BUTTON + "<p style='color:#ccc'>Pale words</p>", "PL-CONTRAST")

    def test_small_link_buttons_are_tap_targets(self):  # B120
        a = "<a class=btn href=/x style='display:inline-block;background:#1d5bff;color:#fff;line-height:%dpx'>Start</a>"
        self.finds(H + TOP + a % 24, "PL-TAP")
        self.finds(H + TOP + a % 48 + "<p>Read <a href=/terms>the terms</a></p>")

    def test_faded_text_is_measured_as_seen(self):  # B121
        for style, bad in (("opacity:.15", True), ("opacity:.4", True), ("color:rgba(0,0,0,.2)", True), ("opacity:.9", False), ("color:transparent", False)):
            self.finds(H + TOP + BUTTON + "<div style='%s'><p>Cancel any time</p></div>" % style, *["PL-CONTRAST"] * bad)
        card = "<div style='background:#000;color:#fff;opacity:%s'><p>Cancel any time</p></div>"
        self.finds(H + TOP + BUTTON + card % ".5", "PL-CONTRAST")
        self.finds(H + TOP + BUTTON + card % ".9")
        self.finds(H + TOP + BUTTON + "<button disabled style='opacity:.4'><span>Sold out</span></button>")

    def test_page_without_the_phone_tag_must_be_fixed(self):  # B122
        self.assertIn("no viewport tag", self.finds(H.replace("<meta name=viewport content='width=device-width'>", "") + TOP + BUTTON, "PL-WIDE"))

    def test_an_error_page_is_not_opened(self):  # B123
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "p.html"), "w") as f:
                f.write(H + TOP + BUTTON)

            class Quiet(http.server.SimpleHTTPRequestHandler):
                def log_message(self, *a):
                    pass
            srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=d))
            self.addCleanup(srv.server_close)
            self.addCleanup(srv.shutdown)
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            for page, want in (("gone", 1), ("p.html", 0)):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    code = P.main(["page_look.py", f"http://127.0.0.1:{srv.server_port}/{page}", "--out", os.path.join(d, "look")])
                self.assertEqual((code, "NOT OPENED: Error: HTTP 404" in out.getvalue()), (want, bool(want)), out.getvalue())

    def test_text_that_fades_in_on_scroll_is_checked(self):  # B124
        late = "<p id=late style='font-size:10px;color:#ccc;opacity:0;transition:opacity 3s'>Tiny pale words</p>"
        for css in ("", "<style>html{scroll-behavior:smooth}</style>"):
            self.finds(H + css + TOP + BUTTON + TALL + late + REVEAL, "PL-CONTRAST", "PL-SMALL")
        self.finds(H + TOP + BUTTON + TALL + "<p id=late style='opacity:0;transition:opacity 3s'>Good dark words</p>" + REVEAL)

    def test_a_closed_popup_is_not_judged(self):  # B285
        popup = "<div style='position:fixed;inset:0;opacity:%s;pointer-events:none'><p style='font-size:12px;color:#ccc'>Wait</p><button style='height:20px'>Get it</button></div>"
        self.finds(H + TOP + BUTTON + popup % 0)
        self.finds(H + TOP + BUTTON + popup % 1, "PL-CONTRAST", "PL-SMALL", "PL-TAP")
        self.finds(H + TOP + TALL + BUTTON + popup % 0, "PL-FOLD")
        self.finds(H + TOP + BUTTON + "<div style='opacity:0'><p style='font-size:12px;color:#ccc'>Never shown</p></div>", "PL-CONTRAST", "PL-SMALL")

    def test_an_off_screen_skip_link_is_not_the_main_button(self):  # B286
        for where in ("left:-9999px", "top:-60px"):
            skip = "<a href='#x' style='position:absolute;height:24px;%s'>Skip to content</a>" % where
            self.finds(H + skip + TOP + TALL + BUTTON, "PL-FOLD")
            self.finds(H + skip + TOP + BUTTON)

    def test_headline_made_of_spans_is_checked(self):  # B287
        self.finds(H + "<h1><span>See where</span> <em style='color:red'>members</em> <span>leave</span></h1><p>Six questions.</p>" + BUTTON,
                   tells=["one styled word in the headline: members"])
        out = self.finds(H + "<h1><span style='color:#024'>See where</span> <span style='color:#024'>members leave</span></h1>" + BUTTON)
        self.assertNotIn("one styled word", out)

    def test_small_text_in_form_fields_is_found(self):  # B288
        field = "<input type=email placeholder='Your email' style='height:48px;%s'><input type=checkbox>"
        self.finds(H + TOP + BUTTON + field % "font-size:11px", "PL-SMALL")
        self.finds(H + TOP + BUTTON + field % "", "PL-SMALL")
        self.finds(H + TOP + BUTTON + field % "font-size:16px")

    def test_file_names_with_a_hash_open(self):  # B289
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "rough #2?.html")
            with open(p, "w") as f:
                f.write(H + TOP + BUTTON)
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(P.main(["page_look.py", p, "--out", os.path.join(d, "look")]), 0, out.getvalue())
