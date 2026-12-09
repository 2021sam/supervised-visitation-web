CREATE TABLE IF NOT EXISTS intake_authorizations (
    submission_id INTEGER PRIMARY KEY,
    authorized_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    notified_at TEXT
);

CREATE TABLE IF NOT EXISTS intake_forms (
    submission_id INTEGER PRIMARY KEY
        REFERENCES intake_authorizations(submission_id),
    form_data TEXT NOT NULL DEFAULT '{}'
        CHECK (json_valid(form_data)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS intake_submissions (
    submission_id INTEGER PRIMARY KEY
        REFERENCES intake_authorizations(submission_id),
    form_snapshot TEXT NOT NULL
        CHECK (json_valid(form_snapshot)),
    submitted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    notified_at TEXT
);
