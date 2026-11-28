from django.test import TestCase
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from .models import CSVFile


class DataUploadTests(TestCase):
    def test_upload_without_office_shows_error(self):
        user = get_user_model().objects.create_user(
            username="no-office",
            email="no-office@example.com",
            password="test-password",
        )
        self.client.force_login(user)

        response = self.client.post(
            reverse("data"),
            {
                "csv_file": SimpleUploadedFile(
                    "care.csv",
                    b"record_id,office_id\n1,retriever_care\n",
                    content_type="text/csv",
                )
            },
        )

        self.assertContains(
            response,
            "Your account is not assigned to an office. Contact an administrator before uploading data.",
        )
        self.assertFalse(CSVFile.objects.exists())
