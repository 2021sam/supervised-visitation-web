"""Determine actual public contact visibility."""

from backend.database.supervisors import list_supervisors


def get_contact_status(profile):
    hidden = {"phone": False, "email": False}

    if not profile or profile["status"] != "active":
        return hidden

    supervisor_id = -profile["registration_id"]

    for supervisor in list_supervisors(
        state_code=profile["state_code"]
    ):
        if supervisor["supervisor_id"] == supervisor_id:
            return {
                "phone": bool(supervisor["phone"]),
                "email": bool(supervisor["email"]),
            }

    return hidden
