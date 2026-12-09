"""Visitation inquiry field definitions and validation."""

FIELD_GROUPS = {
    "requester": {
        "requester_name": "Full name",
        "requester_phone": "Phone number",
        "requester_role": "Relationship to case",
        "preferred_contact_method": "Preferred contact method",
    },
    "custodial_parent": {
        "custodial_parent_name": "Full name",
        "custodial_parent_language": "Preferred language",
    },
    "noncustodial_parent": {
        "noncustodial_parent_name": "Full name",
        "noncustodial_parent_language": "Preferred language",
    },
    "children": {
        "number_of_children": "Number of children",
        "children_ages": "Ages of children",
        "children_languages": "Languages spoken",
    },
    "court_information": {
        "court_ordered": "Court-ordered visitation",
        "court_state": "Court state",
        "court_county": "Court county",
        "case_number": "Case number",
        "court_order_available": "Current court order available",
    },
    "services": {
        "service_requested": "Service requested",
        "person_supervised": "Person requiring supervision",
        "authorized_visitors": "Number of authorized visitors",
        "previous_supervision": "Previous supervised visitation",
        "interpreter_needed": "Interpreter needed",
    },
    "scheduling": {
        "preferred_days": "Preferred days",
        "preferred_times": "Preferred times",
        "visit_frequency": "Frequency of visits",
        "visit_duration": "Duration of visits",
        "preferred_city": "Preferred city",
        "preferred_location": "Preferred visitation location",
        "preferred_start_date": "Preferred start date",
    },
    "safety": {
        "protective_order": "Protective or restraining order",
        "court_restrictions": "Court-ordered restrictions",
        "special_needs": "Special accommodations needed",
        "substance_abuse": "Substance abuse concerns",
        "alcohol_abuse": "Alcohol abuse concerns",
        "mental_health": "Mental health-related safety concerns",
        "substance_treatment": "Court-ordered substance abuse treatment",
        "substance_testing": "Court-ordered alcohol or drug testing",
    },
    "payment": {
        "payment_responsibility": "Who is responsible for payment",
    },
    "additional_information": {
        "additional_information": "Additional information",
    },
}

ALLOWED_FIELDS = {
    field
    for group in FIELD_GROUPS.values()
    for field in group
}

YES_NO_UNKNOWN_FIELDS = {
    "substance_abuse",
    "alcohol_abuse",
    "mental_health",
    "substance_treatment",
    "substance_testing",
}

MAX_FIELD_LENGTH = 2000


def validate_fields(values):
    if not isinstance(values, dict):
        raise ValueError("Invalid inquiry information.")

    if set(values) - ALLOWED_FIELDS:
        raise ValueError("Unsupported inquiry fields.")

    cleaned = {}

    for field, value in values.items():
        if value is None:
            continue

        if not isinstance(value, str):
            raise ValueError(f"Invalid value for {field}.")

        value = value.strip()

        if len(value) > MAX_FIELD_LENGTH:
            raise ValueError(f"Value too long for {field}.")

        if value:
            if field in YES_NO_UNKNOWN_FIELDS:
                if value not in ("Yes", "No", "Unknown"):
                    raise ValueError(f"Invalid selection for {field}.")
            cleaned[field] = value

    return cleaned
