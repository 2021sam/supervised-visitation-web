CREATE TABLE IF NOT EXISTS clients (
    client_id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL COLLATE NOCASE UNIQUE,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS visitation_inquiries (
    inquiry_id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id INTEGER NOT NULL UNIQUE
        REFERENCES clients(client_id),
    form_data TEXT NOT NULL DEFAULT '{}'
        CHECK (json_valid(form_data)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS inquiry_submissions (
    submission_id INTEGER PRIMARY KEY AUTOINCREMENT,
    inquiry_id INTEGER NOT NULL
        REFERENCES visitation_inquiries(inquiry_id),
    registration_id INTEGER NOT NULL,
    recipient_email TEXT NOT NULL COLLATE NOCASE,
    form_snapshot TEXT NOT NULL
        CHECK (json_valid(form_snapshot)),
    consent_at TEXT NOT NULL,
    submitted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    notified_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_inquiry_submissions_recipient
    ON inquiry_submissions(registration_id);

CREATE INDEX IF NOT EXISTS idx_inquiry_submissions_inquiry
    ON inquiry_submissions(inquiry_id);
