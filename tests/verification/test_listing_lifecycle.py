from backend.registration.database import connect
from contextlib import closing
"""Integration tests for publication and credential lifecycle."""

import unittest

from unittest.mock import patch
from fastapi.testclient import TestClient

from backend.main import app
from backend.legal.agreements import (
    accept_agreement,
    current_agreement,
)
from backend.publication.rebuild import rebuild_directory
from backend.registration.status import change_status
from backend.registration.contact_visibility import save_contact_visibility

import test_application_approval as fixtures


SEARCHES = (
    {},
    {"state_code": "CA"},
    {"state_code": "CA", "county": "Contra Costa"},
    {"county_geoid": "06013"},
    {
        "state_code": "CA",
        "zip_code": "94506",
        "radius_miles": 25,
    },
)


class ListingLifecycleTests(unittest.TestCase):

    def setUp(self):
        self.fixture = fixtures.ApplicationApprovalTests()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()

        from backend.administration.database import (
            initialize as initialize_admin,
            connect as connect_admin,
        )

        self.admin_path = self.fixture.root / "admin.db"
        initialize_admin(self.admin_path)

        admin_patch = patch(
            "backend.legal.rendering.connect",
            side_effect=lambda: connect_admin(self.admin_path),
        )
        admin_patch.start()
        self.addCleanup(admin_patch.stop)


        self.directory = self.fixture.root / "directory.db"

        self.fixture.execute("""
            UPDATE registrations
            SET email_verified_at = CURRENT_TIMESTAMP,
                email = ?,
                phone_visibility = 'public',
                email_visibility = 'public',
                status = 'active'
        """, (fixtures.EMAIL,))

        patches = {
            "backend.database.supervisors.DATABASE":
                self.directory,
            "backend.database.supervisors.REGISTRATION_DATABASE":
                self.fixture.path,
        }

        for target, value in patches.items():
            mock = patch(target, value)
            mock.start()
            self.addCleanup(mock.stop)

        self.client = TestClient(
            app,
            base_url="https://directory.example.com",
        )
        self.addCleanup(self.client.close)

    def accept(self):
        with closing(connect(self.fixture.path)) as db:
            agreement = current_agreement(db)

        accept_agreement(
            fixtures.EMAIL,
            {
                "version": agreement["version"],
                "sha256": agreement["sha256"],
                "agreement_accepted": True,
                "publication_consent": True,
            },
            database_path=self.fixture.path,
        )

    def rebuild(self):
        return rebuild_directory(
            source_path=self.fixture.root / "registry.db",
            destination_path=self.directory,
            registration_path=self.fixture.path,
        )

    def search(self, parameters):
        response = self.client.get(
            "/api/supervisors",
            params=parameters,
        )

        self.assertEqual(
            response.status_code, 200, response.text
        )

        return response.json()["supervisors"]

    def assert_listing(self, credentialed, phone="", email=""):
        for parameters in SEARCHES:
            with self.subTest(parameters=parameters):
                rows = self.search(parameters)

                self.assertEqual(len(rows), 1)
                self.assertIs(
                    rows[0]["credentialed"], credentialed
                )
                self.assertEqual(rows[0]["phone"], phone)
                self.assertEqual(rows[0]["email"], email)

    def assert_unlisted(self):
        for parameters in SEARCHES:
            with self.subTest(parameters=parameters):
                self.assertEqual(self.search(parameters), [])

    def test_unapproved_contact_publication_rejected(self):
        self.accept()
        self.assertEqual(self.rebuild(), 1)

        with self.assertRaises(ValueError):
            change_status(
                fixtures.EMAIL,
                "publish_with_contact",
                self.fixture.path,
            )

        self.assert_listing(False)

    def test_agreement_required(self):
        self.assertEqual(self.rebuild(), 0)
        self.assert_unlisted()

        self.accept()

        self.assertEqual(self.rebuild(), 1)
        self.assert_listing(False)

    def test_business_identity_transition(self):
        from backend.legal.agreements import get_agreement
        from backend.settings.business import (
            get_settings,
            save_settings,
        )

        self.accept()
        original = get_agreement(
            fixtures.EMAIL, self.fixture.path
        )

        self.assertTrue(original["accepted"])
        self.assertEqual(self.rebuild(), 1)

        with closing(connect(self.admin_path)) as db, db:
            settings = get_settings(db)
            settings["contact_email"] = "new-contact@example.com"
            save_settings(db, settings)

        unchanged = get_agreement(
            fixtures.EMAIL, self.fixture.path
        )

        self.assertTrue(unchanged["accepted"])
        self.assertEqual(original["sha256"], unchanged["sha256"])
        self.assertEqual(original["history"], unchanged["history"])

        with closing(connect(self.admin_path)) as db, db:
            settings = get_settings(db)
            settings.update({
                "business_name": "Zyxe LLC",
                "legal_operator": "Zyxe LLC",
                "business_structure": "LLC",
            })
            save_settings(db, settings)

        revised = get_agreement(
            fixtures.EMAIL, self.fixture.path
        )

        self.assertFalse(revised["accepted"])
        self.assertNotEqual(original["sha256"], revised["sha256"])
        self.assertEqual(original["history"], revised["history"])

        # Outdated agreements must suppress listings immediately.
        self.assert_unlisted()

        self.assertEqual(self.rebuild(), 0)
        self.assert_unlisted()

        self.accept()

        renewed = get_agreement(
            fixtures.EMAIL, self.fixture.path
        )

        self.assertTrue(renewed["accepted"])
        self.assertEqual(len(renewed["history"]), 2)
        self.assertIn(
            original["history"][0],
            renewed["history"],
        )

        self.assertEqual(self.rebuild(), 1)
        self.assert_listing(False)

    def test_agreement_version_transition(self):
        from backend.legal.agreements import (
            get_agreement,
        )

        old_path = self.fixture.root / "old-agreement.md"
        new_path = self.fixture.root / "new-agreement.md"

        old_path.write_text("Original agreement")
        new_path.write_text("Revised agreement")

        target = "backend.legal.agreements.AGREEMENT_PATH"

        with patch(target, old_path):
            with closing(connect(self.fixture.path)) as db:
                old_agreement = current_agreement(db)
            self.accept()

            original = get_agreement(
                fixtures.EMAIL, self.fixture.path
            )

            self.assertTrue(original["accepted"])
            self.assertEqual(self.rebuild(), 1)
            self.assert_listing(False)

        with patch(target, new_path):
            revised = get_agreement(
                fixtures.EMAIL, self.fixture.path
            )

            self.assertFalse(revised["accepted"])
            self.assertEqual(
                revised["history"], original["history"]
            )

            self.assertEqual(self.rebuild(), 0)
            self.assert_unlisted()

            with self.assertRaisesRegex(
                ValueError, "agreement has changed"
            ):
                accept_agreement(
                    fixtures.EMAIL,
                    {
                        "version": old_agreement["version"],
                        "sha256": old_agreement["sha256"],
                        "agreement_accepted": True,
                        "publication_consent": True,
                    },
                    database_path=self.fixture.path,
                )

            for agreement_accepted, publication_consent in (
                (False, True),
                (True, False),
            ):
                with self.assertRaises(ValueError):
                    accept_agreement(
                        fixtures.EMAIL,
                        {
                            "version": revised["version"],
                            "sha256": revised["sha256"],
                            "agreement_accepted": agreement_accepted,
                            "publication_consent": publication_consent,
                        },
                        database_path=self.fixture.path,
                    )

            self.accept()

            renewed = get_agreement(
                fixtures.EMAIL, self.fixture.path
            )

            self.assertTrue(renewed["accepted"])
            self.assertEqual(len(renewed["history"]), 2)
            self.assertIn(
                original["history"][0],
                renewed["history"],
            )

            self.assertEqual(self.rebuild(), 1)
            self.assert_listing(False)

    def test_unverified_to_approved_to_expired(self):
        self.accept()

        self.assertEqual(self.rebuild(), 1)
        self.assert_listing(False)

        self.fixture.ready()
        self.assert_listing(False)

        self.fixture.approve()

        # No directory rebuild after professional approval.
        self.assert_listing(True)

        change_status(
            fixtures.EMAIL,
            "publish_with_contact",
            self.fixture.path,
        )

        self.assert_listing(
            True,
            phone="9255550100",
            email=fixtures.EMAIL,
        )

        self.fixture.execute("""
            UPDATE provider_verifications
            SET expires_at = '2000-01-01 00:00:00'
        """)

        # No directory rebuild after expiration.
        self.assert_listing(False)

    def test_approved_privacy_preferences_respected(self):
        self.accept()
        self.fixture.ready()
        self.fixture.approve()

        self.assertEqual(self.rebuild(), 1)

        self.assert_listing(True)

        change_status(
            fixtures.EMAIL,
            "publish_with_contact",
            self.fixture.path,
        )

        self.assert_listing(
            True,
            phone="9255550100",
            email=fixtures.EMAIL,
        )

        self.fixture.execute("""
            UPDATE registrations
            SET phone_visibility = 'hidden',
                email_visibility = 'hidden'
        """)

        self.assert_listing(True)

    def test_independent_contact_visibility(self):
        self.accept()
        self.fixture.ready()
        self.fixture.approve()
        self.rebuild()

        save_contact_visibility(
            fixtures.EMAIL, "phone_visibility", "public",
            self.fixture.path,
        )

        self.assert_listing(True, phone="9255550100")

        save_contact_visibility(
            fixtures.EMAIL, "email_visibility", "public",
            self.fixture.path,
        )

        self.assert_listing(
            True, phone="9255550100", email=fixtures.EMAIL,
        )

        save_contact_visibility(
            fixtures.EMAIL, "phone_visibility", "hidden",
            self.fixture.path,
        )

        self.assert_listing(True, email=fixtures.EMAIL)

    def test_contact_visibility_requires_approval(self):
        self.accept()
        self.rebuild()

        with self.assertRaises(ValueError):
            save_contact_visibility(
                fixtures.EMAIL, "phone_visibility", "public",
                self.fixture.path,
            )

        self.assert_listing(False)

    def test_unpublish_resets_contact_visibility(self):
        from backend.registration.profiles import get_profile

        self.accept()
        self.fixture.ready()
        self.fixture.approve()
        self.rebuild()

        for field in ("phone_visibility", "email_visibility"):
            save_contact_visibility(
                fixtures.EMAIL, field, "public",
                self.fixture.path,
            )

        self.assert_listing(
            True, phone="9255550100", email=fixtures.EMAIL,
        )

        change_status(
            fixtures.EMAIL, "hide", self.fixture.path,
        )

        profile = get_profile(fixtures.EMAIL, self.fixture.path)

        self.assertEqual(profile["phone_visibility"], "hidden")
        self.assertEqual(profile["email_visibility"], "hidden")
        self.assertEqual(profile["contact_publication"], 0)
        self.assert_unlisted()

        change_status(
            fixtures.EMAIL, "publish", self.fixture.path,
        )

        self.rebuild()
        self.assert_listing(True)

    def test_actual_contact_status(self):
        from backend.registration.contact_status import get_contact_status
        from backend.registration.profiles import get_profile

        self.accept()
        self.fixture.ready()
        self.fixture.approve()
        self.rebuild()

        def status():
            return get_contact_status(
                get_profile(fixtures.EMAIL, self.fixture.path)
            )

        self.assertEqual(status(), {"phone": False, "email": False})

        save_contact_visibility(
            fixtures.EMAIL, "phone_visibility", "public",
            self.fixture.path,
        )

        self.assertEqual(status(), {"phone": True, "email": False})

        change_status(
            fixtures.EMAIL, "hide", self.fixture.path,
        )

        self.assertEqual(status(), {"phone": False, "email": False})

    def test_rejected_listing_removed(self):
        self.accept()
        self.fixture.prepare()

        self.assertEqual(self.rebuild(), 1)
        self.assert_listing(False)

        self.fixture.execute("""
            UPDATE provider_verifications
            SET status = 'rejected'
        """)

        self.assert_unlisted()

    def test_revoked_listing_removed(self):
        self.accept()
        self.fixture.ready()
        self.fixture.approve()

        self.assertEqual(self.rebuild(), 1)

        self.fixture.execute("""
            UPDATE provider_verifications
            SET status = 'revoked'
        """)

        self.assert_unlisted()

    def test_unpublished_listing_removed(self):
        self.accept()

        self.assertEqual(self.rebuild(), 1)
        self.assert_listing(False)

        self.fixture.execute("""
            UPDATE registrations
            SET status = 'hidden'
        """)

        self.assert_unlisted()


if __name__ == "__main__":
    unittest.main()
