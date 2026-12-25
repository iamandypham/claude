"""Property tests (Hypothesis). tools/check.sh and CI use the fixed-seed "ci" profile so a run is repeatable;
run `python3 -m unittest discover -s tests` without HYPOTHESIS_PROFILE to explore with fresh random inputs."""
import os
import sys

from hypothesis import HealthCheck, settings

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for path in ("kit/project-rules/hooks", ".claude/hooks", ".claude/skills/claude-editor/scripts", ".claude/skills/house-rules/scripts", "tests"):
    sys.path.insert(0, os.path.join(ROOT, path))

settings.register_profile("ci", derandomize=True, deadline=None, suppress_health_check=[HealthCheck.too_slow])
settings.register_profile("dev", deadline=None)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "dev"))
