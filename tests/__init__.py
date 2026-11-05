"""The tests: unit/ needs nothing but the repository, integration/ a
PostgreSQL started with docker, smoke/ a stack running on this machine;
fixtures/ holds the DMP documents they read."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
