"""Calculate client inquiry allowances."""

from contextlib import closing

from backend.inquiry.database import DATABASE_PATH, connect
from backend.inquiry.rate_limits import DAILY_LIMIT, ANNUAL_LIMIT


def get_allowance(email, database_path=DATABASE_PATH):
    with closing(connect(database_path)) as db:
        row = db.execute("""
            SELECT
                COUNT(*) AS total,
                COUNT(CASE
                    WHEN s.submitted_at > datetime('now', '-1 day')
                    THEN 1
                END) AS daily_used,
                COUNT(CASE
                    WHEN s.submitted_at > datetime('now', '-365 days')
                    THEN 1
                END) AS annual_used,
                MIN(CASE
                    WHEN s.submitted_at > datetime('now', '-1 day')
                    THEN datetime(s.submitted_at, '+1 day')
                END) AS daily_reset,
                MIN(CASE
                    WHEN s.submitted_at > datetime('now', '-365 days')
                    THEN datetime(s.submitted_at, '+365 days')
                END) AS annual_reset
            FROM inquiry_submissions s
            JOIN visitation_inquiries i
                ON i.inquiry_id = s.inquiry_id
            JOIN clients c ON c.client_id = i.client_id
            WHERE c.email = ?
        """, (email.strip().lower(),)).fetchone()

    daily_remaining = max(0, DAILY_LIMIT - row["daily_used"])
    annual_remaining = max(0, ANNUAL_LIMIT - row["annual_used"])

    def utc(value):
        return value.replace(" ", "T") + "Z" if value else None

    resets = []

    if daily_remaining == 0:
        resets.append(utc(row["daily_reset"]))

    if annual_remaining == 0:
        resets.append(utc(row["annual_reset"]))

    return {
        "total_submissions": row["total"],
        "daily_limit": DAILY_LIMIT,
        "daily_used": row["daily_used"],
        "daily_remaining": daily_remaining,
        "annual_limit": ANNUAL_LIMIT,
        "annual_used": row["annual_used"],
        "annual_remaining": annual_remaining,
        "remaining": min(daily_remaining, annual_remaining),
        "next_available_at": max(resets) if resets else None,
    }
