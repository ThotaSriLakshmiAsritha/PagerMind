import pytest

from backend.app import main  # noqa: F401  load local configuration before isolation


@pytest.fixture(autouse=True)
def no_live_groq(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)


@pytest.fixture(autouse=True)
def reset_groq_state():
    from backend.app import groq_adapter

    groq_adapter.BREAKER.reset()
    groq_adapter._CACHE.clear()
    yield
    groq_adapter.BREAKER.reset()
    groq_adapter._CACHE.clear()


class FakeMemory:
    """In-process stand-in for a fresh Hindsight bank (no similarity scores,
    so matching uses the offline keyword rule)."""

    def __init__(self, bank_id="fake", fail=False):
        self.bank = bank_id
        self.store = []
        self.fail = fail

    async def configure_bank(self):
        return True

    async def retain(self, record):
        from backend.app.hindsight_adapter import MemoryErrorResponse

        if self.fail:
            raise MemoryErrorResponse("Offline")
        self.store = [r for r in self.store if r.incident_id != record.incident_id] + [record]

    async def recall(self, query):
        return list(self.store)

    async def delete_bank(self):
        self.store = []

    async def close(self):
        pass


@pytest.fixture(autouse=True)
def fake_eval_banks(monkeypatch):
    from backend.app import evaluation

    monkeypatch.setattr(evaluation, "Memory", FakeMemory)


@pytest.fixture(autouse=True)
def reset_endpoint_caches():
    main.health_status.invalidate()
    main.mental_models_status.invalidate()
    yield
