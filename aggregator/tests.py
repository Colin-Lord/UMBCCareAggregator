import csv
import io
import json
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from .models import Office, User, CSVFile, DataRecord, Metric, MetricValue, Feedback


class DataUploadTests(TestCase):

    def setUp(self):
        # Create test offices
        self.office = Office.objects.create(
            name="Retriever Essentials"
        )

        self.other_office = Office.objects.create(
            name="Retriever CARE"
        )

        # Create a test user
        self.user = User.objects.create_user(
            username="testdirector",
            email="director@example.com",
            password="testpassword",
            office=self.office,
            level="director"
        )

        # Create a metric belonging to the user's office
        self.metric = Metric.objects.create(
            name="service_interactions"
        )

        self.metric.offices.add(self.office)

        # Log in as the test user
        self.client.force_login(self.user)

        # Create test data for file uploads
    def create_upload_file(self, office_name, file_type, row_count=1):
        record = {
            "record_id": 1,
            "office_id": office_name.lower().replace(" ", "_"),
            "office_name": office_name,
            "period_start": "2026-01-01",
            "period_end": "2026-01-31",
            "student_level": "undergraduate",
            "metric": "service_interactions",
            "value": 100,
            "unit": "interactions",
        }

        if file_type == "csv":
            content = io.StringIO()
            writer = csv.DictWriter(content, fieldnames=list(record))
            writer.writeheader()
            for record_id in range(1, row_count + 1):
                writer.writerow({**record, "record_id": record_id})

            return SimpleUploadedFile(
                "test_data.csv",
                content.getvalue().encode("utf-8"),
                content_type="text/csv"
            )

        if file_type == "json":
            return SimpleUploadedFile(
                "test_data.json",
                json.dumps([record]).encode("utf-8"),
                content_type="application/json"
            )

    # Create test data for single record uploads
    def create_record(self):
        return {
            "period_start": "2026-01-01",
            "period_end": "2026-01-31",
            "student_level": "undergraduate",
            "metric": "service_interactions",
            "value": "100",
            "comment": "Test record upload",
        }

    def test_csv_correct_office(self):
        uploaded = self.create_upload_file(
            "Retriever Essentials", "csv"
        )

        response = self.client.post(
            reverse("data"),
            {
                "csv_file": uploaded,
                "comment": "Test CSV upload"
            },
            follow=True
        )

        self.assertRedirects(response, reverse("data"))
        self.assertContains(response, "Successfully uploaded data")

        self.assertEqual(CSVFile.objects.count(), 1)
        self.assertEqual(DataRecord.objects.count(), 1)
        self.assertEqual(MetricValue.objects.count(), 1)


    def test_csv_stores_5000_rows(self):
        row_count = 5000
        uploaded = self.create_upload_file(
            self.office.name, "csv", row_count=row_count
        )

        response = self.client.post(reverse("data"), {"csv_file": uploaded}, follow=True)

        self.assertRedirects(response, reverse("data"))
        self.assertContains(response, "Successfully uploaded data")
        stored_file = CSVFile.objects.get(filename="test_data.csv", office=self.office)
        self.assertEqual(DataRecord.objects.filter(csv_file=stored_file).count(), row_count)
        self.assertEqual(
            MetricValue.objects.filter(data_record__csv_file=stored_file).count(),
            row_count,
        )
        response = self.client.get(reverse("dashboard"))
        self.assertContains(response, f"{self.office.name} Dashboard")

    def test_json_correct_office(self):
        uploaded = self.create_upload_file(
            "Retriever Essentials", "json"
        )

        response = self.client.post(
            reverse("data"),
            {
                "csv_file": uploaded,
                "comment": "Test JSON upload"
            },
            follow=True
        )

        self.assertRedirects(response, reverse("data"))
        self.assertContains(response, "Successfully uploaded data")

        self.assertEqual(CSVFile.objects.count(), 1)
        self.assertEqual(DataRecord.objects.count(), 1)
        self.assertEqual(MetricValue.objects.count(), 1)

    def test_csv_incorrect_office(self):
        uploaded = self.create_upload_file(
            "Retriever CARE", "csv"
        )

        response = self.client.post(
            reverse("data"),
            {"csv_file": uploaded},
            follow=True
        )

        self.assertRedirects(response, reverse("data"))
        self.assertContains(
            response,
            "Invalid office: Retriever CARE."
        )

        self.assertEqual(CSVFile.objects.count(), 0)
        self.assertEqual(DataRecord.objects.count(), 0)
        self.assertEqual(MetricValue.objects.count(), 0)


    def test_json_incorrect_office(self):
        uploaded = self.create_upload_file(
            "Retriever CARE", "json"
        )

        response = self.client.post(
            reverse("data"),
            {"csv_file": uploaded},
            follow=True
        )

        self.assertRedirects(response, reverse("data"))
        self.assertContains(
            response,
            "Invalid office: Retriever CARE."
        )

        self.assertEqual(CSVFile.objects.count(), 0)
        self.assertEqual(DataRecord.objects.count(), 0)
        self.assertEqual(MetricValue.objects.count(), 0)


    def test_single_record_valid(self):
        response = self.client.post(
            reverse("upload_record"),
            self.create_record(),
            follow=True
        )

        self.assertRedirects(
            response, reverse("upload_record")
        )

        self.assertContains(
            response,
            "Record uploaded successfully."
        )

        self.assertEqual(CSVFile.objects.count(), 1)
        self.assertEqual(DataRecord.objects.count(), 1)
        self.assertEqual(MetricValue.objects.count(), 1)

        metric_value = MetricValue.objects.first()

        self.assertEqual(metric_value.value, 100.0)
        self.assertEqual(metric_value.metric, self.metric)

        csv_file = CSVFile.objects.first()

        self.assertEqual(csv_file.filename, "Manual Record")
        self.assertEqual(csv_file.office, self.office)
        self.assertEqual(csv_file.user, self.user)

    def test_single_record_invalid_dates(self):
        record = self.create_record()

        record["period_end"] = "2025-12-31"

        response = self.client.post(
            reverse("upload_record"),
            record,
            follow=True
        )

        self.assertContains(
            response,
            "Start date cannot be after end date."
        )

        self.assertEqual(CSVFile.objects.count(), 0)
        self.assertEqual(DataRecord.objects.count(), 0)
        self.assertEqual(MetricValue.objects.count(), 0)

    def test_single_record_negative_value(self):
        record = self.create_record()

        record["value"] = "-100"

        response = self.client.post(
            reverse("upload_record"),
            record,
            follow=True
        )

        self.assertContains(
            response,
            "Metric value cannot be negative."
        )

        self.assertEqual(CSVFile.objects.count(), 0)
        self.assertEqual(DataRecord.objects.count(), 0)
        self.assertEqual(MetricValue.objects.count(), 0)

    def test_upload_appears_in_office_log(self):
        uploaded = self.create_upload_file(
            "Retriever Essentials", "csv"
        )

        # Upload a file
        self.client.post(
            reverse("data"),
            {
                "csv_file": uploaded,
                "comment": "Test upload log"
            },
            follow=True
        )

        # Visit the office page
        response = self.client.get(reverse("office"))

        self.assertEqual(response.status_code, 200)

        # Check that the upload appears in the logs
        self.assertContains(response, "test_data.csv")
        self.assertContains(response, "Test upload log")
        self.assertContains(response, self.user.username)

        # Check the log stored in the database
        log = CSVFile.objects.get(filename="test_data.csv")

        self.assertEqual(log.office, self.office)
        self.assertEqual(log.user, self.user)
        self.assertEqual(log.comment, "Test upload log")
        self.assertFalse(log.is_hidden)

        # Check that the view passes the log to the template
        self.assertIn(log, response.context["logs"])

    def test_upload_without_office_shows_error(self):
        user = get_user_model().objects.create_user(
            username="no-office",
            email="no-office@example.com",
            password="test-password",
            level="director",
            office=None,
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
            follow=True,
        )

        self.assertRedirects(response, reverse("data"))

        self.assertContains(
            response,
            "You do not belong to an office.",
        )

        self.assertFalse(CSVFile.objects.exists())
        self.assertFalse(DataRecord.objects.exists())
        self.assertFalse(MetricValue.objects.exists())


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

