"""Render legal documents using centralized business settings."""

import re

from contextlib import closing

from backend.administration.database import connect
from backend.settings.business import get_settings


def render_document(text, db, *, agreement=False):
    with closing(connect()) as admin_db:
        settings = get_settings(admin_db)

    fields = {
        "BUSINESS_NAME": settings["business_name"],
        "LEGAL_OPERATOR": settings["legal_operator"],
        "BUSINESS_STRUCTURE": settings["business_structure"],
    }

    if not agreement:
        fields.update({
            "WEBSITE_NAME": settings["website_name"],
            "WEBSITE_URL": settings["website_url"],
            "CONTACT_EMAIL": settings["contact_email"],
        })

    def substitute(match):
        key = match.group(1)

        if key not in fields:
            raise ValueError(f"Unknown legal template field: {key}")

        return fields[key]

    return re.sub(
        r"\{\{([A-Z_]+)\}\}",
        substitute,
        text,
    )
