import unittest

from backend.verification.automatic_extraction import (
    find_exact_extracted_match,
)


class AutomaticExtractionTests(unittest.TestCase):

    def setUp(self):
        self.profile = {
            "first_name": "Example",
            "last_name": "Supervisor",
            "account_email": "example@example.invalid",
            "phone": "9255550100",
            "county": "Contra Costa",
            "state_code": "CA",
        }

        self.result = {
            "directory_validated": True,
            "county": "Contra Costa",
            "state_code": "CA",
            "normalized_records": [{
                "name": "Example Supervisor",
                "contact": {
                    "phones": ["9255550100"],
                    "emails": ["example@example.invalid"],
                },
            }],
        }

    def test_exact_match(self):
        self.assertIsNotNone(
            find_exact_extracted_match(self.result, self.profile)
        )

    def test_unvalidated_directory(self):
        self.result["directory_validated"] = False
        self.assertIsNone(
            find_exact_extracted_match(self.result, self.profile)
        )

    def test_mismatched_fields(self):
        for field in self.profile:
            with self.subTest(field=field):
                profile = {**self.profile, field: "different"}
                self.assertIsNone(
                    find_exact_extracted_match(self.result, profile)
                )

    def test_missing_fields(self):
        for field in self.profile:
            with self.subTest(field=field):
                profile = {**self.profile, field: ""}
                self.assertIsNone(
                    find_exact_extracted_match(self.result, profile)
                )


if __name__ == "__main__":
    unittest.main()
