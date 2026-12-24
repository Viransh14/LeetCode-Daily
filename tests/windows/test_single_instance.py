"""Windows single-instance guard test using QLocalServer named pipe."""

from __future__ import annotations

import uuid

from leetcode_daily.windows.single_instance import SingleInstanceGuard


def test_single_instance_blocks_second_instance(qtbot):
    key = f"LeetCodeDaily_UnitTest_{uuid.uuid4().hex}"
    first = SingleInstanceGuard(key)
    second = SingleInstanceGuard(key)
    assert first.acquire() is True
    try:
        assert second.acquire() is False
    finally:
        second.release()
        first.release()
