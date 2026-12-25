"""Audit fixes, batch S3: the checks on videos (fonts, contrast, sound), page copies and the taste critic."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from property import ROOT  # noqa: E402
import check_brief  # noqa: E402
import design_rules  # noqa: E402
import page_compare  # noqa: E402
import ref_compare  # noqa: E402
from test_consultant import C, JOB, T, Base, research, verdict  # noqa: E402

SCRIPTS = os.path.join(ROOT, ".claude", "skills", "claude-editor", "scripts")


def run_main(module, *args):
    """(exit code, printed text) of a script's main()."""
    out = io.StringIO()
    with mock.patch.object(sys, "argv", ["x", *args]), contextlib.redirect_stdout(out):
        code = module.main()
    return code, out.getvalue()


class Fonts(unittest.TestCase):
    ASS = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, Bold\n"
           "Style: A,No Such Font Zz,80,-1\n\n[Events]\nFormat: Layer, Start, End, Style, Text\nDialogue: 0,0:00:00.50,0:00:01.00,A,%s\n")

    def fallbacks(self, text, log=None):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "t.ass")
            with open(p, "w", encoding="utf-8") as f:
                f.write(self.ASS % text)
            if log is None:
                return design_rules.fallbacks(p, d)
            with mock.patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0, "", log)):
                return design_rules.fallbacks(p, d)

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
    def test_missing_font_is_caught_when_its_line_starts_later(self):
        self.assertIn("No Such Font Zz", " ".join(self.fallbacks("Hello")))

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
    def test_character_no_font_has_is_reported(self):
        self.assertIn("no installed font has", " ".join(self.fallbacks("Hello \U0010fff0")))

    def test_emoji_borrowed_from_another_font_is_not_a_missing_font(self):
        good = "fontselect: (Montserrat ExtraBold, 700, 0) -> Montserrat-ExtraBold, 0, Montserrat-ExtraBold\n"
        borrowed = "fontselect: (Montserrat ExtraBold, 700, 0) -> /f/FreeSans.ttf, 0, FreeSans\n"
        self.assertEqual(self.fallbacks("Hi \u274c", good + borrowed), [])
        self.assertIn("blocky pixels", " ".join(self.fallbacks("Hi", good + borrowed.replace("FreeSans", "UnifontUpper"))))
        self.assertIn("used 'FreeSans'", " ".join(self.fallbacks("Hi \u274c", borrowed)))

    def test_font_advice_is_a_name_the_check_accepts(self):
        for face in ("Helvetica Neue Bold", "Helvetica"):
            advice = design_rules.BLOCKED[design_rules.family(face)[0]].split("use ")[1].split(",")[0]
            self.assertEqual(design_rules.check({"font_hook": advice}), [])
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(design_rules.main(["x", "check", "TeX Gyre Heros Bold"]), 1)
        self.assertIn("write 'TeXGyreHeros'", out.getvalue())

    def test_title_without_an_outline_says_contrast_was_not_checked(self):
        for look, warned in (("V1", False), ("V2", True), ("V3", False), ("V4", True)):
            cfg = {"work": "", "words": "", "src": "", "name": "", "segments": [[0, 1]], "hook": "One two three", "hook_look": look}
            self.assertEqual("contrast against the footage is not checked" in " ".join(check_brief.validate(cfg)[1]), warned, look)


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
class Sound(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, cls.d, True)
        for name, audio in (("both", ["-af", "pan=stereo|c0=c0|c1=c0"]), ("left", ["-af", "pan=stereo|c0=c0|c1=0*c0"]), ("silent", ["-an"])):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=180x320:d=2:r=30", "-f", "lavfi", "-i",
                            "sine=f=440:d=2", *audio, "-c:v", "libx264", "-pix_fmt", "yuv420p", os.path.join(cls.d, name + ".mp4")], check=True)

    def compare(self, ours, ref):
        with mock.patch.object(ref_compare, "CACHE", os.path.join(self.d, "cache")):
            return run_main(ref_compare, os.path.join(self.d, ours), os.path.join(self.d, ref))

    def test_one_ear_is_not_mono(self):
        code, out = self.compare("left.mp4", "both.mp4")
        self.assertEqual(code, 1)
        self.assertRegex(out, r"stereo_corr .*MISMATCH")
        self.assertEqual(self.compare("both.mp4", "both.mp4")[0], 0)

    def test_no_sound_track_is_a_mismatch_not_a_crash(self):
        for pair in (("silent.mp4", "both.mp4"), ("both.mp4", "silent.mp4")):
            code, out = self.compare(*pair)
            self.assertEqual(code, 1)
            self.assertRegex(out, r"first_sound_s .*MISMATCH")

    def test_render_check_says_the_sound_is_missing(self):
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "check_render.py"), os.path.join(self.d, "silent.mp4")],
                           capture_output=True, text=True)
        self.assertIn("no sound track", r.stdout)
        self.assertEqual((r.returncode, r.stderr), (1, ""))

    def test_a_file_that_is_no_video_still_stops(self):
        bad = os.path.join(self.d, "bad.mp4")
        with open(bad, "wb") as f:
            f.write(b"not a video")
        with self.assertRaises(subprocess.CalledProcessError):
            ref_compare._pcm(bad)

    def test_report_counts_from_any_folder(self):
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        os.chdir(self.d)
        with mock.patch.object(ref_compare, "CACHE", os.path.join(self.d, "cache")):
            run_main(ref_compare, "both.mp4", "both.mp4")
        os.chdir(here)
        import check_render
        with open(os.path.join(self.d, "both.mp4.ref_compare.json")) as f:
            self.assertTrue(check_render.ref_gate({"reference": "both.mp4"}, os.path.join(self.d, "both.mp4"), json.load(f))[0])


