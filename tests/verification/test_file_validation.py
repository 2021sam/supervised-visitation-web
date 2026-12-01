import unittest

from io import BytesIO

from PIL import Image

from backend.verification.file_validation import (
    validate_document,
)
from backend.verification.storage import MAX_UPLOAD_BYTES


class FileValidationTests(unittest.TestCase):

    def make_image(self, image_format):
        output = BytesIO()

        Image.new(
            "RGB",
            (100, 100),
            "white",
        ).save(output, format=image_format)

        return output.getvalue()

    def test_pdf_signature(self):
        data = b"%PDF-1.7\nTest document\n%%EOF\n"

        self.assertEqual(
            validate_document(data),
            "application/pdf",
        )

    def test_incomplete_pdf_rejected(self):
        with self.assertRaises(ValueError):
            validate_document(b"%PDF-1.7\nIncomplete")

    def test_jpeg(self):
        self.assertEqual(
            validate_document(self.make_image("JPEG")),
            "image/jpeg",
        )

    def test_png(self):
        self.assertEqual(
            validate_document(self.make_image("PNG")),
            "image/png",
        )

    def test_gif_rejected(self):
        with self.assertRaises(ValueError):
            validate_document(self.make_image("GIF"))

    def test_webp_rejected(self):
        with self.assertRaises(ValueError):
            validate_document(self.make_image("WEBP"))

    def test_html_rejected(self):
        with self.assertRaises(ValueError):
            validate_document(b"<html>Not a credential</html>")

    def test_executable_rejected(self):
        with self.assertRaises(ValueError):
            validate_document(b"MZ executable")

    def test_corrupted_png_rejected(self):
        with self.assertRaises(ValueError):
            validate_document(
                b"\x89PNG\r\n\x1a\nInvalid image"
            )

    def test_truncated_jpeg_rejected(self):
        data = self.make_image("JPEG")

        with self.assertRaises(ValueError):
            validate_document(data[:len(data) // 2])

    def test_empty_document_rejected(self):
        with self.assertRaises(ValueError):
            validate_document(b"")

    def test_oversized_document_rejected(self):
        with self.assertRaises(ValueError):
            validate_document(
                b"x" * (MAX_UPLOAD_BYTES + 1)
            )

    def test_invalid_data_type_rejected(self):
        with self.assertRaises(ValueError):
            validate_document("not bytes")


if __name__ == "__main__":
    unittest.main()
