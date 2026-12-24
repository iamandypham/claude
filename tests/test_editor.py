"""claude-editor: brief/config validation and render self-check (replaces SKILL.md sections 2-4 prose)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, ".claude", "skills", "claude-editor", "scripts")
sys.path.insert(0, SCRIPTS)
from check_brief import validate  # noqa: E402

BRIEF = {"draft": "x", "1_script": "s", "2_style": "talking-head hook", "3_voiceover": "on camera",
         "4_footage": "Drive abc", "5_claims": "none", "6_surface": "Meta ad", "7_done": "review passes"}


def cfg(**kw):
    c = {"work": "w", "words": "", "src": "s.mov", "name": "n", "segments": [[0, 2], [3, 5]],
         "hook": "For $10K+ Trading Discord Owners\\NThe WORST way to grow your Discord ❌",
         "hook_look": "V2", "template": "T3", "surface": "ad"}
    c.update(kw)
    return c


def errs(c, brief=None, words=None):
    d = tempfile.mkdtemp()
    if words is not None:
        json.dump(words, open(os.path.join(d, "words.json"), "w"))
        c = dict(c, words="words.json")
    return validate(c, brief, base=d)[0]


class Brief(unittest.TestCase):
    def test_good_ad(self):
        self.assertEqual(errs(cfg(), BRIEF), [])

    def test_brief_fields_required(self):
        b = dict(BRIEF, **{"5_claims": ""})
        self.assertTrue(any("5_claims" in e for e in errs(cfg(), b)))

    def test_check_needs_no_prose_files(self):
        # ablation 4 Dec: with styles/*.md removed, check_brief rejected every brief (runs could not render)
        import check_brief
        self.assertFalse(hasattr(check_brief, "STYLES_DIR"))
        self.assertIn("talking-head-hook", check_brief.STYLES)

    def test_title_may_not_repeat_the_first_line(self):
        # dreaming 270: Andy 22 Dec on "Every trader tells me the same thing" over himself saying it
        from check_brief import title_repeats
        said = "Every trader tells me the same thing. I have a strategy that works."
        self.assertTrue(title_repeats("Every trader tells me the same thing.", said))
        self.assertFalse(title_repeats("You have a strategy. You don't have a system.", "Every trader tells me the same thing."))
        words = [{"w": w, "s": i * .3, "e": i * .3 + .2} for i, w in enumerate("The worst way to grow your discord.".split())]
        self.assertTrue(any("repeats" in e for e in errs(cfg(), words=words)))

    def test_style_must_exist(self):
        self.assertTrue(any("2_style" in e for e in errs(cfg(), dict(BRIEF, **{"2_style": "cinematic"}))))

    def test_hook_margin_r101(self):
        self.assertTrue(any("R-101" in e for e in errs(cfg(hook_margin_v=200))))

    def test_tail_r104(self):
        self.assertTrue(any("R-104" in e for e in errs(cfg(tail=0.1))))

    def test_segments_order(self):
        self.assertTrue(errs(cfg(segments=[[3, 5], [0, 2]])))
        self.assertTrue(errs(cfg(segments=[[2, 1]])))

    def test_surface_and_template_required(self):
        c = cfg()
        del c["surface"], c["template"]
        e = errs(c)
        self.assertTrue(any("surface" in x for x in e) and any("template" in x for x in e))

    def test_ad_needs_for_banner(self):
        self.assertTrue(any("rule 5" in e for e in errs(cfg(hook="The WORST way to grow your Discord ❌"))))

    def test_ad_unsafe_templates(self):
        self.assertTrue(any("T1" in e for e in errs(cfg(template="T1"))))
        self.assertTrue(any("T8" in e for e in errs(cfg(template="T8"))))

    def test_ad_no_dollar_in_title(self):
        self.assertTrue(any("$ figure" in e for e in errs(cfg(hook="For Trading Discord Owners\\NHow we did $20M+ for Discords", template="T5"))))

    def test_organic_allows_t1_and_dollar(self):
        c = cfg(surface="organic", template="T5", hook="How we did $20M+ for trading Discords")
        self.assertEqual(errs(c), [])

    def test_word_count(self):
        self.assertTrue(any("words" in e for e in errs(cfg(hook="For Trading Discord Owners\\NGrow ❌"))))
        long = "For Trading Discord Owners\\N" + " ".join(["word"] * 12)
        self.assertTrue(any("words" in e for e in errs(cfg(hook=long))))
        self.assertEqual(errs(cfg(hook=long, template="T10")), [])

    def test_emoji_rules(self):
        self.assertTrue(any("emoji" in e for e in errs(cfg(hook="For Trading Discord Owners\\NThe WORST ❌ way to grow 🔥"))))
        self.assertTrue(any("end" in e for e in errs(cfg(hook="For Trading Discord Owners\\N❌ The WORST way to grow"))))
        self.assertTrue(any("allowed set" in e for e in errs(cfg(hook="For Trading Discord Owners\\NThe WORST way to grow 😀"))))
        self.assertEqual(errs(cfg(template="T2", hook="For Trading Discord Owners\\NFree Discord links are DEAD ☠️❌")), [])

    def test_one_caps_word_unless_v4(self):
        c = cfg(hook="For Trading Discord Owners\\NThe WORST WAY to GROW")
        self.assertTrue(any("ALL-CAPS" in e for e in errs(c)))
        self.assertFalse(any("ALL-CAPS" in e for e in errs(dict(c, hook_look="V4"))))

    def test_ad_banned_words_in_hook_and_speech(self):
        self.assertTrue(any("money" in e for e in errs(cfg(hook="For Trading Discord Owners\\NStop losing money on your Discord"))))
        words = [{"w": "we", "s": 0.1, "e": 0.3}, {"w": "made", "s": 0.4, "e": 0.6}, {"w": "15", "s": 3.2, "e": 3.4}, {"w": "million", "s": 3.4, "e": 3.8}]
        e = errs(cfg(), words=words)
        self.assertTrue(any("make/earn" in x for x in e) and any("$15M" in x for x in e))

    def test_dropped_words_not_checked(self):
        words = [{"w": "money", "s": 2.2, "e": 2.6}]  # between segments: cut out
        self.assertEqual(errs(cfg(), words=words), [])

    def test_per_month_in_opening(self):
        words = [{"w": w, "s": i * 0.4, "e": i * 0.4 + 0.3} for i, w in enumerate("he went to 40k a month".split())]
        self.assertTrue(any("rule 4" in e for e in errs(cfg(segments=[[0, 5]]), words=words)))

    def test_names_need_ok_and_not_in_opening(self):
        words = [{"w": "Jack", "s": 0.5, "e": 0.8}]
        e = errs(cfg(), words=words)
        self.assertTrue(any("rule 7" in x for x in e) and any("rule 2" in x for x in e))
        self.assertFalse(any("rule 7" in x for x in errs(cfg(names_ok=["Jack"]), words=words)))

    def test_example_config_passes(self):
        ex = json.load(open(os.path.join(SCRIPTS, "..", "examples", "louis-views-t1_v2.json")))
        brief = json.load(open(os.path.join(SCRIPTS, "..", "examples", "louis-views-t1_brief.json")))
        self.assertEqual(validate(ex, brief)[0], [])

    def test_build_cut_refuses_bad_config(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "c.json")
        json.dump(cfg(hook_margin_v=10), open(p, "w"))
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "build_cut.py"), p], capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("R-101", r.stdout)

    def test_template_error_lists_templates(self):
        self.assertTrue(any("T5 How to build" in e for e in errs(cfg(template="T11"))))

    def test_fonts_licensed_only_d_f1(self):
        # Andy 14 Dec 2026 asked for Apple SF fonts + Helvetica Neue LT Std 75 Bold; neither licence covers ads.
        for face in ("SF Pro Display Bold", "Helvetica Neue LT Std 75 Bold", "New York Large Bold", "Comic Sans MS"):
            self.assertTrue(any("D-F1" in e for e in errs(cfg(font_hook=face))), face)
            self.assertTrue(any("D-F1" in e for e in errs(cfg(font_caps=face))), face)
        for face in ("Inter ExtraBold", "Inter Display Black", "TeXGyreHeros", "Montserrat Black"):
            self.assertEqual(errs(cfg(font_hook=face, font_caps=face)), [], face)
        # libass only knows the Windows name; the display name silently fell back to Inter (14 Dec 2026)
        self.assertTrue(any("D-F2" in e for e in errs(cfg(font_hook="TeX Gyre Heros Bold"))))

    def test_text_contrast_d_c1(self):
        from design_rules import contrast
        self.assertGreater(contrast("#FFFFFF", "#000000"), 20)
        self.assertAlmostEqual(contrast("&H0000D4FF", "#FFD400"), 1.0)
        # yellow *keyword* on the V1 white box is unreadable; on V4 (dark outline) it is fine
        v1 = cfg(hook_look="V1", hook="For $10K+ Trading Discord Owners\\NThe WORST way to grow *Discord* ❌")
        self.assertTrue(any("D-C1" in e for e in errs(v1)))
        self.assertFalse(any("D-C1" in e for e in errs(dict(v1, hook_look="V2"))))
        self.assertTrue(any("D-C1" in e for e in errs(dict(v1, hook_look="V2", accent="&H00303030"))))


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
class FontFallback(unittest.TestCase):
    def test_missing_font_is_reported_d_f2(self):
        from design_rules import fallbacks
        d = tempfile.mkdtemp()
        p = os.path.join(d, "t.ass")
        open(p, "w").write("[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n\n[V4+ Styles]\n"
                           "Format: Name, Fontname, Fontsize, Bold\nStyle: A,No Such Font Zz,80,-1\n\n[Events]\n"
                           "Format: Layer, Start, End, Style, Text\nDialogue: 0,0:00:00.00,0:00:01.00,A,Hello\n")
        self.assertTrue(any("No Such Font Zz" in x for x in fallbacks(p, d)))


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
class DeadAir(unittest.TestCase):
    """R-106 (Andy, 24 Dec 2026: "there's silences, not paced well"; repeat of 10 Dec)."""

    @staticmethod
    def gate(parts, beat=None, sr=1000):
        """parts = [(is_speech, seconds)]; speech = loud square wave."""
        from check_render import pace_gate, pauses
        x = []
        for on, sec in parts:
            x += [(9000 if (i // 2) % 2 else -9000) if on else 0 for i in range(round(sec * sr))]
        return pace_gate(pauses(x, sr), len(x) / sr, beat)

    def test_tight_cut_passes(self):
        self.assertTrue(self.gate([(1, 3), (0, 0.2), (1, 4), (0, 0.15), (1, 3), (0, 0.3)])[0])

    def test_long_pause_fails(self):
        ok, why = self.gate([(1, 4), (0, 0.8), (1, 8), (0, 0.3)])
        self.assertFalse(ok)
        self.assertIn("4.0s for 0.8", why)

    def test_silent_end_fails(self):
        self.assertFalse(self.gate([(1, 14), (0, 1.1)])[0])

    def test_many_short_pauses_fail(self):
        self.assertFalse(self.gate([(1, 1), (0, 0.25)] * 8 + [(1, 1)])[0])

    def test_one_planned_beat_only(self):
        self.assertTrue(self.gate([(1, 6), (0, 0.4), (1, 6)], beat=0.4)[0])
        self.assertFalse(self.gate([(1, 6), (0, 0.4), (1, 6), (0, 0.4), (1, 6)], beat=0.4)[0])


class Render(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from check_render import run
        cls.check = staticmethod(run)
        cls.d = tempfile.mkdtemp()
        # source: 1080x1920, tone bursts 0-1 s and 1.5-3 s with silence between
        cls.src = os.path.join(cls.d, "src.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=1080x1920:d=3:r=30",
                        "-f", "lavfi", "-i", "sine=f=440:d=3", "-filter_complex",
                        "[0:v]setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709[v];"
                        "[1:a]volume='if(between(t,1,1.5),0,1)':eval=frame,loudnorm=I=-14[a]", "-map", "[v]", "-map", "[a]",
                        "-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p",
                        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                        "-c:a", "aac", "-shortest", cls.src], check=True)

    def by_name(self, res):
        return {n: ok for n, ok, _ in res}

    def test_spec_and_dips(self):
        c = os.path.join(self.d, "good.json")
        json.dump({"src": self.src, "segments": [[0, 1.25], [1.25, 3]]}, open(c, "w"))
        res = self.check(self.src, c)
        r = self.by_name(res)
        detail = {n: d for n, _, d in res}
        for k in ("size 1080x1920", "h264 High", "bt709", "cuts at audio dips"):
            self.assertTrue(r[k], f"{k}: {detail[k]}")
        # ablation 4 Dec: notes misstated length and cut counts; the check reports both exactly
        detail = {n: d for n, _, d in res}
        self.assertEqual(detail["duration (quote this, not an estimate)"], "3.00 s")
        self.assertIn("1 joins", detail["cuts at audio dips"])

    def test_cut_mid_tone_fails(self):
        c = os.path.join(self.d, "bad.json")
        json.dump({"src": self.src, "segments": [[0, 0.5], [2.2, 3]]}, open(c, "w"))
        self.assertFalse(self.by_name(self.check(self.src, c))["cuts at audio dips"])

    def test_clipped_word(self):
        w = os.path.join(self.d, "w.json")
        json.dump([{"w": "ok", "s": 0, "e": 0.2}, {"w": "cl", "s": 1, "e": 1.03}], open(w, "w"))
        self.assertFalse(self.by_name(self.check(self.src, None, w))["no clipped words (<60 ms)"])


if __name__ == "__main__":
    unittest.main()
