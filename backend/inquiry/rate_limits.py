"""Server-side visitation inquiry limits."""

DAILY_LIMIT = 5
ANNUAL_LIMIT = 10


class InquiryLimitExceeded(Exception):
    """Client inquiry limit exceeded."""


def check_inquiry_limits(db, inquiry_id):
    row = db.execute("""
        SELECT
            COUNT(CASE
                WHEN submitted_at > datetime('now', '-1 day')
                THEN 1
            END) AS daily_count,
            COUNT(*) AS annual_count
        FROM inquiry_submissions
        WHERE inquiry_id = ?
          AND submitted_at > datetime('now', '-365 days')
    """, (inquiry_id,)).fetchone()

    if row["annual_count"] >= ANNUAL_LIMIT:
        raise InquiryLimitExceeded(
            "Annual inquiry limit of 10 reached."
        )

    if row["daily_count"] >= DAILY_LIMIT:
        raise InquiryLimitExceeded(
            "Daily inquiry limit of 5 reached."
        )
