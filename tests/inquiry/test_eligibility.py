import unittest
from unittest.mock import patch

from backend.inquiry.submissions import resolve_recipient


class InquiryEligibilityTests(unittest.TestCase):

    @patch("backend.inquiry.submissions.read_registrations")
    def test_credentialed_supervisor(self, registrations):
        registrations.return_value = [
            {"registration_id": 1, "credentialed": True}
        ]
        self.assertEqual(
            resolve_recipient(-1)["registration_id"], 1
        )

    @patch("backend.inquiry.submissions.read_registrations")
    def test_noncredentialed_supervisor(self, registrations):
        registrations.return_value = [
            {"registration_id": 1, "credentialed": False}
        ]
        with self.assertRaises(ValueError):
            resolve_recipient(-1)

    @patch("backend.inquiry.submissions.read_registrations")
    def test_unpublished_supervisor(self, registrations):
        registrations.return_value = []
        with self.assertRaises(ValueError):
            resolve_recipient(-1)

    def test_unregistered_supervisor(self):
        with self.assertRaises(ValueError):
            resolve_recipient(1)


if __name__ == "__main__":
    unittest.main()
