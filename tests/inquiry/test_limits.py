"""Test visitation inquiry limits."""

import tempfile
import unittest

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from backend.inquiry.database import initialize, connect
from backend.inquiry.forms import save_inquiry
from backend.inquiry.submissions import create_submission
from backend.inquiry.rate_limits import InquiryLimitExceeded


class InquiryLimitTests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.database = Path(temp.name) / "inquiry.db"
        initialize(self.database)

        self.email = "client@example.com"

        save_inquiry(
            self.email,
            {"requester_name": "Test Client"},
            self.database,
        )

        mock = patch(
            "backend.inquiry.submissions.resolve_recipient",
            side_effect=lambda supervisor_id: {
                "registration_id": -supervisor_id,
                "account_email": (
                    f"supervisor{-supervisor_id}@example.com"
                ),
            },
        )
        mock.start()
        self.addCleanup(mock.stop)

    def submit(self, supervisor_id):
        return create_submission(
            self.email,
            supervisor_id,
            True,
            self.database,
        )

    def count(self):
        with closing(connect(self.database)) as db:
            return db.execute(
                "SELECT COUNT(*) FROM inquiry_submissions"
            ).fetchone()[0]

    def test_daily_limit(self):
        for number in range(1, 6):
            self.submit(-number)

        with self.assertRaises(InquiryLimitExceeded):
            self.submit(-6)

        self.assertEqual(self.count(), 5)

    def test_annual_limit(self):
        for number in range(1, 6):
            self.submit(-number)

        with closing(connect(self.database)) as db, db:
            db.execute("""
                UPDATE inquiry_submissions
                SET submitted_at = datetime('now', '-2 days')
            """)

        for number in range(6, 11):
            self.submit(-number)

        with self.assertRaises(InquiryLimitExceeded):
            self.submit(-11)

        self.assertEqual(self.count(), 10)

    def test_annual_limit_expires(self):
        for number in range(1, 6):
            self.submit(-number)

        with closing(connect(self.database)) as db, db:
            db.execute("""
                UPDATE inquiry_submissions
                SET submitted_at = datetime('now', '-366 days')
            """)

        self.submit(-6)
        self.assertEqual(self.count(), 6)

    def test_duplicate_submission(self):
        first = self.submit(-1)
        second = self.submit(-1)

        self.assertEqual(first, second)
        self.assertEqual(self.count(), 1)

    def test_duplicate_at_daily_limit(self):
        for number in range(1, 6):
            self.submit(-number)

        self.submit(-1)
        self.assertEqual(self.count(), 5)

    def test_concurrent_duplicates(self):
        with ThreadPoolExecutor(max_workers=5) as pool:
            results = list(pool.map(self.submit, [-1] * 5))

        self.assertEqual(len(set(results)), 1)
        self.assertEqual(self.count(), 1)

    def test_concurrent_daily_limit(self):
        def attempt(number):
            try:
                self.submit(-number)
                return True
            except InquiryLimitExceeded:
                return False

        with ThreadPoolExecutor(max_workers=10) as pool:
            results = list(pool.map(attempt, range(1, 11)))

        self.assertEqual(sum(results), 5)
        self.assertEqual(self.count(), 5)


if __name__ == "__main__":
    unittest.main()
