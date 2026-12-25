"""Property tests (Hypothesis). tools/check.sh and CI use the fixed-seed "ci" profile so a run is repeatable;
run `python3 -m unittest discover -s tests` without HYPOTHESIS_PROFILE to explore with fresh random inputs."""
import os

from hypothesis import HealthCheck, settings

settings.register_profile("ci", derandomize=True, deadline=None, suppress_health_check=[HealthCheck.too_slow])
settings.register_profile("dev", deadline=None)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "dev"))
