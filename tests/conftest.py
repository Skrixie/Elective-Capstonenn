from pathlib import Path

import pytest

from app.config import settings
from app.ratelimit import limiter

# The tests use their own fixed copy of the 20 baseline SOPs, so an SOP an admin adds to the real kb/ folder
# (such as KB-021) never changes a test result.
TEST_KB = Path(__file__).resolve().parent / "fixtures" / "kb"


@pytest.fixture(autouse=True)
def test_kb_folder(monkeypatch):
    monkeypatch.setattr(settings, "kb_dir", str(TEST_KB))
    yield


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    """The rate limiter keeps its counters in memory. Start every test with empty counters."""
    limiter.reset()
    yield
    limiter.reset()
