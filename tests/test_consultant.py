"""The independent consultant (Andy 24 Dec 2026: "an independent judge that is a consultant that does its own research
topic specific especially for things like design") and the taste critic's use of its scores."""
import contextlib
import copy
import importlib.util
import io
import json
import os
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def mod(name, path):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, path))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


C = mod("consultant", ".claude/skills/consultant/scripts/consultant.py")
T = mod("taste_critic", ".claude/skills/taste-critic/scripts/taste_critic.py")
ASK = "Landing page for a free trading Discord guide, for owners of small paid communities"
SITES = ["youtube.com/watch?v=abc%d", "tiktok.com/@a/video/77%d", "news.ycombinator.com/item?id=9%d", "stripe.com/p%d", "linear.app/f%d"]


def research(d):
    src = [{"n": n + 1, "link": "https://www." + SITES[n % 5] % n, "date": "2026-11-03", "fact": "headline is 64 px and one line"}
           for n in range(10)]
    shot = os.path.join(d, "shot.png")
    open(shot, "wb").close()
    ex = [{"name": "Page %d" % n, "source": n, "result": "flop" if n == 5 else "win", "proof": "ran for 300 days",
           "why": "one promise and one button", "image": shot} for n in range(1, 6)]
    bar = [{"check": "Headline reads in one glance at 360 px", "source": n} for n in range(1, 7)]
    return {"sources": src, "examples": ex, "bar": bar, "answer": "Lead with the member count. " * 15,
            "rival": "A page that is only the first page of the guide, readable without signing up. Wins on trust.",
            "missing": "Reddit refused the fetch"}


def verdict(scored=True, **kw):
    v = {"bar": [{"n": n, "pass": True, "evidence": "68 px headline, one line"} for n in range(1, 7)], "keep": ["headline"],
         "fixes": [], "rival": "No: the rival is slower to understand than this", "verdict": "ship", "why": "Clear promise, real proof."}
    if scored:
        v.update(scores={"winner": dict.fromkeys(C.RUBRIC, 4), "ours": dict.fromkeys(C.RUBRIC, 4)}, hard_fails=[],
                 gaps="its proof photo is bigger")
    return dict(v, **kw)


JOB = "3e8d341a-8ccb-4d36-80f2-ce9bf77f507d"


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d, self.logs = d.name, os.path.join(d.name, "logs")
        os.makedirs(self.logs)
        for k, v in (("CONSULTANT_DIR", os.path.join(self.d, "jobs")), ("CONSULTANT_TRANSCRIPTS", self.logs)):
            old = os.environ.get(k)
            os.environ[k] = v
            self.addCleanup(lambda k=k, old=old: os.environ.pop(k) if old is None else os.environ.__setitem__(k, old))
        self.out = io.StringIO()
        with contextlib.redirect_stdout(self.out):
            self.job = C.new("design", ASK)
        C.write(os.path.join(self.job, "research.json"), research(self.d))

    def log(self, calls, name="s"):
        """calls: (session, helper id or None, tool, input, result)"""
        with open(os.path.join(self.logs, name + ".jsonl"), "w") as f:
            for n, (sid, agent, tool, inp, out) in enumerate(calls):
                o = {"sessionId": sid, "isSidechain": bool(agent), "agentId": agent}
                f.write(json.dumps(dict(o, type="assistant", message={"content": [
                    {"type": "tool_use", "id": "t%d" % n, "name": tool, "input": inp}]})) + "\n")
                f.write(json.dumps(dict(o, type="user", message={"content": [
                    {"type": "tool_result", "tool_use_id": "t%d" % n, "content": out}]})) + "\n")

    def ran(self, author="a1", skip=(), via="Bash"):
        """The usual transcript: the builder starts the job, the author opens every link and writes the file."""
        links = [s["link"] for s in research(self.d)["sources"]]
        calls = [("S", None, "Bash", {"command": "python3 x/consultant.py new --topic design"}, self.job)]
        calls += [("S", author, via, {"command": "curl " + u, "query": u}, "page") for n, u in enumerate(links) if n + 1 not in skip]
        for f in ("research.json", "verdict-1.json"):
            calls.append(("S", author, "Write", {"file_path": os.path.join(self.job, f), "content": json.dumps(links)}, "ok"))
        self.log(calls)

    def reveal(self, **kw):
        with contextlib.redirect_stdout(self.out):
            return C.reveal(self.job, **kw)

    def pics(self):
        from PIL import Image
        paths = [os.path.join(self.d, n) for n in ("winner.png", "ours.png")]
        for p, c in zip(paths, ("navy", "gold")):
            Image.new("RGB", (400, 500), c).save(p)
        return paths


