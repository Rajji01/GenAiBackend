"""EvalOps — the eval platform that gates releases.

Core promise: production failures become eval cases, judges are calibrated
before they grade, and releases are blocked by evidence (fail-closed gate).
Phase 1 = the engine: datasets, code-graded scorers, runs, gate, CLI.
"""

from evalops.metrics import SCORERS, Score

__all__ = ["SCORERS", "Score"]
__version__ = "0.1.0"
