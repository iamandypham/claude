"""Property tests (Hypothesis). tools/check.sh and CI use the fixed-seed "ci" profile so a run is repeatable;
run `python3 -m unittest discover -s tests` without HYPOTHESIS_PROFILE to explore with fresh random inputs.
50 inputs a test: with the code broken 600 ways, the old 100-400 caught one more (25 Dec 2026), and that test keeps
its 200. Set a number on a test only if it needs one."""
import os

from hypothesis import HealthCheck, settings

settings.register_profile("ci", max_examples=50, derandomize=True, deadline=None, suppress_health_check=[HealthCheck.too_slow])
settings.register_profile("dev", max_examples=50, deadline=None)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "dev"))
