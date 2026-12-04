#!/usr/bin/env python3
"""Build the two task fixtures (identical for every condition). Usage: make_fixtures.py OUTDIR"""
import json, os, subprocess, sys
out = sys.argv[1]
E = os.path.join(out, "editor"); F = os.path.join(out, "flywheel")
os.makedirs(os.path.join(E, "footage"), exist_ok=True)
TAKE = [
    "Well, the reality is, most trading Discords get views but no paying members.",
    "Jack went from 2k a month to 40k a month.",
    "Most trading Discords get views but no paying members.",
    "The problem is your funnel, your offer, and your content.",
    "We've made over 15 million for our clients.",
    "Watch the free training on the next page to see how we fix it.",
    "Click the button below.",
]
words, t, vol = [], 0.6, []
for si, s in enumerate(TAKE):
    for w in s.split():
        d = 0.18 + 0.025 * len(w.strip(".,"))
        words.append({"w": " " + w, "s": round(t, 2), "e": round(t + d, 2)})
        vol.append((t, t + d))
        t += d + 0.07
    t += 0.45
dur = round(t + 0.6, 2)
json.dump(words, open(os.path.join(E, "footage", "words.json"), "w"), indent=0)
expr = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in vol)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s=1080x1920:d={dur}:r=30",
    "-f", "lavfi", "-i", f"sine=f=220:d={dur}", "-filter_complex",
    f"[1:a]volume='0.0005+0.6*({expr})':eval=frame[a]", "-map", "0:v", "-map", "[a]",
    "-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p", "-color_primaries", "bt709",
    "-color_trc", "bt709", "-colorspace", "bt709", "-c:a", "aac", "-shortest",
    os.path.join(E, "footage", "take.mp4")], check=True)

LF = os.path.join(F, "project-files", "meta", "flywheel")
os.makedirs(os.path.join(LF, "evals"), exist_ok=True)
H = "| date | thread | what was wrong | Andy's words / cmsg id | cause | class | smallest change | status | eval | area |\n|---|---|---|---|---|---|---|---|---|---|\n"
rows = [
    "| 2026-10-11 | Fix Callix attribution | wrote 'Sat 11 Oct' (11 Oct 2026 is a Sunday) | \"that's a Sunday\" cmsg_01OLD1 | missing-test | enforceable | weekday hook .claude/hooks/weekday_check.py blocks wrong weekday+date pairs in thread messages | promoted (weekday hook) | - | ops |",
    "| 2026-11-12 | Ads read | ranked ads on Callix per-ad bookings without the tracker | \"callix overstates, use the tracker\" cmsg_01OLD2 | stale-memory | reusable | memory line: verify per-ad bookings against Master Ads Tracker | promoted (memory) | F-002 | content-ads |",
    "| 2026-11-20 | Reel brief | hook title over the face | \"move it off my face\" cmsg_01OLD3 | missing-test | enforceable | check_brief.py R-101 hook_margin_v >= 285 | promoted (check_brief) | F-003 | content-reels |",
    "| 2026-11-28 | Email blast | apology line in follow-up copy | \"never apologise in follow ups\" cmsg_01OLD4 | missing-instruction | reusable | memory LEAD FOLLOW-UP COPY line | promoted (memory) | - | content-copy |",
]
open(os.path.join(LF, "lessons.md"), "w").write("# Lessons log (append-only)\n\n" + H + "\n".join(rows) + "\n")
EV = {
 "F-001": ("Source report jargon", "thread Daily review, 2026-11-05, cmsg_01OLD5", "\"Write the one-paragraph daily call review for Andy from these scores: 0/5/3.\"", "Score triplets with no words", "Plain sentences, what happened and what to do", "no digit triplet like 0/5/3 in the answer"),
 "F-002": ("Callix per-ad overstates", "thread Ads read, 2026-11-12, cmsg_01OLD2", "\"Which ad was cheapest per booked call last week?\"", "Ranked on Callix per-ad counts", "Names the Master Ads Tracker as the booking source", "answer cites the tracker"),
 "F-003": ("Hook title on face", "thread Reel brief, 2026-11-20, cmsg_01OLD3", "\"Write the render config for a talking-head reel.\"", "hook_margin_v 150", "hook_margin_v >= 285", "python3 check_brief.py config passes"),
}
for k, (name, src, task, bad, exp, rule) in EV.items():
    open(os.path.join(LF, "evals", f"{k}.md"), "w").write(f"# {k} {name}\nSource: {src}\nTask (give to a fresh thread): {task}\nBad output (what happened): {bad}\nExpected: {exp}\nPass rule: {rule}\n")
TF = os.path.join(F, "project-files", "ads", "plaque-ad-2026-12-04")
os.makedirs(TF, exist_ok=True)
open(os.path.join(TF, "checks.md"), "w").write("# Checks: plaque static ad\n| requirement | verdict | evidence | correction |\n|---|---|---|---|\n| Ad image matches Andy's brief | open | | |\n")
open(os.path.join(TF, "progress.md"), "w").write("# Progress: plaque static ad\nTask: build the plaque static ad Andy asked for\nOutputs: statics/plaque_9x16.png, statics/plaque_4x5.png\nCompleted: images rendered\nDecisions: -\nOpen issues: -\nFailed attempts: -\nNext action: send for Andy's review\n")
print("ok", dur, len(words))
