"""Send passwordless email verification links."""

from urllib.parse import urlencode, urlsplit

from backend.auth.database import DATABASE_PATH
from backend.auth.verification_tokens import issue_token
from backend.email.sender import send_email


def send_verification_email(
    email,
    base_url,
    database_path=DATABASE_PATH,
    *,
    client_ip=None,
    purpose="sign_in",
    supervisor_id=None,
    submission_id=None,
    family=False,
):
    email = email.strip().lower()
    base_url = base_url.rstrip("/")

    parsed = urlsplit(base_url)

    if (
        (
            parsed.scheme != "https"
            and base_url != "http://localhost:5173"
        )
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or parsed.path
    ):
        raise ValueError("A trusted HTTPS website origin is required")

    token = issue_token(
        email, database_path,
        client_ip=client_ip,
        purpose=purpose,
    )

    parameters = {"token": token}

    if supervisor_id is not None:
        if type(supervisor_id) is not int or supervisor_id >= 0:
            raise ValueError("Invalid Supervisor.")
        parameters["supervisor_id"] = supervisor_id

    if submission_id is not None:
        if type(submission_id) is not int or submission_id <= 0:
            raise ValueError("Invalid submission.")
        parameters["submission_id"] = submission_id

    if family:
        parameters["family"] = "1"

    query = urlencode(parameters)
    verification_url = f"{base_url}/verify#{query}"

    subject, instruction = {
        "register": (
            "Register Account",
            "register your account",
        ),
        "sign_in": (
            "Your secure sign-in link",
            "sign in",
        ),
        "restore": (
            "Restore Account",
            "restore your existing account",
        ),
    }[purpose]

    body = (
        "Supervised Visitation Directory\n\n"
        "Use the following link to verify your email "
        f"address and {instruction}:\n\n"
        f"{verification_url}\n\n"
        "This link expires in 15 minutes and can "
        "only be used once.\n\n"
        "If you did not request this email, "
        "you can safely ignore it."
    )

    send_email(email, subject, body)
