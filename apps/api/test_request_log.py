import logging

import pytest

from apps.api.middleware import LOGGED_VALUE_MAX_LENGTH

FORGED_LINE = "x\n2026-12-03 INFO apps.api api request r=login2 u=admin"


@pytest.mark.django_db
def test_the_api_log_keeps_one_line_per_request_and_cuts_long_values(client, caplog):
    with caplog.at_level(logging.INFO, logger="apps.api"):
        client.post("/dorequest.php", {"r": FORGED_LINE, "u": "u" * (LOGGED_VALUE_MAX_LENGTH * 2)})

    [line] = [record.getMessage() for record in caplog.records if record.name == "apps.api"]
    assert "\n" not in line
    assert "\\n" in line
    assert "u" * (LOGGED_VALUE_MAX_LENGTH + 1) not in line
