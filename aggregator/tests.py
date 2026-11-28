from django.test import TestCase
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from .models import CSVFile, Office, User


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


class OfficeAssignmentTests(TestCase):
    def setUp(self):
        self.office = Office.objects.create(name="Retriever CARE")
        self.account = User.objects.create_user(
            username="staff",
            email="staff@example.com",
            password="test-password",
        )

    def test_superuser_can_assign_user_to_office(self):
        admin = User.objects.create_superuser(
            username="admin",
            email="admin@example.com",
            password="test-password",
        )
        self.client.force_login(admin)

        response = self.client.post(
            reverse("office"),
            {"user_id": self.account.pk, "office_id": self.office.pk},
        )

        self.assertRedirects(response, reverse("office"))
        self.account.refresh_from_db()
        self.assertEqual(self.account.office, self.office)

    def test_non_superuser_cannot_assign_user_to_office(self):
        self.client.force_login(self.account)

        response = self.client.post(
            reverse("office"),
            {"user_id": self.account.pk, "office_id": self.office.pk},
            follow=True,
        )

        self.assertContains(response, "Only administrators can assign users to an office.")
        self.account.refresh_from_db()
        self.assertIsNone(self.account.office)
