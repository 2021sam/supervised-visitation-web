"""Preliminary content validation for credential uploads."""

from io import BytesIO

from PIL import Image, UnidentifiedImageError

from backend.verification.storage import MAX_UPLOAD_BYTES


MAX_IMAGE_PIXELS = 25_000_000

IMAGE_CONTENT_TYPES = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
}


def validate_document(data):
    if not isinstance(data, bytes):
        raise ValueError("Invalid document data.")

    if not data or len(data) > MAX_UPLOAD_BYTES:
        raise ValueError(
            "Document must be between 1 byte and 10 MB."
        )

    if data.startswith(b"%PDF-"):
        if b"%%EOF" not in data[-1024:]:
            raise ValueError("Incomplete PDF document.")

        return "application/pdf"

    try:
        with Image.open(BytesIO(data)) as image:
            content_type = IMAGE_CONTENT_TYPES.get(
                image.format
            )

            if not content_type:
                raise ValueError(
                    "Use a PDF, JPEG or PNG document."
                )

            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise ValueError(
                    "Image dimensions are too large."
                )

            image.verify()

        with Image.open(BytesIO(data)) as image:
            image.load()

        return content_type

    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        OSError,
        SyntaxError,
    ) as exc:
        raise ValueError(
            "Invalid or unsupported document."
        ) from exc
