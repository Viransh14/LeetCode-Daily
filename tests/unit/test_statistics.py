"""Unit tests for streak, monthly rate, and heatmap statistics."""

from __future__ import annotations

from datetime import date

from leetcode_daily.core.models import DailyRecord, DailyStatus
from leetcode_daily.core.statistics import compute_statistics


def _rec(d: date, status: DailyStatus, count: int | None = None) -> DailyRecord:
    if count is None:
        count = 1 if status == DailyStatus.COMPLETED else 0
    return DailyRecord(ist_date=d, target_count=1, completed_count=count, status=status)


def test_streaks_and_counts_separate_unavailable_from_missed():
    today = date(2026, 12, 24)
    records = [
        _rec(date(2026, 12, 18), DailyStatus.COMPLETED),
        _rec(date(2026, 12, 19), DailyStatus.COMPLETED),
        _rec(date(2026, 12, 20), DailyStatus.MISSED),
        _rec(date(2026, 12, 21), DailyStatus.UNAVAILABLE),
        _rec(date(2026, 12, 22), DailyStatus.COMPLETED),
        _rec(date(2026, 12, 23), DailyStatus.COMPLETED),
        _rec(date(2026, 12, 24), DailyStatus.COMPLETED),
    ]
    stats = compute_statistics(records, today=today, total_verified_submissions=7, heatmap_days=14)
    assert stats.current_streak == 3
    assert stats.longest_streak == 3
    assert stats.completed_days == 5
    assert stats.missed_days == 1
    assert stats.unavailable_days == 1
    assert stats.total_verified_submissions == 7
    # 5 completed out of 6 known (completed + missed) days in Dec 2026
    assert abs(stats.monthly_completion_rate - (5 / 6)) < 1e-6
    assert len(stats.heatmap) == 14


def test_pending_today_preserves_streak_from_yesterday():
    today = date(2026, 12, 24)
    records = [
        _rec(date(2026, 12, 22), DailyStatus.COMPLETED),
        _rec(date(2026, 12, 23), DailyStatus.COMPLETED),
        _rec(date(2026, 12, 24), DailyStatus.PENDING),
    ]
    stats = compute_statistics(records, today=today, total_verified_submissions=2)
    assert stats.current_streak == 2
    assert stats.longest_streak == 2
    assert stats.missed_days == 0


def test_empty_history_returns_zero_honest_stats():
    stats = compute_statistics([], today=date(2026, 12, 24), total_verified_submissions=0)
    assert stats.current_streak == 0
    assert stats.longest_streak == 0
    assert stats.completed_days == 0
    assert stats.missed_days == 0
    assert stats.unavailable_days == 0
    assert stats.monthly_completion_rate == 0.0
    assert stats.has_incomplete_history is True


def test_gap_day_within_window_sets_incomplete_history_flag():
    records = [
        _rec(date(2026, 12, 22), DailyStatus.COMPLETED),
        _rec(date(2026, 12, 24), DailyStatus.COMPLETED),
    ]
    stats = compute_statistics(
        records,
        today=date(2026, 12, 24),
        total_verified_submissions=2,
        heatmap_days=3,
    )
    assert stats.has_incomplete_history is True
