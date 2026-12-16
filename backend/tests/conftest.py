import pytest

from backend.app import main  # noqa: F401  load local configuration before isolation


@pytest.fixture(autouse=True)
def no_live_groq(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
