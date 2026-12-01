CREATE TABLE IF NOT EXISTS provider_verifications (

    submission_revision INTEGER NOT NULL DEFAULT 0
        CHECK (submission_revision >= 0),
    verification_id INTEGER PRIMARY KEY,

    account_email TEXT NOT NULL COLLATE NOCASE UNIQUE,

    court_listed TEXT NOT NULL CHECK (
        court_listed IN ('yes', 'no', 'unsure')
    ),

    court_directory_url TEXT,

    state_code TEXT NOT NULL CHECK (
        state_code GLOB '[A-Z][A-Z]'
    ),

    status TEXT NOT NULL DEFAULT 'draft' CHECK (
        status IN (
            'draft',
            'pending',
            'approved',
            'additional_information_required',
            'rejected',
            'revoked'
        )
    ),

    verification_method TEXT CHECK (
        verification_method IN (
            'court_directory',
            'credential_review'
        )
    ),

    verified_source_url TEXT,
    reviewed_by TEXT,
    review_notes TEXT,

    submitted_at TEXT,
    reviewed_at TEXT,
    approved_at TEXT,
    expires_at TEXT,

    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_provider_verifications_status
    ON provider_verifications(status);

CREATE TABLE IF NOT EXISTS verification_documents (
    document_id INTEGER PRIMARY KEY,

    verification_id INTEGER NOT NULL,

    document_type TEXT NOT NULL,

    storage_key TEXT NOT NULL UNIQUE,

    content_type TEXT NOT NULL CHECK (
        content_type IN (
            'application/pdf',
            'image/jpeg',
            'image/png'
        )
    ),

    size_bytes INTEGER NOT NULL CHECK (
        size_bytes > 0
        AND size_bytes <= 10485760
    ),

    sha256 TEXT NOT NULL CHECK (
        length(sha256) = 64
    ),

    status TEXT NOT NULL DEFAULT 'pending' CHECK (
        status IN (
            'pending',
            'accepted',
            'rejected'
        )
    ),

    reviewed_by TEXT,
    review_notes TEXT,
    reviewed_at TEXT,

    uploaded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (verification_id)
        REFERENCES provider_verifications(verification_id)
        ON DELETE RESTRICT,

    UNIQUE (verification_id, document_type)
);

CREATE INDEX IF NOT EXISTS idx_verification_documents_status
    ON verification_documents(status);

CREATE TABLE IF NOT EXISTS verification_review_events (
    event_id INTEGER PRIMARY KEY,

    verification_id INTEGER NOT NULL,

    document_type TEXT,

    document_sha256 TEXT CHECK (
        document_sha256 IS NULL
        OR length(document_sha256) = 64
    ),

    action TEXT NOT NULL CHECK (
        action IN (
            'document_accepted',
            'document_rejected',
            'additional_information_requested',
            'application_approved',
            'application_rejected',
            'approval_revoked'
        )
    ),

    previous_status TEXT NOT NULL,
    new_status TEXT NOT NULL,

    reviewed_by TEXT NOT NULL CHECK (
        length(trim(reviewed_by)) > 0
    ),

    notes TEXT,

    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (verification_id)
        REFERENCES provider_verifications(verification_id)
        ON DELETE RESTRICT,

    CHECK (
        (
            action IN (
                'document_accepted',
                'document_rejected'
            )
            AND document_type IS NOT NULL
            AND document_sha256 IS NOT NULL
        )
        OR
        (
            action NOT IN (
                'document_accepted',
                'document_rejected'
            )
            AND document_type IS NULL
            AND document_sha256 IS NULL
        )
    )
);

CREATE INDEX IF NOT EXISTS idx_verification_review_events_application
    ON verification_review_events(
        verification_id,
        event_id
    );

CREATE TABLE IF NOT EXISTS verification_court_evidence (

    submission_revision INTEGER NOT NULL DEFAULT 0
        CHECK (submission_revision >= 0),
    evidence_id INTEGER PRIMARY KEY,

    verification_id INTEGER NOT NULL,

    court_name TEXT NOT NULL
        CHECK (length(trim(court_name)) > 0),

    state_code TEXT NOT NULL
        CHECK (state_code GLOB '[A-Z][A-Z]'),

    county TEXT,

    source_url TEXT NOT NULL
        CHECK (length(trim(source_url)) > 0),

    content_sha256 TEXT
        CHECK (
            content_sha256 IS NULL
            OR length(content_sha256) = 64
        ),

    listed_name TEXT NOT NULL
        CHECK (length(trim(listed_name)) > 0),

    listed_phone TEXT,

    listed_email TEXT,

    extraction_method TEXT NOT NULL
        CHECK (
            extraction_method IN (
                'docling',
                'html',
                'manual'
            )
        ),

    reviewed_by TEXT NOT NULL
        CHECK (length(trim(reviewed_by)) > 0),

    review_notes TEXT NOT NULL
        CHECK (length(trim(review_notes)) > 0),

    confirmed_at TEXT NOT NULL
        DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (verification_id)
        REFERENCES provider_verifications(verification_id)
        ON DELETE RESTRICT,

    CHECK (
        length(trim(COALESCE(listed_phone, ''))) > 0
        OR length(trim(COALESCE(listed_email, ''))) > 0
    ),

    CHECK (
        extraction_method = 'manual'
        OR content_sha256 IS NOT NULL
    )
);

CREATE INDEX IF NOT EXISTS
    idx_verification_court_evidence_application
ON verification_court_evidence (
    verification_id,
    evidence_id
);

CREATE TABLE IF NOT EXISTS verification_identity_checks (

    submission_revision INTEGER NOT NULL DEFAULT 0
        CHECK (submission_revision >= 0),
    identity_check_id INTEGER PRIMARY KEY,

    verification_id INTEGER NOT NULL,

    method TEXT NOT NULL CHECK (
        method IN (
            'manual_video',
            'third_party'
        )
    ),

    status TEXT NOT NULL CHECK (
        status IN (
            'verified',
            'failed',
            'inconclusive'
        )
    ),

    verified_first_name TEXT,

    verified_middle_name TEXT,

    verified_last_name TEXT,

    external_reference TEXT,

    reviewed_by TEXT NOT NULL
        CHECK (length(trim(reviewed_by)) > 0),

    review_notes TEXT NOT NULL
        CHECK (length(trim(review_notes)) > 0),

    checked_at TEXT NOT NULL
        DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (verification_id)
        REFERENCES provider_verifications(verification_id)
        ON DELETE RESTRICT,

    CHECK (
        status != 'verified'
        OR (
            length(trim(COALESCE(verified_first_name, ''))) > 0
            AND
            length(trim(COALESCE(verified_last_name, ''))) > 0
        )
    ),

    CHECK (
        method != 'third_party'
        OR length(trim(COALESCE(external_reference, ''))) > 0
    )
);

CREATE INDEX IF NOT EXISTS
    idx_verification_identity_checks_application
ON verification_identity_checks (
    verification_id,
    identity_check_id
);


CREATE TABLE IF NOT EXISTS verification_qualification_checks (

    submission_revision INTEGER NOT NULL DEFAULT 0
        CHECK (submission_revision >= 0),
    qualification_check_id INTEGER PRIMARY KEY,

    verification_id INTEGER NOT NULL,

    qualification_type TEXT NOT NULL
        CHECK (length(trim(qualification_type)) > 0),

    status TEXT NOT NULL CHECK (
        status IN (
            'confirmed',
            'failed',
            'inconclusive',
            'not_applicable'
        )
    ),

    evidence_reference TEXT,

    valid_until TEXT,

    reviewed_by TEXT NOT NULL
        CHECK (length(trim(reviewed_by)) > 0),

    review_notes TEXT NOT NULL
        CHECK (length(trim(review_notes)) > 0),

    checked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (verification_id)
        REFERENCES provider_verifications(verification_id)
        ON DELETE RESTRICT,

    CHECK (
        status != 'confirmed'
        OR length(trim(COALESCE(evidence_reference, ''))) > 0
    )
);

CREATE INDEX IF NOT EXISTS
    idx_verification_qualification_checks_application
ON verification_qualification_checks (
    verification_id,
    qualification_type,
    qualification_check_id
);


CREATE TABLE IF NOT EXISTS verification_approvals (
    approval_id INTEGER PRIMARY KEY,

    verification_id INTEGER NOT NULL,

    submission_revision INTEGER NOT NULL
        CHECK (submission_revision > 0),

    verification_method TEXT NOT NULL CHECK (
        verification_method IN (
            'court_directory',
            'credential_review'
        )
    ),

    identity_check_id INTEGER NOT NULL,

    court_evidence_id INTEGER,

    qualification_evidence_json TEXT NOT NULL
        CHECK (length(trim(qualification_evidence_json)) > 0),

    credential_evidence_json TEXT NOT NULL
        CHECK (length(trim(credential_evidence_json)) > 0),

    approval_event_id INTEGER NOT NULL UNIQUE,

    FOREIGN KEY (verification_id)
        REFERENCES provider_verifications(verification_id)
        ON DELETE RESTRICT,

    FOREIGN KEY (identity_check_id)
        REFERENCES verification_identity_checks(identity_check_id)
        ON DELETE RESTRICT,

    FOREIGN KEY (court_evidence_id)
        REFERENCES verification_court_evidence(evidence_id)
        ON DELETE RESTRICT,

    FOREIGN KEY (approval_event_id)
        REFERENCES verification_review_events(event_id)
        ON DELETE RESTRICT,

    UNIQUE (verification_id, submission_revision),

    CHECK (
        (
            verification_method = 'court_directory'
            AND court_evidence_id IS NOT NULL
        )
        OR
        (
            verification_method = 'credential_review'
            AND court_evidence_id IS NULL
        )
    )
);