class PageCopy(unittest.TestCase):
    def test_missing_block_is_marked_in_the_table(self):
        from PIL import Image
        block = {"width_pct": 50, "font_px": 60, "height_px": 80, "top_px": 100}

        def shoot(url, sels, vw, vh, png):
            Image.new("RGB", (10, 10)).save(png)
            return {"m": {"headline": block, "vsl": block if url == "ref" else None}, "notes": [], "early": ""}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(page_compare, "shoot", shoot):
            code, out = run_main(page_compare, "ours", "ref", "--block", "headline=h1", "--block", "vsl=iframe", "--out", d)
        self.assertEqual(code, 1)
        for line in out.splitlines():
            if line.startswith(("vsl", "headline")):
                self.assertEqual("MISMATCH" in line, line.startswith("vsl"), line)


class Critic(Base):
    def picture(self, name, colour="gold", size=(400, 500)):
        from PIL import Image
        p = os.path.join(self.d, name)
        Image.new("RGB", size, colour).save(p)
        return p

    def record(self, v=None, ours=None, kind="graphic", cli=(), judged=True):
        """A record made and scored the normal way; the judge sees only the main picture."""
        ours, win = ours or self.picture("ours.png"), self.picture("winner.png", "navy")
        with mock.patch.object(T, "CRITIC_DIR", os.path.join(self.d, "critic")), contextlib.redirect_stdout(io.StringIO()) as out:
            T.main(["x", "init", ours, "--kind", kind, "--reference", win, "--source", "saaslandingpage.com", "--winner", "Stripe",
                    "--graphics", JOB, *cli])
        path = out.getvalue().strip()
        if judged:
            with contextlib.redirect_stdout(io.StringIO()):
                C.new("design", "Landing page for a free trading Discord guide, for small communities")
                job = max((os.path.join(self.d, "jobs", j) for j in os.listdir(os.path.join(self.d, "jobs"))), key=os.path.getctime)
                C.write(os.path.join(job, "research.json"), research(self.d))
                self.assertEqual(C.seal(job), [])
                C.reveal(job, [ours], win)
            C.write(os.path.join(job, "verdict-1.json"), v or verdict())
            T.judge(path, job)
            T.sheet(path)
        return path

    def problems(self, path, **change):
        return " ".join(T.problems(dict(C.load(path), **change)))

    def test_an_ad_does_not_carry_pictures_the_judge_never_saw(self):
        extra = self.picture("never_judged.png", "red")
        for kind in ("ad-static", "graphic"):
            self.assertIn("never saw " + extra, self.problems(self.record(kind=kind, cli=["--covers", extra, "--force"])))
        self.assertEqual(self.problems(self.record(cli=["--force"])), "")

    def test_a_page_may_load_other_pictures_but_check_names_them(self):
        extra, phone = self.picture("logo.png", "red"), self.picture("phone.png", size=(360, 800))
        path = self.record(kind="page", cli=["--covers", extra, "--mobile", phone])
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(T.main(["x", "check", path]), 0)
        self.assertIn("never saw " + extra, out.getvalue())

    def test_a_winner_needs_a_name_or_a_number_not_a_capital_letter(self):
        rec = C.load(self.record(judged=False))
        for why, bad in (("It looks nice", True), ("Looks very clean and modern", True), ("Looks nice", True), ("Nice", True),
                         ("It looks nice. Very clean", True), ("Stripe", False), ("Grant Cardone", False), ("Stripe homepage", False),
                         ("live opt-in by Alex Hormozi", False), ("Top ad for 90 days", False), ("our own live winner, $24K cash", False)):
            rec["reference"]["winner"] = why
            self.assertEqual("TC-WINNER" in " ".join(T.problems(rec)), bad, why)

    def test_code_drawn_pictures_are_not_real_material(self):
        for art, bad in (("none: drew the logo in CSS", True), ("none: no photos, boxes drawn in code", True), ("none: no photos", True),
                         ("none: text card with the real profile photo of Andy", False), ("none: photo of a hand-drawn whiteboard", False),
                         ("none: no photos, real footage only", False), ("none: screenshots of our discount code page", False)):
            self.assertEqual(T.art_problem({"kind": "graphic", "graphics": art}) is not None, bad, art)

    def test_only_the_rubric_is_added_up(self):
        path = self.record(verdict(scores={"winner": dict.fromkeys(C.RUBRIC, 5), "ours": dict(dict.fromkeys(C.RUBRIC, 4), total=24)}))
        self.assertEqual(T.totals(C.load(path)), (30, 24))
        self.assertIn("TC-BAR", self.problems(path))

    def test_a_design_is_not_exempt_because_its_topic_is_a_report(self):
        for why, bad in (("Landing page hero for the free report", True), ("Facebook ad for the data course launch", True),
                         ("The new thumbnail, with a chart in it", True), ("report with data tables (AI cost vs ad spend), not a design", False),
                         ("Ad spend by week, data table for Monday", False), ("evidence: screenshots of two landing pages, before and after", False),
                         ("Evidence screenshot of the landing page for the bug", False), ("Ad-level data table for the Monday list", False),
                         ("CPBC by week line chart for the Monday list", False), ("Landing page conversion chart for Monday", False),
                         ("Data table comparing ads for the last 7 days", False), ("Table with ads, one row each day", False)):
            probs = T.exempt(self.picture("x.png"), why, os.path.join(self.d, "critic"))[1]
            self.assertEqual(bool(probs), bad, why)

    def test_phone_shot_has_a_phone_width(self):
        for width, bad in ((360, False), (720, False), (1080, False), (1440, True)):
            path = self.record(kind="page", judged=False, cli=["--force", "--mobile", self.picture("m.png", size=(width, 900))])
            self.assertEqual("TC-MOBILE" in self.problems(path), bad, width)

    def test_owner_ok_says_when_it_does_not_count(self):
        path = self.record(judged=False)

        def ok(message):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                return T.main(["x", "owner-ok", path, "--quote", "looks good", "--message", message]), out.getvalue()
        self.assertEqual(ok("cmsg_1"), (0, "counts\n"))
        code, said = ok("1234")
        self.assertEqual((code, "cmsg_" in said), (1, True))
        C.write(path, dict(C.load(path), made="2026-12-20T09:00:00+00:00"))
        code, said = ok("cmsg_1")
        self.assertEqual((code, "init this version again" in said), (1, True))

    def test_failed_tries_are_counted_for_the_maker(self):
        weak = verdict(scores={"winner": dict.fromkeys(C.RUBRIC, 5), "ours": dict.fromkeys(C.RUBRIC, 4)})
        paths = [self.record(weak, ours=self.picture("ad.png", (n, 0, 0))) for n in range(4)]
        self.assertEqual([C.load(p)["attempt"] for p in paths], [1, 2, 3, 4])
        self.assertIn("TC-TRIES", self.problems(paths[3]))
        self.assertEqual(self.problems(paths[3], owner_ok={"quote": "use this one", "message": "cmsg_1"}), "")
        self.assertEqual(C.load(self.record(ours=self.picture("other.png", "red"), judged=False))["attempt"], 1)

    def test_a_pass_starts_the_count_again(self):
        made = []
        for n, v in enumerate((verdict(scores={"winner": dict.fromkeys(C.RUBRIC, 5), "ours": dict.fromkeys(C.RUBRIC, 4)}), verdict(), None)):
            path = self.record(v, ours=self.picture("page.png", (n, 0, 0)), judged=v is not None)
            made.append(C.load(path)["attempt"])
            C.write(path, dict(C.load(path), made=f"2026-12-25T1{n}:00:00+00:00"))
        self.assertEqual(made, [1, 2, 1])

    def test_later_frames_of_an_animation_count(self):
        from PIL import Image
        paths = []
        for last in ("gold", "red"):
            paths.append(os.path.join(self.d, last + ".gif"))
            Image.new("RGB", (40, 40), "navy").save(paths[-1], save_all=True, append_images=[Image.new("RGB", (40, 40), last)])
        self.assertNotEqual(T.fingerprint(paths[0]), T.fingerprint(paths[1]))

    def test_a_phone_photo_keeps_its_fingerprint_when_the_file_is_stamped(self):
        from PIL import Image
        path = os.path.join(self.d, "photo.jpg")
        Image.new("RGB", (40, 40), "navy").save(path, format="MPO", save_all=True, append_images=[Image.new("RGB", (10, 10), "red")])
        before = T.fingerprint(path)
        with open(path, "rb") as f:
            data = f.read()
        at = data.index(b"\xff\xdb")  # after the header blocks, so the second picture's offset is now wrong
        with open(path, "wb") as f:
            f.write(data[:at] + b"\xff\xeb\x03\xea" + b"c" * 1000 + data[at:])
        self.assertEqual(T.fingerprint(path), before)

    def test_page_sheet_has_room_for_both_score_lines(self):
        from PIL import Image, ImageDraw
        tall, win = self.picture("tall.png", size=(1440, 9000)), self.picture("win.png", "navy", (1440, 9000))
        path = self.record(judged=False, kind="page")
        rec = C.load(path)
        rec["asset"], rec["reference"]["path"], rec["gaps"] = T._entry(tall), win, "its proof photo is much bigger " * 12
        C.write(path, rec)
        drawn, real = [], ImageDraw.ImageDraw.text

        def text(self_, xy, s, **kw):
            drawn.append((xy, s, kw["font"].getlength(s)))
            return real(self_, xy, s, **kw)
        with mock.patch.object(ImageDraw.ImageDraw, "text", text):
            with Image.open(T.sheet(path)) as im:
                wide = im.width
        for (x, y), s, length in drawn:
            rest = [x2 for (x2, y2), _, _ in drawn if y2 == y and x2 > x]
            self.assertLessEqual(x + length, min(rest, default=wide), s)
        self.assertEqual(" ".join(s for _, s, _ in drawn).count("much bigger"), 12)