class Research(Base):
    def test_brief_asks_for_own_research_first_and_hides_the_work(self):
        brief = self.out.getvalue()
        for part in (ASK, "You have not seen their work", "design director", "Virlo", "TikTok", "flop", self.job):
            self.assertIn(part, brief)

    def test_every_topic_makes_a_brief(self):
        for t in C.topics()[1]:
            with contextlib.redirect_stdout(io.StringIO()) as out:
                C.new(t, ASK)
            self.assertIn("Dig:", out.getvalue())

    def test_full_research_seals_and_thin_research_does_not(self):
        self.assertEqual(C.research_problems(research(self.d), True), [])
        for change, rule in ((lambda r: r["sources"].pop(), "CJ-MORE"), (lambda r: r["examples"].pop(), "CJ-FLOP"),
                             (lambda r: r["bar"].pop(), "CJ-BAR"), (lambda r: r.update(answer="Make it nice"), "CJ-ANSWER"),
                             (lambda r: r.update(rival=""), "CJ-RIVAL"), (lambda r: r["examples"][0].update(image="/no.png")
                              or r["examples"][1].update(image="") or r["examples"][2].update(image=""), "CJ-LOOK"),
                             (lambda r: [s.update(link="https://stripe.com/%d" % s["n"]) for s in r["sources"]], "social")):
            r = copy.deepcopy(research(self.d))
            change(r)
            self.assertIn(rule, " ".join(C.research_problems(r, True)))

    def test_links_only_seen_in_a_search_do_not_count_as_opened(self):
        self.ran(skip=(3, 7))
        probs = " ".join(C.seal(self.job))
        self.assertIn("source 3, 7", probs)
        self.assertNotIn("http", probs)
        self.ran(via="WebSearch")
        self.assertIn("CJ-OPEN", " ".join(C.seal(self.job)))
        self.ran()
        self.assertEqual(C.seal(self.job), [])
        self.assertEqual(C.load(os.path.join(self.job, "sealed.json"))["author"], "helper")

    def test_builder_cannot_write_the_research(self):
        self.ran(author=None)
        self.assertIn("CJ-AUTHOR", " ".join(C.seal(self.job)))

    def test_file_written_and_sealed_in_one_call_gets_its_author_at_reveal(self):
        self.assertEqual(C.seal(self.job), [])  # nothing in the transcript yet
        for agent, want in ((None, "builder"), ("a1", "helper")):
            C.write(os.path.join(self.job, "sealed.json"), dict(C.load(os.path.join(self.job, "sealed.json")), author="unchecked"))
            self.log([("S", None, "Bash", {"command": "consultant.py new --topic design"}, self.job),
                      ("S", agent, "Bash", {"command": "J=%s; cat > $J/research.json <<'E'" % self.job}, "sealed")])
            if want == "builder":
                with self.assertRaises(SystemExit):
                    self.reveal(work=[__file__])
            else:
                self.reveal(work=[__file__])
            self.assertEqual(C.load(os.path.join(self.job, "sealed.json"))["author"], want)

    def test_without_transcripts_it_says_unchecked(self):
        self.assertEqual(C.seal(self.job), [])
        s = C.load(os.path.join(self.job, "sealed.json"))
        self.assertEqual((s["opened"], s["author"]), ("unchecked", "unchecked"))


