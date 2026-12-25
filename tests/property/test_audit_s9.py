"""Video editor fixes from the December audit: brief check, builder, render check, reference study tools, installer."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

from property import ROOT

SKILLS = os.path.join(ROOT, ".claude", "skills")
SCRIPTS = os.path.join(SKILLS, "claude-editor", "scripts")
import check_brief  # noqa: E402
import check_render  # noqa: E402
import words as words_script  # noqa: E402

BANNER = "For $10K+ Trading Discord Owners\\N"
CLIENT = sorted(check_brief.NOT_IN_OPENING)[1].title()
FFMPEG = shutil.which("ffmpeg")


def spoken(text, step=0.4):
    return [{"w": w, "s": round(i * step, 2), "e": round(i * step + step - 0.1, 2)} for i, w in enumerate(text.split())]


def ff(*args, **kw):
    return subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True, capture_output=True, **kw).stdout


class Folder(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)

    def path(self, *p):
        return os.path.join(self.d, *p)

    def save(self, name, data):
        with open(self.path(name), "w") as f:
            f.write(data if isinstance(data, str) else json.dumps(data))
        return self.path(name)


class Brief(Folder):
    def errs(self, say="we fix your page", **kw):
        self.save("w.json", spoken(say))
        cfg = {"work": "w", "words": "w.json", "src": "s.mov", "name": "n", "segments": [[0, 9]], "hook_look": "V2",
               "hook": BANNER + "The WORST way to grow your Discord", "template": "T3", "surface": "ad"}
        return check_brief.validate(dict(cfg, **kw), base=self.d)[0]

    def says(self, part, errors):
        self.assertTrue(any(part in e for e in errors), errors)

    def test_good_config_passes(self):
        self.assertEqual(self.errs(), [])
        self.assertEqual(self.errs(hook_sub="Free training on the next page"), [])

    def test_title_sub_line_is_checked(self):
        e = self.errs(hook_sub=f"How {CLIENT} earned $15M")
        for part in ("rule 7", "make/earn", "$15M", "no $ figure"):
            self.says(part, e)

    def test_caption_fix_is_checked_and_cannot_hide_what_he_says(self):
        self.says("rule 7", self.errs("mister nobody did it", fixes={"nobody": CLIENT}))
        self.says("money", self.errs("we fix your mony page", fixes={"mony": "money"}))
        self.says("money", self.errs("we fix your money page", fixes={"money": "members"}))
        self.assertEqual(self.errs("we fix your discrod page", fixes={"discrod": "Discord"}), [])

    def test_first_title_word_is_checked(self):
        self.says("money", self.errs(hook=BANNER + "Money leaks from your Discord"))
        self.says("guarantee", self.errs(hook=BANNER + "Guaranteed growth for your Discord"))
        self.says("rule 7", self.errs(hook=BANNER + f"{CLIENT} fixed his trading Discord"))

    def test_per_month_figures(self):
        for say in ("he went to 40k monthly", "he does 40k every month", "he does 40k each month", "he does 40k a month"):
            self.says("rule 4", self.errs(say))
        self.says("rule 4", self.errs(hook=BANNER + "From 5K to 40K a month", template="T5"))
        self.assertEqual(self.errs("40 calls went out last month"), [])

    def test_missing_words_file_is_an_error(self):
        self.says("words file not found", self.errs(words="gone.json"))

    def test_ad_copy_rules_cover_video(self):
        for say, rule in (("we worked with 3M Trading", "NO-3M"), ("or you don't pay", "GUARANTEE"),
                          ("we script the videos", "OFFER-FACT"), ("other gurus say", "NO-GURUS")):
            self.says(rule, self.errs(say))
            self.assertEqual([e for e in self.errs(say, surface="organic", hook="The WORST way to grow") if rule in e], [])

    def test_banned_claims_in_other_wordings(self):
        for say in ("fifteen million", "$15,000,000", "$15 million"):
            self.says("$15M", self.errs(say))
        for say in ("in the last two years", "in the past 2 years"):
            self.says("two years", self.errs(say))
        self.assertEqual(self.errs("the last two videos"), [])

    def test_counts_are_not_years(self):
        for say in ("we have 2000 members inside", "2000 paying members", "they charge $2000 today", "we have 2000+ paying members"):
            self.assertEqual(self.errs(say), [], say)
        for say in ("back in 2000 it worked", "since 2024 traders left", "in 2026", "in 2024 members left"):
            self.says("dated year", self.errs(say))

    def test_everyday_verb_is_not_a_client(self):
        self.assertEqual(self.errs("stop trying to chase leads"), [])
        for say in ("then Chase joined", "then CHASE joined"):
            self.says("rule 7", self.errs(say))
        self.says("rule 7", self.errs(f"then {CLIENT.lower()} joined"))

    def test_emojis_outside_the_set(self):
        for bad in "\u2b50", "\u23f0", "\u2b55", "\U0001f1fa\U0001f1f8", "1\ufe0f\u20e3", "\U0001f600":
            self.says("allowed set", self.errs(hook=BANNER + "The WORST way to grow " + bad))
        for good in check_brief.EMOJI_OK + ["\u2122", "\u2192 now", "\u201cfast\u201d"]:
            self.assertEqual(self.errs(hook=BANNER + "The WORST way to grow " + good), [], good)

    def test_bad_segment_shows_its_message(self):
        for segs in ([[0, 1, 2]], [[0]], [0, 9]):
            self.says("segments must be", self.errs(segments=segs))

    def test_bad_accent_shows_a_message(self):
        for bad in ("#FFF", "yellow", None):
            self.says("is not a colour", self.errs(hook=BANNER + "The WORST way to *grow*", accent=bad))
        for good in ("#00FF00", "&H0000FF00", "&H0000D4FF&"):
            self.assertEqual(self.errs(hook=BANNER + "The WORST way to *grow*", accent=good), [])

    def test_word_on_a_join_is_kept_once(self):
        w = [{"w": "your", "s": 1.0, "e": 1.5}]
        for segs in ([[0, 1.25], [1.25, 3]], [[0, 1.25], [2, 3]], [[0, 0.5], [1.25, 3]]):
            self.save("w.json", w)
            got = check_brief.words_in_cut({"words": "w.json", "segments": segs}, self.d)
            self.assertEqual([x["w"] for x in got], ["your"], segs)


@unittest.skipUnless(FFMPEG, "ffmpeg not installed")
class Build(Folder):
    def source(self, size="1080x1920", extra=()):
        ff("-f", "lavfi", "-i", f"color=c=gray:s={size}:d=2:r=30", "-f", "lavfi", "-i", "sine=f=440:d=2", *extra,
           "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", self.path("src.mp4"))

    def build(self, say="hello", cwd=None, conf="c.json", draft=True, **kw):
        self.save("w.json", spoken(say))
        cfg = {"work": self.d, "words": self.path("w.json"), "src": self.path("src.mp4"), "name": "n", "segments": [[0, 1.8]],
               "hook": "The WORST way to grow", "hook_look": "V2", "template": "T3", "surface": "organic"}
        self.save("c.json", dict(cfg, **kw))
        # the licensed fonts aren't installed in CI
        stub = f"import runpy,sys;sys.path.insert(0,{SCRIPTS!r});import design_rules;design_rules.fallbacks=lambda *a:[];" \
               f"sys.argv=['build_cut.py',{conf!r}]+{['--draft'] * draft!r};runpy.run_path({os.path.join(SCRIPTS, 'build_cut.py')!r})"
        return subprocess.run([sys.executable, "-c", stub], capture_output=True, text=True, cwd=cwd or self.d)

    def frame(self, video="draft/n_draft.mp4"):
        """(width, height, gray pixels) of the first captioned frame."""
        size = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                               "-of", "csv=p=0", self.path(video)], capture_output=True, text=True).stdout.split(",")
        w, h = int(size[0]), int(size[1])
        return w, h, ff("-ss", "0.1", "-i", self.path(video), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-")

    def ok(self, r):
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_files_are_found_beside_the_config(self):
        self.source()
        os.mkdir(self.path("out"))
        os.mkdir(self.path("elsewhere"))
        rel = {"work": "out", "words": "w.json", "src": "src.mp4"}
        self.ok(self.build(cwd=self.path("elsewhere"), conf="../c.json", **rel))
        self.assertTrue(os.path.exists(self.path("out", "draft", "n_draft.mp4")))

    def test_no_words_file_never_renders(self):
        self.source()
        for empty in ("", None):
            self.assertIn("no words file", self.build(words=empty).stderr)
        self.assertFalse(os.path.exists(self.path("draft", "n_draft.mp4")))

    def test_fixed_word_reaches_the_caption(self):
        self.source()
        self.ok(self.build("get discrod.", fixes={"discrod": "Discord"}))
        with open(self.path("draft", "caps.ass")) as f:
            self.assertIn("GET DISCORD.", f.read())

    def test_accent_and_sub_line_follow_the_config(self):
        self.source()
        self.ok(self.build(hook="The WORST way to *grow*", accent="#00FF10", hook_size=50, hook_sub="free training"))
        with open(self.path("draft", "caps.ass")) as f:
            ass = f.read()
        self.assertIn("{\\c&H0010FF00&}grow", ass)
        self.assertIn("{\\fs31}free training", ass)

    def test_other_sizes_come_out_1080x1920(self):
        for size in ("720x1280", "1512x2688", "1280x720"):
            self.source(size)
            self.ok(self.build(draft=False))
            self.assertEqual(self.frame("n_master.mp4")[:2], (1080, 1920), size)

    def test_a_sideways_source_warns_about_the_crop(self):
        for size, warns in (("1280x720", True), ("1080x1920", False)):
            self.source(size)
            r = self.build()
            self.ok(r)
            self.assertEqual("of its width is kept" in r.stdout, warns, size)

    def test_hdr_is_converted(self):
        self.source(extra=("-vf", "format=yuv420p,geq=lum=180:cb=128:cr=128,setparams=color_primaries=bt2020:"
                                  "color_trc=arib-std-b67:colorspace=bt2020nc:range=tv"))
        self.ok(self.build())
        w, h, px = self.frame()
        # HLG 75% signal (180) is the white of a shirt or wall: it must come out clearly brighter, not relabelled
        self.assertGreater(px[(h - 10) * w + w // 2], 205)
        self.source(extra=("-vf", "geq=lum=180:cb=128:cr=128"))
        self.ok(self.build())
        self.assertAlmostEqual(self.frame()[2][(h - 10) * w + w // 2], (180 - 16) * 255 / 219, delta=20)

    def test_text_stays_inside_the_frame(self):
        self.source()
        self.ok(self.build("understanding communities everywhere", hook="Views but no members", template="T5"))
        w, h, px = self.frame()
        rows = range(int(h * 0.26), int(h * 0.45))  # captions
        if len({px[y * w + x] for y in rows for x in range(w // 3, w * 2 // 3)}) < 20:
            self.skipTest("no font installed")
        edge = [px[y * w + x] for y in rows for x in (2, 6, 10, w - 11, w - 7, w - 3)]
        self.assertLess(max(edge) - min(edge), 12)
        r = self.build(hook="FOR TRADING DISCORD OWNERS WHO ARE STUCK", hook_look="V4")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("px wide", r.stderr)


@unittest.skipUnless(FFMPEG, "ffmpeg not installed")
class Render(Folder):
    def results(self, master, **cfg):
        conf = self.save("c.json", dict({"src": master, "segments": [[0, 1]]}, **cfg)) if cfg else None
        return {n: (ok, d) for n, ok, d in check_render.run(master, conf)}

    def clip(self, sound, d=8, name="m.mp4"):
        ff("-f", "lavfi", "-i", f"color=c=gray:s=108x192:d={d}:r=10", "-f", "lavfi", "-i", sound, "-c:v", "libx264",
           "-pix_fmt", "yuv420p", "-c:a", "aac", self.path(name))
        return self.path(name)

    def test_sound_that_ends_early_is_silence(self):
        name = "no dead air (R-106)"
        ok, detail = self.results(self.clip("sine=f=440:d=5"))[name]
        self.assertFalse(ok)
        self.assertIn("silence at the end", detail)
        self.assertTrue(self.results(self.clip("sine=f=440:d=8"))[name][0])

    def test_mostly_silent_video_fails(self):
        loud = [9000, -9000] * 750
        for x in (loud + [0] * 18500, [0] * 20000):
            self.assertFalse(check_render.pace_gate(check_render.pauses(x, 1000), 20)[0])

    def test_new_render_needs_a_new_compare(self):
        m = self.clip("sine=f=440:d=2", 2)
        shutil.copy(m, self.path("ref.mp4"))
        compare = [sys.executable, os.path.join(SCRIPTS, "ref_compare.py"), m, self.path("ref.mp4")]
        env = dict(os.environ, HOME=self.d)
        gate = "copy of reference compared (picture + sound)"
        self.assertEqual(subprocess.run(compare, capture_output=True, env=env).returncode, 0)
        self.assertTrue(self.results(m, reference="ref.mp4")[gate][0])
        self.clip("anoisesrc=d=2", 2)
        ok, detail = self.results(m, reference="ref.mp4")[gate]
        self.assertFalse(ok)
        self.assertIn("run ref_compare.py again", detail)

    def test_upright_phone_clip_is_not_upscaled(self):
        ff("-f", "lavfi", "-i", "color=c=gray:s=1920x1080:d=1:r=10", "-f", "lavfi", "-i", "sine=d=1", "-pix_fmt", "yuv420p", self.path("a.mp4"))
        ff("-display_rotation", "90", "-i", self.path("a.mp4"), "-c", "copy", self.path("b.mp4"))
        for name, want in (("b.mp4", "source 1080x1920"), ("a.mp4", "source 1920x1080 upscaled")):
            res = self.results(self.path("a.mp4"), src=self.path(name))
            self.assertEqual(res["source size (upscale allowed)"][1], want)


class Study(Folder):
    @unittest.skipUnless(FFMPEG, "ffmpeg not installed")
    def test_transcription_gets_16_khz_mono(self):
        ff("-f", "lavfi", "-i", "sine=d=2", "-ac", "2", "-ar", "48000", self.path("48k.wav"))
        seen = []
        model = types.SimpleNamespace(transcribe=lambda a, **k: (seen.append(len(a)) or [], None))
        with mock.patch.dict(sys.modules, {"faster_whisper": types.SimpleNamespace(WhisperModel=lambda *a, **k: model)}):
            words_script.main([self.path("48k.wav"), self.path("o.json")])
        self.assertEqual(seen, [32000])

    def fetch(self, body):
        os.makedirs(self.path("bin"), exist_ok=True)
        tool = self.save("bin/yt-dlp", "#!/bin/sh\n" + body)
        os.chmod(tool, 0o755)
        subprocess.run(["bash", os.path.join(SCRIPTS, "taste_fetch.sh"), "01", "vid", "100"], capture_output=True,
                       env=dict(os.environ, HOME=self.d, PATH=self.path("bin") + os.pathsep + os.environ["PATH"]))
        return self.path("agent", "editing-taste-2026-12-20", "work", "01")

    def test_second_fetch_replaces_the_clip(self):
        # like yt-dlp: an existing window.mp4 is kept
        get = 'case "$*" in *download-sections*) [ -e window.mp4 ] || echo %s > window.mp4;; esac\n'
        out = self.fetch(get % "one")
        self.save(os.path.join(out, "analysis.json"), "{}")
        with open(os.path.join(self.fetch(get % "two"), "window.mp4")) as f:
            self.assertEqual(f.read(), "two\n")
        self.assertFalse(os.path.exists(os.path.join(out, "analysis.json")))
        self.fetch("exit 1\n")
        self.assertFalse(os.path.exists(os.path.join(out, "window_start.txt")))

    @unittest.skipUnless(FFMPEG, "ffmpeg not installed")
    def test_strip_refuses_times_before_the_clip(self):
        ff("-f", "lavfi", "-i", "testsrc=s=320x240:d=3:r=10", self.path("window.mp4"))
        self.save("window_start.txt", "100")
        self.save("analysis.json", {"onsets": [0.5]})
        run = lambda a, b: subprocess.run([sys.executable, os.path.join(SCRIPTS, "taste_strip.py"), self.d, a, b, "1"],
                                          capture_output=True, text=True)
        r = run("96", "101")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("starts at 100", r.stderr)
        self.assertIn("onsets [100.5]", run("100", "102").stdout)

    @unittest.skipUnless(FFMPEG, "ffmpeg not installed")
    def test_analyser_reads_a_wav_and_keeps_every_sound_hit(self):
        import numpy as np
        ff("-f", "lavfi", "-i", "color=c=gray:s=108x192:d=2:r=10", "-f", "lavfi", "-i", "sine=d=2", "-pix_fmt", "yuv420p", self.path("window.mp4"))
        self.save("window_start.txt", "0")
        lib = types.ModuleType("librosa")

        def load(path, **k):
            with open(path, "rb") as f:
                if f.read(4) != b"RIFF":  # librosa 1.x on an mp4
                    raise RuntimeError("Format not recognised")
            return np.zeros(100), 22050
        lib.load = load
        lib.frames_to_time = lambda f, **k: f * 0.02
        lib.feature = types.SimpleNamespace(rms=lambda **k: np.ones((1, 100)))
        lib.onset = types.SimpleNamespace(onset_strength=lambda **k: None, onset_detect=lambda **k: np.arange(500) / 5)
        lib.beat = types.SimpleNamespace(beat_track=lambda **k: (120.0, []))
        import runpy
        with mock.patch.dict(sys.modules, {"librosa": lib}), mock.patch.object(sys, "argv", ["x", self.d, "1"]):
            runpy.run_path(os.path.join(SCRIPTS, "taste_analyze.py"))
        with open(self.path("analysis.json")) as f:
            self.assertEqual(len(json.load(f)["onsets"]), 500)


class Installer(Folder):
    def test_rea_test_command_works_without_the_link_folder_on_path(self):
        os.makedirs(self.path("venv", "bin"))
        for tool in ("rea-video", "videomd"):
            os.chmod(self.save(f"venv/bin/{tool}", f"#!/bin/sh\necho {tool} $1\n"), 0o755)
        r = subprocess.run(["sh", os.path.join(SKILLS, "rea-tools", "scripts", "setup_rea.sh"), "test", "v.mp4"],
                           env={"PATH": "/usr/bin:/bin", "REA_HOME": self.d}, capture_output=True, text=True)
        self.assertEqual(r.stdout.split("\n")[:3], ["rea-video decompose", "rea-video summary", "videomd check"], r.stderr)