class NavbarTests(TestCase):

    def setUp(self):
        self.office = Office.objects.create(
            name="Retriever Essentials"
        )

        self.user = get_user_model().objects.create_user(
            username="testuser",
            email="testuser@example.com",
            password="test-password",
            office=self.office,
            level="staff",
        )

    def test_guest_navbar(self):
        response = self.client.get(reverse("home"))

        # Available navigation links
        self.assertContains(response, '>Home</a>')
        self.assertContains(response, '>Contact</a>')
        self.assertContains(response, '>Login</a>')

        # Unavailable navigation links
        self.assertNotContains(response, '>Dashboard</a>')
        self.assertNotContains(response, '>Data</a>')
        self.assertNotContains(response, '>Office</a>')
        self.assertNotContains(response, '>Users</a>')
        self.assertNotContains(response, 'Log Out')

    def test_staff_navbar(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse("home"))

        # Available navigation links
        self.assertContains(response, '>Home</a>')
        self.assertContains(response, '>Contact</a>')
        self.assertContains(response, '>Dashboard</a>')
        self.assertContains(response, 'Log Out')

        # Unavailable navigation links
        self.assertNotContains(response, '>Data</a>')
        self.assertNotContains(response, '>Office</a>')
        self.assertNotContains(response, '>Users</a>')
        self.assertNotContains(response, '>Login</a>')

    def test_director_navbar(self):
        self.user.level = "director"
        self.user.save()

        self.client.force_login(self.user)

        response = self.client.get(reverse("home"))

        # Available navigation links
        self.assertContains(response, '>Home</a>')
        self.assertContains(response, '>Contact</a>')
        self.assertContains(response, '>Dashboard</a>')
        self.assertContains(response, '>Data</a>')
        self.assertContains(response, '>Office</a>')
        self.assertContains(response, 'Log Out')

        # Unavailable navigation links
        self.assertNotContains(response, '>Users</a>')
        self.assertNotContains(response, '>Login</a>')

    def test_executive_navbar(self):
        self.user.level = "executive"
        self.user.save()

        self.client.force_login(self.user)

        response = self.client.get(reverse("home"))

        # Available navigation links
        self.assertContains(response, '>Home</a>')
        self.assertContains(response, '>Contact</a>')
        self.assertContains(response, '>Dashboard</a>')
        self.assertContains(response, '>Data</a>')
        self.assertContains(response, '>Office</a>')
        self.assertContains(response, '>Users</a>')
        self.assertContains(response, 'Log Out')

        # Unavailable navigation links
        self.assertNotContains(response, '>Login</a>')

    def test_superuser_navbar(self):
        self.user.is_superuser = True
        self.user.is_staff = True
        self.user.save()

        self.client.force_login(self.user)

        response = self.client.get(reverse("home"))

        # Available navigation links
        self.assertContains(response, '>Home</a>')
        self.assertContains(response, '>Contact</a>')
        self.assertContains(response, '>Dashboard</a>')
        self.assertContains(response, '>Data</a>')
        self.assertContains(response, '>Office</a>')
        self.assertContains(response, '>Users</a>')
        self.assertContains(response, 'Log Out')

        # Unavailable navigation links
        self.assertNotContains(response, '>Login</a>')