class Verdict(Base):
    def judged(self, v, author="a1"):
        self.ran()
        self.assertEqual(C.seal(self.job), [])
        self.win, self.ours = self.pics()
        self.assertEqual(self.reveal(work=[self.ours], winner=self.win), 1)
        C.write(os.path.join(self.job, "verdict-1.json"), v)
        self.ran(author=author)
        return C.check(self.job)[0]

    def test_work_stays_hidden_until_research_is_sealed(self):
        with self.assertRaises(SystemExit) as e:
            self.reveal(work=[__file__])
        self.assertIn("CJ-SEAL", str(e.exception))

    def test_good_verdict_counts_and_later_edits_do_not(self):
        self.assertEqual(self.judged(verdict()), [])
        C.write(os.path.join(self.job, "verdict-1.json"), verdict(why="Changed my mind, it's lovely."))
        self.assertIn("CJ-CHECK", " ".join(C.round_problems(self.job, 1)))
        C.write(os.path.join(self.job, "research.json"), {})
        self.assertIn("CJ-SEAL", " ".join(C.round_problems(self.job, 1)))

    def test_builder_cannot_write_the_verdict(self):
        self.assertIn("CJ-AUTHOR", " ".join(self.judged(verdict(), author=None)))

    def test_looking_at_the_verdict_is_not_writing_it(self):
        self.assertEqual(self.judged(verdict()), [])
        v = os.path.join(self.job, "verdict-1.json")
        for cmd, want in (("sleep 20; ls " + v + "; python3 -c 'print(json.dumps(x))'", "helper"), ("a=1\ncat " + v + " | tee y", "helper"),
                          ("cat x > " + v, "builder"), ("cat a | tee " + v, "builder"), ("ls " + v + "; sed -i s/a/b/ " + v, "builder"),
                          ("python3 - <<E\njson.dump(x, open('" + v + "', 'w'))\nE", "builder"),
                          # sed -i on another file is not a write to the verdict; anything that could reach it still is
                          ("python3 c.py check " + v + "; sed -i s/a/b/ page/index.html", "helper"),
                          ("sed -i 's/a;b/c|d/' \"p.html\" && python3 c.py check " + v, "helper"),
                          ("python3 c.py check " + v + "; sed -i s/a/b/ p.html " + v, "builder"),
                          ("sed -i 's/a;b/c/' \"" + v + "\"", "builder"),
                          ("F=" + v + "; sed -i s/a/b/ $F", "builder"), ("echo " + v + " | xargs sed -i s/a/b/", "builder"),
                          ("for f in " + v + "; do sed -i s/a/b/ \"$f\"; done", "builder"),
                          ("python3 c.py check " + v + "; sed -i s/a/b/ verdict-*.json", "builder"),
                          ("sed -i s/a/b/ tmp; mv tmp " + v, "builder"), ("ln -s " + v + " l; sed -i s/a/b/ l", "builder"),
                          ("sed -i s/a/b/ p.html; echo x > " + v, "builder")):
            self.ran()
            with open(os.path.join(self.logs, "s.jsonl"), "a") as f:
                f.write(json.dumps({"sessionId": "S", "isSidechain": False, "message": {"content": [
                    {"type": "tool_use", "id": "look", "name": "Bash", "input": {"command": cmd}}]}}) + "\n")
            self.assertEqual(C.evidence(self.job, "verdict-1.json", {})[1], want, cmd)

    def test_verdict_has_to_hold_together(self):
        must = {"must": True, "problem": "Text is tiny", "evidence": "22 px at full size", "source": 1, "fix": "Set it at 48 px or cut it"}
        r = research(self.d)
        for v, rule in ((verdict(fixes=[must]), "ship can't"), (verdict(verdict="fix"), "needs at least one"),
                        (verdict(fixes=[dict(must, source=99)], verdict="fix"), "CJ-FIX"), (verdict(bar=[]), "CJ-BAR"),
                        (verdict(scored=False), "CJ-SCORE"), (verdict(rival=""), "CJ-RIVAL")):
            self.assertIn(rule, " ".join(C.verdict_problems(v, r, True)))
        self.assertEqual(C.verdict_problems(verdict(fixes=[must], verdict="fix"), r, True), [])

    def record(self, made="2026-12-25T09:00:00+00:00"):
        a = type("A", (), dict(ours=self.ours, kind="graphic", reference=self.win, source="saaslandingpage.com", winner="Stripe", mobile=None, graphics=JOB,
                               covers=None, target=None, attempt=1, force=True))
        path = T.init(a, os.path.join(self.d, "critic"))
        rec = C.load(path)
        rec["made"] = made
        rec["scores"] = {s: dict.fromkeys(T.rubric(rec), 4) for s in ("winner", "ours")}
        C.write(path, rec)
        return path

    def test_taste_critic_takes_the_consultants_scores_and_no_others(self):
        self.assertEqual(self.judged(verdict()), [])
        path = self.record()
        own = dict(C.load(path), hard_fails=[], gaps="none, same layout")
        self.assertIn("not whoever made it", " ".join(T.problems(own)))
        self.assertEqual(T.judge(path, self.job), "ship")
        T.sheet(path)
        self.assertEqual(T.problems(C.load(path)), [])
        rec = C.load(path)
        rec["scores"]["ours"]["real"] = 5
        self.assertIn("not the consultant's", " ".join(T.problems(rec)))
        self.pics()
        from PIL import Image
        Image.new("RGB", (400, 500), "red").save(self.ours)
        other = self.record()
        T.judge(other, self.job)
        self.assertIn("different version", " ".join(T.problems(C.load(other))))

    def test_a_design_must_be_ripped_from_a_high_performer(self):
        self.assertEqual(self.judged(verdict()), [])
        rec = C.load(self.record())
        for why, bad in (("Stripe", False), ("top ad for 90 days", False), ("it looks nice", True), (None, True)):
            rec["reference"]["winner"] = why
            self.assertEqual("TC-WINNER" in " ".join(T.problems(rec)), bad, why)
        rec["made"], rec["reference"]["winner"] = "2026-12-20T09:00:00+00:00", None  # older records stay valid
        self.assertNotIn("TC-WINNER", " ".join(T.problems(rec)))

    def test_pictures_come_from_higgsfield_or_are_real(self):
        self.assertEqual(self.judged(verdict()), [])
        rec = C.load(self.record())
        for art, bad in ((JOB, False), ("none: real client photos and Discord screenshots", False), ("none: drew boxes in CSS", True),
                         ("none", True), (None, True), ("made in higgsfield", True)):
            rec["graphics"] = art
            self.assertEqual("TC-GRAPHICS" in " ".join(T.problems(rec)), bad, art)
        rec["made"], rec["graphics"] = "2026-12-20T09:00:00+00:00", None  # older records stay valid
        self.assertNotIn("TC-GRAPHICS", " ".join(T.problems(rec)))

    def test_words_only_is_measured_not_claimed(self):
        from PIL import Image, ImageDraw

        def ad(name, ink="white", box=None, photo=False):
            path = os.path.join(self.d, name)
            im = Image.new("RGB", (400, 500), (255, 49, 49))
            d = ImageDraw.Draw(im)
            for y in range(60, 420, 70):
                for x in range(40, 340, 40):
                    d.rectangle([x, y, x + 24, y + 40], fill=ink)
            if box:
                d.rectangle(box, outline=ink, width=4)
            if photo:
                im.paste(Image.radial_gradient("L").convert("RGB").resize((90, 90)), (300, 400))
            im.save(path)
            return path
        words, boxed, pic = ad("w.png"), ad("b.png", box=[10, 10, 390, 490]), ad("p.png", photo=True)
        self.assertIsNone(T.words_only(words))
        self.assertIn("too big to be a letter", T.words_only(boxed))
        self.assertIn("other colours", T.words_only(pic))
        self.assertIn("still image", T.words_only("ad.mp4"))

        def says(kind="ad-static", ours=words, ref=words, art="none: words only", covers=()):
            return T.art_problem({"kind": kind, "graphics": art, "asset": {"path": ours}, "reference": {"path": ref}, "covers": {c: "" for c in covers}})
        self.assertIsNone(says())
        self.assertIn("winner must be words only", says(ref=pic))      # the winner had a picture, so ours needs one
        self.assertIn("doesn't hold", says(covers=[pic]))              # every size that ships is measured
        self.assertIn("needs pictures", says(kind="page"))
        self.assertIn("Higgsfield", says(art="none: text only"))
        self.assertIn("Higgsfield", says(art="none"))

    def test_fix_verdict_blocks_until_the_owner_overrules(self):
        must = {"must": True, "problem": "Looks like a template", "evidence": "three icon cards", "source": 1, "fix": "Use the real screenshot"}
        self.assertEqual(self.judged(verdict(verdict="fix", fixes=[must])), [])
        path = self.record()
        T.judge(path, self.job)
        T.sheet(path)
        self.assertIn("consultant says fix", " ".join(T.problems(C.load(path))))
        T.owner_ok(path, "looks good, run it", "cmsg_1")
        self.assertEqual(T.problems(C.load(path)), [])
        rec = C.load(path)
        rec["hard_fails"] = ["guarantee at 33 px"]
        self.assertIn("TC-HARD", " ".join(T.problems(rec)))

    def test_records_from_before_the_judge_keep_passing(self):
        self.assertEqual(self.judged(verdict()), [])
        path = self.record(made="2026-12-23T00:00:00+00:00")
        rec = dict(C.load(path), hard_fails=[], gaps="none, same layout")
        self.assertEqual([p for p in T.problems(rec) if "TC-SHEET" not in p], [])

    def test_both_scripts_agree_on_rubric_and_fingerprint(self):
        self.assertEqual(C.RUBRIC, T.rubric({"made": T.JUDGED_FROM}))
        for p in self.pics() + [__file__]:
            self.assertEqual(C.sha(p), T.fingerprint(p))


if __name__ == "__main__":
    unittest.main()
