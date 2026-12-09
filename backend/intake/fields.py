"""Intake field definitions and validation."""

from backend.inquiry.fields import (
    FIELD_GROUPS as INQUIRY_FIELDS,
    MAX_FIELD_LENGTH,
)

FIELD_GROUPS = {
    "Client Information": {
        **INQUIRY_FIELDS["custodial_parent"],
        **INQUIRY_FIELDS["noncustodial_parent"],
        **INQUIRY_FIELDS["requester"],
        "client_address": "Address",
        "client_dob": "Date of birth",
        "emergency_name": "Emergency contact name",
        "emergency_phone": "Emergency contact phone",
    },
    "Children": {
        **INQUIRY_FIELDS["children"],
        "children_names": "Children's names",
        "children_birthdates": "Dates of birth",
    },
    "Medical Information": {
        "medical_conditions": "Medical conditions",
        "allergies": "Allergies",
        "medications": "Medications",
        "special_needs": "Special accommodations",
    },
    "Legal Counsel": {
        "attorney_name": "Attorney name",
        "attorney_phone": "Attorney phone",
        "attorney_email": "Attorney email",
    },
    "Court Information": {
        **INQUIRY_FIELDS["court_information"],
        "protective_order": "Protective or restraining order",
        "court_name": "Court name",
        "judge_name": "Judge's name",
        "court_order_date": "Court order date",
        "court_restrictions": "Court-ordered restrictions",
        "court_order_notes": "Court order review notes",
    },
    "Safety Screening & Mandatory Reporting": {
        "reporting_ack": "I have read and understand this notice.",
        "domestic_violence": "Domestic violence allegations",
        "physical_abuse": "Child physical abuse allegations",
        "sexual_abuse": "Child sexual abuse allegations",
        "child_neglect": "Child neglect allegations",
        "substance_abuse": "Substance abuse concerns",
        "alcohol_abuse": "Alcohol abuse concerns",
        "substance_treatment": "Court-ordered substance abuse treatment",
        "substance_testing": "Court-ordered alcohol or drug testing",
        "mental_health": "Mental health-related safety concerns",
        "restraining_order": "Current restraining orders",
        "abduction_risk": "Child abduction concerns",
        "previous_report": "Has suspected abuse or neglect been reported to authorities?",
        "report_agency": "Agency notified (if known)",
        "report_date": "Date reported (if known)",
        "report_reference": "Report reference number (optional)",
        "safety_notes": "Additional safety information",
    },
    "Transportation": {
        "transport_allowed": "Is transportation of children permitted?",
        "authorized_drivers": "Authorized drivers",
        "vehicle_make": "Vehicle make",
        "vehicle_model": "Vehicle model",
        "vehicle_year": "Vehicle year",
        "vehicle_color": "Vehicle color",
        "transport_restrictions": "Transportation restrictions",
    },
    "Visitation Arrangements": {
        **INQUIRY_FIELDS["services"],
        **INQUIRY_FIELDS["scheduling"],
        "visit_participants": "Additional authorized participants",
        "holiday_arrangements": "Holiday arrangements",
        "scheduling_details": "Additional scheduling details",
    },
    "Exchange Arrangements": {
        "dropoff_persons": "Authorized drop-off persons",
        "pickup_persons": "Authorized pickup persons",
        "exchange_location": "Preferred exchange location",
        "direct_contact": "Is direct contact between parents permitted?",
    },
    "Visitation Restrictions": {
        "physical_contact": "Is physical contact permitted?",
        "photos_allowed": "Are photographs permitted?",
        "gifts_allowed": "Are gifts permitted?",
        "calls_allowed": "Are telephone calls permitted?",
        "food_restrictions": "Food and beverage restrictions",
        "prohibited_locations": "Prohibited visitation locations",
        "other_restrictions": "Other restrictions",
    },
    "Payment Responsibility": {
        **INQUIRY_FIELDS["payment"],
        **INQUIRY_FIELDS["additional_information"],
    },
    "Client Consent": {
        "intake_consent": (
            "I authorize the Supervisor to review the information "
            "provided for intake and case assessment."
        ),
    },
}

YES_NO_UNKNOWN_FIELDS = {
    "domestic_violence",
    "physical_abuse",
    "sexual_abuse",
    "child_neglect",
    "substance_abuse",
    "alcohol_abuse",
    "substance_treatment",
    "substance_testing",
    "mental_health",
    "restraining_order",
    "abduction_risk",
    "previous_report",
    "transport_allowed",
    "direct_contact",
    "physical_contact",
    "photos_allowed",
    "gifts_allowed",
    "calls_allowed",
}

CHECKBOX_FIELDS = {
    "reporting_ack",
    "intake_consent",
}

ALLOWED_FIELDS = {
    field
    for group in FIELD_GROUPS.values()
    for field in group
}


def validate_fields(values):
    if not isinstance(values, dict):
        raise ValueError("Invalid Intake information.")

    if set(values) - ALLOWED_FIELDS:
        raise ValueError("Unsupported Intake fields.")

    cleaned = {}

    for field, value in values.items():
        if value is None:
            continue

        if not isinstance(value, str):
            raise ValueError(f"Invalid value for {field}.")

        value = value.strip()

        if len(value) > MAX_FIELD_LENGTH:
            raise ValueError(f"Value too long for {field}.")

        if not value:
            continue

        if field in YES_NO_UNKNOWN_FIELDS:
            if value not in ("Yes", "No", "Unknown"):
                raise ValueError(f"Invalid selection for {field}.")

        if field in CHECKBOX_FIELDS and value != "Yes":
            raise ValueError(f"Invalid acknowledgment for {field}.")

        cleaned[field] = value

    if cleaned.get("previous_report") != "Yes":
        for field in (
            "report_agency",
            "report_date",
            "report_reference",
        ):
            cleaned.pop(field, None)

    return cleaned
