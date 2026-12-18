import pytest

@pytest.fixture(autouse=True)
def isolated_runtime(monkeypatch):
    """Unit tests never inherit the operator's runtime database configuration."""
    monkeypatch.setenv('P05_STORE','sqlite')
    monkeypatch.setenv('P05_RETRIEVAL_BACKEND','memory')
    monkeypatch.setenv('P05_REASONING_PROVIDER','mock')
    monkeypatch.delenv('P05_ALLOW_LOCAL_LLM',raising=False)
