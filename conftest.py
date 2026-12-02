import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True)
def clear_cache():
    """The cache is the dev Redis: rate counters and login failures must not leak across tests."""
    cache.clear()
    yield
    cache.clear()
