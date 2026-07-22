from __future__ import annotations

from unittest.mock import Mock

from sqlalchemy.exc import OperationalError

from app.tools import initialize


def test_connect_with_retry_recovers_from_transient_database_failure(monkeypatch) -> None:
    connection = object()
    connect = Mock(
        side_effect=[
            OperationalError("connect", {}, OSError("database unavailable")),
            connection,
        ]
    )
    sleep = Mock()
    monkeypatch.setattr(initialize.engine, "connect", connect)
    monkeypatch.setattr(initialize.time, "sleep", sleep)

    assert initialize._connect_with_retry() is connection
    assert connect.call_count == 2
    sleep.assert_called_once_with(initialize.DB_CONNECT_DELAY_SECONDS)
