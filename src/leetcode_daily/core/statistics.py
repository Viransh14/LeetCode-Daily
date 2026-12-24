"""Honest statistics calculation derived from verified calendar-day records."""

from __future__ import annotations

from datetime import date, timedelta

from leetcode_daily.core.models import (
    DailyRecord,
    DailyStatus,
    DashboardStats,
    HeatmapCell,
)


def compute_statistics(
    records: list[DailyRecord],
    *,
    today: date,
    total_verified_submissions: int,
    total_manual_submissions: int = 0,
    heatmap_days: int = 84,
) -> DashboardStats:
    """Compute streaks, counts, monthly rate, and calendar heatmap honestly."""
    by_date: dict[date, DailyRecord] = {r.ist_date: r for r in records}
    completed_dates = sorted(
        d for d, r in by_date.items() if r.status == DailyStatus.COMPLETED
    )

    completed_days = len(completed_dates)
    missed_days = sum(1 for r in by_date.values() if r.status == DailyStatus.MISSED)
    unavailable_days = sum(1 for r in by_date.values() if r.status == DailyStatus.UNAVAILABLE)

    # Longest streak over contiguous completed calendar days
    longest_streak = 0
    running = 0
    prev: date | None = None
    for d in completed_dates:
        if prev is not None and (d - prev) == timedelta(days=1):
            running += 1
        else:
            running = 1
        if running > longest_streak:
            longest_streak = running
        prev = d

    # Current streak: start from today if completed, or yesterday if pending
    today_rec = by_date.get(today)
    if today_rec is not None and today_rec.status == DailyStatus.COMPLETED:
        cursor = today
    elif today_rec is None or today_rec.status == DailyStatus.PENDING:
        cursor = today - timedelta(days=1)
    else:
        cursor = None

    current_streak = 0
    while cursor is not None:
        rec = by_date.get(cursor)
        if rec is not None and rec.status == DailyStatus.COMPLETED:
            current_streak += 1
            cursor -= timedelta(days=1)
        else:
            break

    # Monthly completion rate for today's month across known outcomes (completed + missed)
    month_completed = sum(
        1
        for d, r in by_date.items()
        if d.year == today.year
        and d.month == today.month
        and r.status == DailyStatus.COMPLETED
    )
    month_missed = sum(
        1
        for d, r in by_date.items()
        if d.year == today.year
        and d.month == today.month
        and r.status == DailyStatus.MISSED
    )
    known_month_days = month_completed + month_missed
    monthly_rate = (month_completed / known_month_days) if known_month_days > 0 else 0.0

    # Heatmap cells for the last heatmap_days ending today
    first_recorded = min(by_date.keys()) if by_date else None
    start = today - timedelta(days=max(1, heatmap_days) - 1)
    heatmap: list[HeatmapCell] = []
    for offset in range(max(1, heatmap_days)):
        d = start + timedelta(days=offset)
        rec = by_date.get(d)
        if rec is not None:
            heatmap.append(
                HeatmapCell(
                    ist_date=d,
                    status=rec.status,
                    completed_count=rec.completed_count,
                    in_history_window=True,
                )
            )
        else:
            in_window = first_recorded is not None and d >= first_recorded
            heatmap.append(
                HeatmapCell(
                    ist_date=d,
                    status=DailyStatus.UNAVAILABLE if in_window else DailyStatus.PENDING,
                    completed_count=0,
                    in_history_window=in_window,
                )
            )

    has_gap = any(
        cell.in_history_window and cell.status in {DailyStatus.UNAVAILABLE}
        for cell in heatmap
    )
    has_incomplete_history = (
        first_recorded is None
        or first_recorded > start
        or unavailable_days > 0
        or has_gap
    )

    return DashboardStats(
        current_streak=current_streak,
        longest_streak=longest_streak,
        completed_days=completed_days,
        missed_days=missed_days,
        unavailable_days=unavailable_days,
        monthly_completion_rate=monthly_rate,
        total_verified_submissions=total_verified_submissions,
        total_manual_submissions=total_manual_submissions,
        has_incomplete_history=has_incomplete_history,
        heatmap=heatmap,
    )
