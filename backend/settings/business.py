"""Centralized public business identity and contact settings."""

DEFAULT_SETTINGS = {
    "business_name": "Zyxe",
    "legal_operator": "Sammy Portillo",
    "business_structure": "Sole Proprietorship",
    "website_name": "Supervised Visitation Directory",
    "website_url": "https://supervisedvisitproviders.com",
    "contact_email": "2020supersam@gmail.com",
}

LEGAL_IDENTITY_FIELDS = (
    "business_name",
    "legal_operator",
    "business_structure",
)


def initialize(db):
    db.execute("""
        CREATE TABLE IF NOT EXISTS business_settings (
            setting_key TEXT PRIMARY KEY,
            setting_value TEXT NOT NULL,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)

    db.executemany(
        """
        INSERT OR IGNORE INTO business_settings (
            setting_key, setting_value
        )
        VALUES (?, ?)
        """,
        DEFAULT_SETTINGS.items(),
    )


def get_settings(db):
    rows = db.execute("""
        SELECT setting_key, setting_value
        FROM business_settings
    """).fetchall()

    return {
        row["setting_key"]: row["setting_value"]
        for row in rows
        if row["setting_key"] in DEFAULT_SETTINGS
    }


def save_settings(db, values):
    if set(values) != set(DEFAULT_SETTINGS):
        raise ValueError("Invalid business settings.")

    cleaned = {}

    for key, value in values.items():
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{key} is required.")

        cleaned[key] = value.strip()

    db.executemany(
        """
        UPDATE business_settings
        SET setting_value = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE setting_key = ?
          AND setting_value != ?
        """,
        [
            (value, key, value)
            for key, value in cleaned.items()
        ],
    )

    return get_settings(db)
