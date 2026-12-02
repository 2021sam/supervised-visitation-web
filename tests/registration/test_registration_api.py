"""HTTP integration tests for provider registration."""

import os
import tempfile
import unittest

from functools import partial
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

from backend.main import app
from backend.auth.database import initialize as initialize_auth
from backend.auth.sessions import create_session, get_session_email
from backend.registration.database import initialize, connect
from backend.verification.applications import save_application
from contextlib import closing
from backend.registration.profiles import get_profile, save_profile
from backend.registration.photo_storage import save_photo
from backend.registration.updates import update_registration
from backend.registration.publication import publish_action
from backend.registration.account_lifecycle import get_account_purpose
from backend.auth.account_closure import revoke_account_credentials
from backend.auth.verification_tokens import issue_token, consume_token



class RegistrationAPITests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.auth_path = Path(temp.name) / "auth.db"
        self.path = Path(temp.name) / "registration.db"

        initialize_auth(self.auth_path)
        initialize(self.path)

        self.origin = "https://directory.example.com"
        self.email = "provider@example.invalid"
        self.headers = {"Origin": self.origin}

        self.directory_path = Path(temp.name) / "directory.db"

        patches = {
            "backend.api.registration.get_account_purpose":
                partial(get_account_purpose, database_path=self.path),
            "backend.api.registration.revoke_account_credentials":
                partial(revoke_account_credentials, database_path=self.auth_path),
            "backend.database.supervisors.DATABASE":
                self.directory_path,
            "backend.database.supervisors.REGISTRATION_DATABASE":
                self.path,

            "backend.api.registration.update_registration":
                partial(
                    update_registration,
                    registration_path=self.path,
                    destination_path=self.directory_path,
                ),
            "backend.registration.publication.publish_action":
                partial(
                    publish_action,
                    registration_path=self.path,
                    destination_path=self.directory_path,
                ),
            "backend.api.registration.get_session_email":
                partial(get_session_email, database_path=self.auth_path),
            "backend.api.registration.get_profile":
                partial(get_profile, database_path=self.path),
            "backend.api.registration.save_profile":
                partial(save_profile, database_path=self.path),
            "backend.registration.photo_storage.save_photo":
                partial(save_photo, database_path=self.path),
        }

        for target, replacement in patches.items():
            mock = patch(target, replacement)
            mock.start()
            self.addCleanup(mock.stop)

        env = patch.dict(os.environ, {
            "AUTH_BASE_URL": self.origin,
            "AUTH_EMAIL_ENABLED": "0",
            "PROFILE_PUBLICATION_ENABLED": "0",
        })
        env.start()
        self.addCleanup(env.stop)

        self.client = TestClient(app, base_url=self.origin)
        self.addCleanup(self.client.close)

    def sign_in(self, email=None):
        token = create_session(
            email or self.email, self.auth_path
        )
        self.client.cookies.set("sv_session", token)

    def save(self, values):
        return self.client.patch(
            "/api/registration/profile",
            json=values,
            headers=self.headers,
        )

    def read(self):
        return self.client.get("/api/registration/profile")

    def upload(self, data):
        return self.client.put(
            "/api/registration/photo",
            content=data,
            headers=self.headers,
        )

    def test_unauthenticated_access(self):
        self.assertEqual(self.read().status_code, 401)
        self.assertEqual(self.save({}).status_code, 401)
        self.assertEqual(self.upload(b"image").status_code, 401)

    def action(self, action):
        return self.client.post(
            "/api/registration/profile/action",
            json={"action": action},
            headers=self.headers,
        )

    def test_publication_requires_authentication(self):
        self.assertEqual(self.action("publish").status_code, 401)

    def test_publication_disabled(self):
        self.sign_in()
        self.assertEqual(self.action("publish").status_code, 503)

    def test_hide_allowed_when_publication_disabled(self):
        self.prepare_publication_profile()

        with closing(connect(self.path)) as db, db:
            db.execute(
                "UPDATE registrations SET status = 'active' "
                "WHERE account_email = ?",
                (self.email,),
            )

        response = self.action("hide")

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(
            response.json()["profile"]["status"],
            "hidden",
        )

    def test_delete_allowed_when_publication_disabled(self):
        self.prepare_publication_profile()

        with closing(connect(self.path)) as db, db:
            db.execute(
                "UPDATE registrations SET status = 'active' "
                "WHERE account_email = ?",
                (self.email,),
            )

        response = self.action("delete")

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(
            response.json()["profile"]["status"],
            "deleted",
        )

    def test_delete_account_revokes_credentials(self):
        self.prepare_publication_profile()
        self.accept_listing_agreement()

        before = get_profile(self.email, self.path)
        session = self.client.cookies.get("sv_session")
        second_session = create_session(self.email, self.auth_path)
        token = issue_token(self.email, self.auth_path)

        response = self.action("delete")
        self.assertEqual(response.status_code, 200, response.text)

        after = get_profile(self.email, self.path)

        self.assertEqual(
            after["registration_id"], before["registration_id"]
        )
        self.assertEqual(after["first_name"], before["first_name"])
        self.assertEqual(after["account_status"], "deleted")
        self.assertEqual(after["status"], "deleted")
        self.assertIsNotNone(after["deleted_at"])

        self.assertIsNone(get_session_email(session, self.auth_path))
        self.assertIsNone(get_session_email(second_session, self.auth_path))
        self.assertIsNone(consume_token(token, self.auth_path))
        self.assertEqual(self.read().status_code, 401)

        with closing(connect(self.path)) as db:
            count = db.execute(
                "SELECT COUNT(*) FROM provider_agreement_acceptances"
            ).fetchone()[0]

        self.assertEqual(count, 1)

    def test_hide_requires_authentication(self):
        self.assertEqual(self.action("hide").status_code, 401)

    def test_delete_requires_authentication(self):
        self.assertEqual(self.action("delete").status_code, 401)

    def test_invalid_action_when_publication_disabled(self):
        self.sign_in()

        self.assertEqual(
            self.action("invalid").status_code,
            422,
        )

    def test_publish_remains_blocked_after_hide(self):
        self.prepare_publication_profile()

        response = self.action("hide")
        self.assertEqual(response.status_code, 200, response.text)

        response = self.action("publish")
        self.assertEqual(response.status_code, 503)

        self.assertEqual(
            self.read().json()["profile"]["status"],
            "hidden",
        )

    def test_hide_preserved_after_rebuild_failure(self):
        self.prepare_publication_profile()

        with closing(connect(self.path)) as db, db:
            db.execute(
                "UPDATE registrations SET status = 'active' "
                "WHERE account_email = ?",
                (self.email,),
            )

        with patch(
            "backend.registration.publication._rebuild_directory",
            side_effect=RuntimeError("Simulated rebuild failure"),
        ) as rebuild:
            response = self.action("hide")

        self.assertEqual(response.status_code, 503)
        rebuild.assert_called_once()

        with closing(connect(self.path)) as db:
            row = db.execute(
                "SELECT status FROM registrations "
                "WHERE account_email = ?",
                (self.email,),
            ).fetchone()

        self.assertEqual(row["status"], "hidden")

    def test_delete_preserved_after_rebuild_failure(self):
        self.prepare_publication_profile()

        with closing(connect(self.path)) as db, db:
            db.execute(
                "UPDATE registrations SET status = 'active' "
                "WHERE account_email = ?",
                (self.email,),
            )

        with patch(
            "backend.registration.publication._rebuild_directory",
            side_effect=RuntimeError("Simulated rebuild failure"),
        ) as rebuild:
            response = self.action("delete")

        self.assertEqual(response.status_code, 503)
        rebuild.assert_called_once()

        with closing(connect(self.path)) as db:
            row = db.execute(
                "SELECT status, deleted_at FROM registrations "
                "WHERE account_email = ?",
                (self.email,),
            ).fetchone()

        self.assertEqual(row["status"], "deleted")
        self.assertIsNotNone(row["deleted_at"])

    def test_failed_publish_restores_previous_status(self):
        self.prepare_publication_profile()

        with closing(connect(self.path)) as db, db:
            db.execute(
                "UPDATE registrations SET status = 'hidden' "
                "WHERE account_email = ?",
                (self.email,),
            )

            before = dict(db.execute(
                "SELECT status, updated_at, deleted_at, "
                "last_published_at FROM registrations "
                "WHERE account_email = ?",
                (self.email,),
            ).fetchone())

        with patch.dict(
            os.environ,
            {"PROFILE_PUBLICATION_ENABLED": "1"},
        ), patch(
            "backend.registration.status.validate_publication_eligibility",
            return_value=None,
        ), patch(
            "backend.registration.publication._rebuild_directory",
            side_effect=RuntimeError("Simulated rebuild failure"),
        ) as rebuild:
            response = self.action("publish")

        self.assertEqual(response.status_code, 503)
        rebuild.assert_called_once()

        with closing(connect(self.path)) as db:
            after = dict(db.execute(
                "SELECT status, updated_at, deleted_at, "
                "last_published_at FROM registrations "
                "WHERE account_email = ?",
                (self.email,),
            ).fetchone())

        self.assertEqual(after, before)

    def prepare_publication_profile(self):
        self.sign_in()

        response = self.save({
            "first_name": "Test",
            "last_name": "Provider",
            "provider_type": "individual",
            "phone": "9255550100",
            "zip_code": "94506",
            "state_code": "CA",
            "county": "Contra Costa",
        })

        self.assertEqual(response.status_code, 200)

    def assert_publication_blocked(self, expected_error):
        before = self.read().json()["profile"]

        with patch.dict(os.environ, {
            "PROFILE_PUBLICATION_ENABLED": "1",
        }):
            with patch(
                "backend.registration.publication._rebuild_directory"
            ) as rebuild:
                response = self.action("publish")

                self.assertEqual(
                    response.status_code, 422, response.text
                )
                self.assertIn(
                    expected_error,
                    response.json()["detail"],
                )

                rebuild.assert_not_called()

        self.assertEqual(
            self.read().json()["profile"],
            before,
        )

    def accept_listing_agreement(self):
        from backend.legal.agreements import (
            current_agreement,
            accept_agreement,
        )

        with closing(connect(self.path)) as db:
            agreement = current_agreement(db)

        accept_agreement(
            self.email,
            {
                "version": agreement["version"],
                "sha256": agreement["sha256"],
                "agreement_accepted": True,
                "publication_consent": True,
            },
            database_path=self.path,
        )

    def assert_publication_allowed(self):
        with patch.dict(os.environ, {
            "PROFILE_PUBLICATION_ENABLED": "1",
        }):
            response = self.action("publish")

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(
            response.json()["profile"]["status"],
            "active",
        )

    def test_publication_without_agreement_blocked(self):
        self.prepare_publication_profile()

        self.assert_publication_blocked(
            "Required provider agreements and publication consent"
        )

    def test_publication_without_verification_allowed(self):
        self.prepare_publication_profile()
        self.accept_listing_agreement()
        self.assert_publication_allowed()

    def test_publication_by_verification_status(self):
        self.prepare_publication_profile()
        self.accept_listing_agreement()

        save_application(
            self.email,
            "yes",
            "CA",
            database_path=self.path,
        )

        for status in (
            "draft",
            "pending",
            "additional_information_required",
            "rejected",
            "revoked",
        ):
            with self.subTest(status=status):
                with closing(connect(self.path)) as db, db:
                    db.execute("""
                        UPDATE provider_verifications
                        SET status = ?
                        WHERE account_email = ?
                    """, (status, self.email))

                if status in ("rejected", "revoked"):
                    self.assert_publication_blocked(
                        "Professional verification status prevents publication"
                    )
                else:
                    self.assert_publication_allowed()

    def test_expired_verification_allows_publication(self):
        self.prepare_publication_profile()

        save_application(
            self.email,
            "yes",
            "CA",
            database_path=self.path,
        )

        with closing(connect(self.path)) as db, db:
            db.execute("""
                UPDATE provider_verifications
                SET status = 'approved',
                    submission_revision = 1,
                    approved_at = CURRENT_TIMESTAMP,
                    expires_at = '2000-01-01 00:00:00',
                    verification_method = 'court_directory'
                WHERE account_email = ?
            """, (self.email,))

        self.accept_listing_agreement()
        self.assert_publication_allowed()

    def test_publication_without_approval_evidence_allowed(self):
        self.prepare_publication_profile()

        save_application(
            self.email,
            "yes",
            "CA",
            database_path=self.path,
        )

        with closing(connect(self.path)) as db, db:
            db.execute("""
                UPDATE provider_verifications
                SET status = 'approved',
                    submission_revision = 1,
                    approved_at = CURRENT_TIMESTAMP,
                    verification_method = 'court_directory'
                WHERE account_email = ?
            """, (self.email,))

        self.accept_listing_agreement()
        self.assert_publication_allowed()

    def test_legacy_terms_do_not_authorize_publication(self):
        self.prepare_publication_profile()

        with closing(connect(self.path)) as db, db:
            db.execute("""
                UPDATE registrations
                SET terms_accepted = 1,
                    terms_accepted_at = CURRENT_TIMESTAMP
                WHERE account_email = ?
            """, (self.email,))

        self.assert_publication_blocked(
            "Required provider agreements and publication consent"
        )

    def test_hide_and_delete_without_verification(self):
        self.prepare_publication_profile()

        with closing(connect(self.path)) as db, db:
            db.execute("""
                UPDATE registrations
                SET status = 'active'
                WHERE account_email = ?
            """, (self.email,))

        with patch.dict(os.environ, {
            "PROFILE_PUBLICATION_ENABLED": "1",
        }):
            with patch(
                "backend.registration.status."
                "validate_publication_eligibility"
            ) as eligibility:
                for action, status in (
                    ("hide", "hidden"),
                    ("delete", "deleted"),
                ):
                    response = self.action(action)

                    self.assertEqual(
                        response.status_code, 200, response.text
                    )
                    self.assertEqual(
                        response.json()["profile"]["status"],
                        status,
                    )

                eligibility.assert_not_called()

    def test_direct_status_change_cannot_bypass_agreement(self):
        from backend.registration.status import change_status
        from backend.publication.eligibility import (
            PublicationEligibilityError,
        )

        self.prepare_publication_profile()

        before = self.read().json()["profile"]

        with self.assertRaisesRegex(
            PublicationEligibilityError,
            "Required provider agreements and publication consent",
        ):
            change_status(
                self.email,
                "publish",
                database_path=self.path,
            )

        self.assertEqual(
            self.read().json()["profile"],
            before,
        )

    @patch(
        "backend.registration.status."
        "validate_publication_eligibility",
        return_value=None,
    )
    @patch(
        "backend.publication.registrations."
        "validate_publication_eligibility",
        return_value=None,
    )
    def test_publication_lifecycle(
        self, rebuild_eligibility, eligibility
    ):
        self.sign_in()

        response = self.save({
            "first_name": "Test",
            "last_name": "Provider",
            "provider_type": "individual",
            "phone": "9255550100",
            "zip_code": "94506",
            "state_code": "CA",
            "county": "Contra Costa",
        })

        self.assertEqual(response.status_code, 200)

        with patch.dict(os.environ, {
            "PROFILE_PUBLICATION_ENABLED": "1",
        }):
            for action, status in (
                ("publish", "active"),
                ("hide", "hidden"),
                ("publish", "active"),
                ("delete", "deleted"),
            ):
                response = self.action(action)
                self.assertEqual(
                    response.status_code, 200, response.text
                )
                self.assertEqual(
                    response.json()["profile"]["status"], status
                )

                if action == "publish":
                    response = self.save({
                        "professional_title": "Updated provider"
                    })
                    self.assertEqual(response.status_code, 200)
                    self.assertIs(
                        response.json()["publication_success"], True
                    )

            self.assertEqual(
                self.action("publish").status_code, 401
            )

        self.assertEqual(eligibility.call_count, 2)
        self.assertGreaterEqual(
            rebuild_eligibility.call_count, 2
        )

    def test_new_profile(self):
        self.sign_in()
        response = self.read()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "account_email": self.email,
            "profile": None,
            "contact_status": {"phone": False, "email": False},
        })

    def test_acquisition_information_not_disclosed(self):
        self.sign_in()

        with patch(
            "backend.registration.matching.find_existing_provider",
            return_value={
                "name": "Acquired Provider",
                "phone": "9255550199",
            },
        ) as matching:
            response = self.read()

            self.assertEqual(response.status_code, 200)
            self.assertNotIn("prefill", response.json())
            self.assertNotIn("Acquired Provider", response.text)
            matching.assert_not_called()

    def test_saved_profile_response_contains_no_prefill(self):
        self.sign_in()
        self.assertEqual(
            self.save({"first_name": "Registered"}).status_code,
            200,
        )

        response = self.read()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            set(response.json()),
            {"account_email", "profile", "contact_status"},
        )
        self.assertEqual(
            response.json()["profile"]["first_name"],
            "Registered",
        )

    def test_create_profile(self):
        self.sign_in()
        response = self.save({
            "first_name": "Test",
            "last_name": "Provider",
            "zip_code": "94506",
        })
        self.assertEqual(response.status_code, 200)
        profile = self.read().json()["profile"]
        self.assertEqual(profile["first_name"], "Test")
        self.assertEqual(profile["status"], "hidden")

    def test_edit_and_clear(self):
        self.sign_in()
        self.save({"first_name": "Original", "phone": "5550100"})
        response = self.save({"first_name": "Updated", "phone": None})
        self.assertEqual(response.status_code, 200)
        profile = self.read().json()["profile"]
        self.assertEqual(profile["first_name"], "Updated")
        self.assertIsNone(profile["phone"])

    def test_account_isolation(self):
        self.sign_in()
        self.save({"first_name": "First"})
        self.sign_in("other@example.invalid")
        self.assertIsNone(self.read().json()["profile"])
        self.save({"first_name": "Second"})
        self.sign_in()
        self.assertEqual(
            self.read().json()["profile"]["first_name"], "First"
        )

    def test_protected_fields(self):
        self.sign_in()
        for values in (
            {"status": "active"},
            {"account_email": "other@example.invalid"},
            {"terms_accepted": 1},
            {"profile_photo": "unvalidated"},
        ):
            self.assertEqual(self.save(values).status_code, 422)

    def test_origin_required(self):
        self.sign_in()
        response = self.client.patch(
            "/api/registration/profile",
            json={"first_name": "Test"},
        )
        self.assertEqual(response.status_code, 403)

    def prepare_protected_profile(self, status):
        self.sign_in()

        response = self.save({
            "first_name": "Original",
            "last_name": "Provider",
            "state_code": "CA",
            "phone": "9255550100",
            "email": self.email,
        })

        self.assertEqual(response.status_code, 200)

        save_application(
            self.email,
            "yes",
            "CA",
            database_path=self.path,
        )

        with closing(connect(self.path)) as db, db:
            db.execute("""
                UPDATE provider_verifications
                SET status = ?
                WHERE account_email = ?
            """, (status, self.email))

    def test_pending_identity_change_allowed(self):
        self.prepare_protected_profile("pending")

        with closing(connect(self.path)) as db:
            previous = db.execute("""
                SELECT submission_revision
                FROM provider_verifications
                WHERE account_email = ?
            """, (self.email,)).fetchone()[0]

        response = self.save({
            "first_name": "Different",
        })

        self.assertEqual(response.status_code, 200)

        profile = self.read().json()["profile"]
        self.assertEqual(profile["first_name"], "Different")

        with closing(connect(self.path)) as db:
            application = db.execute("""
                SELECT status, submission_revision
                FROM provider_verifications
                WHERE account_email = ?
            """, (self.email,)).fetchone()

        self.assertEqual(application["status"], "pending")
        self.assertEqual(
            application["submission_revision"], previous + 1
        )

    def test_approved_identity_change_rejected(self):
        self.prepare_protected_profile("approved")

        response = self.save({
            "state_code": "OR",
            "phone": "9255550199",
        })

        self.assertEqual(response.status_code, 422)

        profile = self.read().json()["profile"]
        self.assertEqual(profile["state_code"], "CA")
        self.assertEqual(profile["phone"], "9255550100")

    def test_approved_business_updates_allowed(self):
        self.prepare_protected_profile("approved")

        response = self.save({
            "first_name": "Original",
            "price_per_mile": 125,
            "driving_hourly_rate": 5000,
            "additional_info": "Updated services",
        })

        self.assertEqual(response.status_code, 200)

        profile = self.read().json()["profile"]

        self.assertEqual(profile["first_name"], "Original")
        self.assertEqual(profile["price_per_mile"], 125)
        self.assertEqual(profile["driving_hourly_rate"], 5000)
        self.assertEqual(
            profile["additional_info"],
            "Updated services",
        )

    def test_approved_mixed_update_rolls_back(self):
        self.prepare_protected_profile("approved")

        original = self.read().json()["profile"]

        response = self.save({
            "last_name": "Different",
            "price_per_mile": 999,
            "additional_info": "Unauthorized mixed update",
        })

        self.assertEqual(response.status_code, 422)

        current = self.read().json()["profile"]

        for field in (
            "last_name",
            "price_per_mile",
            "additional_info",
        ):
            self.assertEqual(
                current[field],
                original[field],
            )

    def test_hourly_rate(self):
        self.sign_in()

        for amount in (75000, 85500, 0, None):
            with self.subTest(amount=amount):
                response = self.save({"hourly_rate": amount})
                self.assertEqual(response.status_code, 200)
                profile = self.read().json()["profile"]
                self.assertEqual(profile["hourly_rate"], amount)

        self.assertEqual(
            self.save({"hourly_rate": -100}).status_code, 422
        )

    def test_travel_rates(self):
        self.sign_in()
        response = self.save({
            "price_per_mile": 725,
            "driving_hourly_rate": 50000,
            "charges_roundtrip_mileage": 1,
            "charges_roundtrip_driving_time": 0,
        })
        self.assertEqual(response.status_code, 200)
        profile = self.read().json()["profile"]
        self.assertEqual(profile["price_per_mile"], 725)
        self.assertEqual(profile["driving_hourly_rate"], 50000)
        self.assertEqual(profile["charges_roundtrip_mileage"], 1)
        self.assertEqual(profile["charges_roundtrip_driving_time"], 0)

    def test_invalid_rate(self):
        self.sign_in()
        self.assertEqual(
            self.save({"price_per_mile": -100}).status_code, 422
        )
        self.assertIsNone(self.read().json()["profile"])

    def example_location(self, **changes):
        return {
            "location_name": "Example Library",
            "address": "100 Main Street",
            "city": "Danville",
            "state_code": "CA",
            "zip_code": "94526",
            "location_type": "indoor",
            "location_fee": 20000,
            **changes,
        }

    def test_save_preferred_locations(self):
        self.sign_in()

        locations = [
            self.example_location(),
            self.example_location(
                location_name="Example Park",
                location_type="outdoor",
                location_fee=0,
            ),
        ]

        response = self.save({
            "first_name": "Test",
            "preferred_locations": locations,
        })

        self.assertEqual(
            response.status_code, 200, response.text
        )
        self.assertEqual(
            self.read().json()["profile"]["preferred_locations"],
            locations,
        )

    def test_unrelated_update_preserves_locations(self):
        self.sign_in()
        locations = [self.example_location()]

        self.save({"preferred_locations": locations})
        response = self.save({"first_name": "Updated"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["profile"]["preferred_locations"],
            locations,
        )

    def test_clear_preferred_locations(self):
        self.sign_in()

        self.save({
            "preferred_locations": [self.example_location()]
        })

        response = self.save({"preferred_locations": []})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            self.read().json()["profile"]["preferred_locations"],
            [],
        )

    def test_invalid_location_rolls_back_profile(self):
        self.sign_in()
        locations = [self.example_location()]

        self.save({
            "first_name": "Original",
            "price_per_mile": 725,
            "preferred_locations": locations,
        })

        response = self.save({
            "first_name": "Changed",
            "price_per_mile": 900,
            "preferred_locations": [
                self.example_location(location_fee=-1)
            ],
        })

        self.assertEqual(response.status_code, 422)

        profile = self.read().json()["profile"]

        self.assertEqual(profile["first_name"], "Original")
        self.assertEqual(profile["price_per_mile"], 725)
        self.assertEqual(
            profile["preferred_locations"], locations
        )

    def test_invalid_location_payload(self):
        self.sign_in()

        for value in (None, {}, "invalid", 123, [None]):
            with self.subTest(value=value):
                response = self.save({
                    "preferred_locations": value
                })
                self.assertEqual(response.status_code, 422)

        self.assertIsNone(self.read().json()["profile"])

    def test_preferred_location_account_isolation(self):
        self.sign_in()
        locations = [self.example_location()]

        self.save({"preferred_locations": locations})

        self.sign_in("other@example.invalid")
        self.save({"preferred_locations": []})

        self.assertEqual(
            self.read().json()["profile"]["preferred_locations"],
            [],
        )

        self.sign_in()

        self.assertEqual(
            self.read().json()["profile"]["preferred_locations"],
            locations,
        )

    def test_preferred_locations_require_authentication(self):
        response = self.save({
            "preferred_locations": [self.example_location()]
        })

        self.assertEqual(response.status_code, 401)

    def test_photo_lifecycle(self):
        self.sign_in()
        self.save({"first_name": "Test"})

        photos = []

        for color in ("blue", "red"):
            buffer = BytesIO()
            Image.new("RGB", (800, 600), color).save(
                buffer, format="PNG"
            )

            response = self.upload(buffer.getvalue())
            self.assertEqual(response.status_code, 200)

            photo = response.json()["profile_photo"]
            self.assertTrue(photo.startswith("data:image/jpeg;base64,"))
            self.assertEqual(
                self.read().json()["profile"]["profile_photo"], photo
            )
            photos.append(photo)

        self.assertNotEqual(photos[0], photos[1])

        response = self.client.delete(
            "/api/registration/photo", headers=self.headers
        )
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(
            self.read().json()["profile"]["profile_photo"]
        )

    def test_invalid_photo(self):
        self.sign_in()
        self.save({"first_name": "Test"})
        self.assertEqual(self.upload(b"invalid").status_code, 422)

    def test_oversized_photo(self):
        self.sign_in()
        self.assertEqual(
            self.upload(b"x" * (5 * 1024 * 1024 + 1)).status_code,
            413,
        )


if __name__ == "__main__":
    unittest.main()
