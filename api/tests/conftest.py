from collections.abc import Generator

import pytest

from app.services.rate_limit import limiter


@pytest.fixture(autouse=True)
def reset_rate_limiter_between_tests() -> Generator[None, None, None]:
    limiter.reset()
    yield
    limiter.reset()
