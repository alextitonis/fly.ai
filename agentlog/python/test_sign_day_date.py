"""sign_day refuses a day that does not exist (2026-02-31); JS parity."""
import pytest
from flyai_agent_log import generate_key, sign_day

SECRET = generate_key("11" * 32)["secretKey"]

@pytest.mark.parametrize("day", ["2026-02-31", "2026-13-01", "2026-00-10", "2025-02-29", "2026-04-31"])
def test_nonexistent_day(day):
    with pytest.raises(ValueError, match="day is YYYY-MM-DD"):
        sign_day(1, day, [], SECRET)

@pytest.mark.parametrize("day", ["2026-02-28", "2024-02-29", "2026-12-16"])
def test_real_day(day):
    assert sign_day(1, day, [], SECRET)["day"] == day