class UserManagementTests(TestCase):

    def setUp(self):
        self.office = Office.objects.create(
            name="Retriever Essentials"
        )

        # Create an executive to manage users
        self.executive = get_user_model().objects.create_user(
            username="testexecutive",
            email="executive@example.com",
            password="test-password",
            office=self.office,
            level="executive",
        )

        # Create a staff member to edit or delete
        self.user = get_user_model().objects.create_user(
            username="teststaff",
            email="staff@example.com",
            password="test-password",
            office=self.office,
            level="staff",
        )

        self.client.force_login(self.executive)

    def test_delete_valid_user(self):
        response = self.client.post(
            reverse("users"),
            {
                "action": "delete",
                "username": self.user.username,
            }
        )

        self.assertContains(
            response,
            "User deleted successfully."
        )

        self.assertFalse(
            get_user_model().objects.filter(
                username=self.user.username
            ).exists()
        )

    def test_delete_invalid_user(self):
        response = self.client.post(
            reverse("users"),
            {
                "action": "delete",
                "username": "nonexistentuser",
            }
        )

        self.assertContains(
            response,
            "User not found."
        )

        self.assertEqual(
            get_user_model().objects.count(), 2
        )

    def test_edit_user_level(self):
        response = self.client.post(
            reverse("users"),
            {
                "action": "edit",
                "username": self.user.username,
                "level": "director",
            }
        )

        self.assertContains(
            response,
            "User level updated successfully."
        )

        self.user.refresh_from_db()

        self.assertEqual(self.user.level, "director")

    def test_invalid_user_management_action(self):
        response = self.client.post(
            reverse("users"),
            {
                "username": self.user.username,
                "level": "director",
            }
        )

        self.assertContains(
            response,
            "Invalid action."
        )

        # Verify that the user was not deleted
        self.assertTrue(
            get_user_model().objects.filter(
                username=self.user.username
            ).exists()
        )

        # Verify that the user's level was not changed
        self.user.refresh_from_db()

        self.assertEqual(self.user.level, "staff")

