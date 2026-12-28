import pytest


@pytest.fixture(autouse=True)
def isolated_cache(tmp_path, monkeypatch):
    """Never touch the real ~/.cache from tests."""
    monkeypatch.setenv("HEDIN_CACHE_DIR", str(tmp_path / "cache"))
    return tmp_path / "cache"