class FeedbackTests(TestCase):

    def setUp(self):
        # Create a test user
        self.user = get_user_model().objects.create_user(
            username="testuser",
            email="testuser@example.com",
            password="test-password",
        )

    def test_authenticated_feedback(self):
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("contact"),
            {"feedback": "Test feedback from a user."},
            follow=True
        )

        self.assertRedirects(
            response, reverse("contact_success")
        )

        self.assertEqual(Feedback.objects.count(), 1)

        feedback = Feedback.objects.first()

        self.assertEqual(
            feedback.feedback, "Test feedback from a user."
        )
        self.assertEqual(feedback.user, self.user)

    def test_anonymous_feedback(self):
        response = self.client.post(
            reverse("contact"),
            {"feedback": "Test anonymous feedback."},
            follow=True
        )

        self.assertRedirects(
            response, reverse("contact_success")
        )

        self.assertEqual(Feedback.objects.count(), 1)

        feedback = Feedback.objects.first()

        self.assertEqual(
            feedback.feedback, "Test anonymous feedback."
        )
        self.assertIsNone(feedback.user)

    def test_empty_feedback(self):
        response = self.client.post(
            reverse("contact"),
            {"feedback": ""},
            follow=True
        )

        self.assertRedirects(response, reverse("contact"))

        self.assertContains(
            response,
            "Please enter feedback."
        )

        self.assertEqual(Feedback.objects.count(), 0)

    def test_whitespace_feedback(self):
        response = self.client.post(
            reverse("contact"),
            {"feedback": "     "},
            follow=True
        )

        self.assertRedirects(response, reverse("contact"))

        self.assertContains(
            response,
            "Please enter feedback."
        )

        self.assertEqual(Feedback.objects.count(), 0)

    def test_feedback_preserved_after_user_deletion(self):
        feedback = Feedback.objects.create(
            feedback="Test feedback before user deletion.",
            user=self.user
        )

        # Delete the user who submitted the feedback
        self.user.delete()

        # Verify that the feedback still exists
        self.assertEqual(Feedback.objects.count(), 1)

        feedback.refresh_from_db()

        self.assertIsNone(feedback.user)
        self.assertEqual(
            feedback.feedback,
            "Test feedback before user deletion."
        )
