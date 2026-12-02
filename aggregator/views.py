from django.shortcuts import render, redirect
from csv import DictReader
from json import loads
from aggregator.models import CSVFile, DataRecord, MetricValue, User, Office, Metric
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction
from datetime import datetime
from django.core.exceptions import PermissionDenied
from .visuals import *
from django.shortcuts import get_object_or_404

# Create your views here.
def home(request):
    return render(request, "aggregator/home.html")

def contact(request):
    if request.method == "POST":
        feedback = request.POST.get("feedback")

        # TODO: Save feedback to database or send email

        return redirect("contact_success")

    return render(request, "aggregator/contact.html")

def contact_success(request):
    return render(request, "aggregator/contact_success.html")

@login_required
def dashboard(request):

    # Determine whether the user can view other offices
    can_select_office = (
        request.user.level == "executive"
        or request.user.is_superuser
    )

    # Default to the user's own office
    selected_office = request.user.office
    offices = Office.objects.none()

    # Allow executives and superusers to select an office
    if can_select_office:
        offices = Office.objects.all().order_by("name")
        office_id = request.GET.get("office_id")

        if office_id:
            selected_office = get_object_or_404(
                Office,
                pk=office_id
            )

        elif not selected_office:
            selected_office = offices.first()

    # Get all metric values belonging to the selected office
    records = MetricValue.objects.none()
    office_name = ""

    if selected_office:
        office_name = selected_office.name

        records = MetricValue.objects.filter(
            data_record__csv_file__office=selected_office
        )
    # Get selected filters from dashboard.html
    student_level = request.GET.get("student_level")
    start_date = request.GET.get("start_date")
    end_date = request.GET.get("end_date")

    # Apply student level filter
    if student_level:
        records = records.filter(
            data_record__student_level=student_level
        )

    # Apply date filters
    if start_date and parse_date(start_date):
        records = records.filter(
            data_record__period_end__gte=parse_date(start_date)
        )

    if end_date and parse_date(end_date):
        records = records.filter(
            data_record__period_start__lte=parse_date(end_date)
        )

    # Get the dashboard configuration for the user's office
    dashboard_config = OFFICE_DASHBOARDS.get(office_name, {})
    metrics = OFFICE_METRICS.get(office_name, {})
    
    # Generate KPI cards
    kpis = generate_kpis(
        records,
        dashboard_config.get("kpis", []),
        metrics
    )

    # Get the metrics for each chart
    donut_metric = dashboard_config.get("donut")
    bar_metric = dashboard_config.get("bar")
    line_metric = dashboard_config.get("line")
    secondary_line_metric = dashboard_config.get("secondary_line")
    horizontal_bar_metric = dashboard_config.get("horizontal_bar")

    # Initialize visualizations
    first_chart = None
    line_chart = None
    secondary_line_chart = None
    horizontal_bar_chart = None

    # Generate donut or vertical bar chart
    if donut_metric:
        first_chart = generate_donut_chart(
            records,
            donut_metric,
            metrics.get(donut_metric, donut_metric)
        )

    elif bar_metric:
        first_chart = generate_bar_chart(
            records,
            bar_metric,
            metrics.get(bar_metric, bar_metric),
            group_by="data_record__period_start"
        )

    # Generate primary line chart
    if line_metric:
        line_chart = generate_line_chart(
            records,
            line_metric,
            metrics.get(line_metric, line_metric),
            aggregation="average" if line_metric == "student_satisfaction" else "sum"
        )

    # Generate secondary line chart
    if secondary_line_metric:
        secondary_line_chart = generate_line_chart(
            records,
            secondary_line_metric,
            metrics.get(secondary_line_metric, secondary_line_metric),
            aggregation="average" if secondary_line_metric == "student_satisfaction" else "sum"
        )

    # Determine grouping for horizontal bar chart
    group_by = "data_record__student_level"

    # Generate horizontal bar chart
    if horizontal_bar_metric:
        horizontal_bar_chart = generate_horizontal_bar_chart(
            records,
            horizontal_bar_metric,
            metrics.get(horizontal_bar_metric, horizontal_bar_metric),
            group_by=group_by
        )

    # Pass visualizations and filters to dashboard.html
    context = {
        "office_name": office_name,
        "can_select_office": can_select_office,
        "offices": offices,
        "selected_office": selected_office,
        "first_chart": first_chart,
        "line_chart": line_chart,
        "secondary_line_chart": secondary_line_chart,
        "horizontal_bar_chart": horizontal_bar_chart,
        "kpis": kpis,
        "student_level": student_level,
        "start_date": start_date,
        "end_date": end_date,
    }

    return render(
        request,
        "aggregator/dashboard.html",
        context
    )

@login_required
def data(request):

    if not request.user.is_superuser and request.user.level not in ["director", "executive"]:
        raise PermissionDenied

    if request.method == "POST":

        # Clear all data belonging to the user's office
        if request.POST.get("clear_data") == "true":

            if request.user.office:
                DataRecord.objects.filter(
                    csv_file__office=request.user.office
                ).delete()

                messages.success(
                    request,
                    "All office data has been cleared successfully."
                )
            else:
                messages.error(
                    request,
                    "You do not belong to an office."
                )

            return redirect("data")

        # Handle CSV file upload
        uploaded = request.FILES.get("csv_file")
        comment = request.POST.get("comment", "").strip()

        if uploaded:
            if not request.user.office:
                messages.error(
                    request,
                    "You do not belong to an office."
                )
                return redirect("data")

            try:
                records = process_upload(uploaded)
                # Check if all records belong to the user's office
                for record in records:
                    if record["office_name"] != request.user.office.name:
                        raise ValueError(
                            f"Invalid office: {record['office_name']}. "
                            f"You can only upload data for "
                            f"{request.user.office.name}."
        )

                if validate_data(records, request.user):
                    print("Data is valid!")

                    data_to_model(
                        records,
                        request.user,
                        uploaded.name,
                        comment
                    )
                    messages.success(
                        request, "Successfully uploaded data")
                else:
                    messages.error(
                        request,
                        "Upload failed. The file contains invalid data."
                    )

            except (ValueError, UnicodeDecodeError, KeyError) as e:
                messages.error(request, f"Upload error: {e}")

            return redirect("data")

    return render(request, "aggregator/data.html")

def upload_record(request):
    if request.user.office:
        office_name = request.user.office.name
    else:
        office_name = ""

    metrics = OFFICE_METRICS.get(office_name, {})

    if request.method == "POST":
        period_start = request.POST.get("period_start")
        period_end = request.POST.get("period_end")
        student_level = request.POST.get("student_level")
        metric = request.POST.get("metric")
        value = request.POST.get("value")
        comment = request.POST.get("comment", "").strip()

        # Check if metric belongs to the user's office
        if metric not in metrics:
            messages.error(request, "Invalid metric for your office.")
            return redirect("upload_record")

        # Automatically retrieve the corresponding unit
        unit = METRIC_UNITS[metric]

        records = [
            {
                "office_name": office_name,
                "period_start": period_start,
                "period_end": period_end,
                "student_level": student_level,
                "metric": metric,
                "value": value,
                "unit": unit,
            }
        ]

        try:
            # Validate the submitted data
            if not period_start or not period_end:
                raise ValueError("Both dates are required.")

            if parse_date(period_start) > parse_date(period_end):
                raise ValueError("Start date cannot be after end date.")

            if student_level not in ["graduate", "undergraduate"]:
                raise ValueError("Invalid student level.")

            if value is None or not value.strip():
                raise ValueError("A metric value is required.")

            if float(value) < 0:
                raise ValueError("Metric value cannot be negative.")

            # Save the record to the database
            data_to_model(
                records,
                request.user,
                "Manual Record",
                comment
            )

            messages.success(request, "Record uploaded successfully.")
            return redirect("upload_record")

        except (ValueError, TypeError, KeyError) as e:
            messages.error(request, f"Upload error: {e}")


    context = {
        "metrics": metrics,
    }
    return render(request, "aggregator/record.html", context)

@login_required
def office(request):
    if request.method == "POST":

         # Clear upload logs belonging to the user's office
        if request.POST.get("clear_logs") == "true":

            if request.user.office:
                CSVFile.objects.filter(
                    office=request.user.office
                ).update(is_hidden=True)

                messages.success(
                    request,
                    "All upload logs have been cleared successfully."
                )
            else:
                messages.error(
                    request,
                    "You do not belong to an office."
                )

            return redirect("office")

        if not request.user.is_superuser:
            messages.error(request, "Only administrators can assign users to an office.")
            return redirect("office")

        user_id = request.POST.get("user_id", "")
        office_id = request.POST.get("office_id", "")
        if not user_id.isdecimal() or not office_id.isdecimal():
            messages.error(request, "Choose a valid user and office.")
        else:
            account = User.objects.filter(pk=int(user_id)).first()
            selected_office = Office.objects.filter(pk=int(office_id)).first()

            if account is None or selected_office is None:
                messages.error(request, "The selected user or office could not be found.")
            else:
                account.office = selected_office
                account.save(update_fields=["office"])
                messages.success(
                    request,
                    f"{account.username} was assigned to {selected_office.name}.",
                )
                return redirect("office")

    # Retrieve office members and upload logs
    members = User.objects.none()
    logs = CSVFile.objects.none()

    if request.user.office:
        members = User.objects.filter(
            office=request.user.office
        )

        logs = CSVFile.objects.filter(
            office=request.user.office, is_hidden=False
        ).select_related("user").order_by("-uploaded_at")

    context = {
        "members": members,
        "logs": logs,
    }

    if request.user.is_superuser:
        context.update({
            "assignable_users": User.objects.all().order_by("username"),
            "offices": Office.objects.all().order_by("name"),
        })

    return render(request, "aggregator/office.html", context)

def login(request):
    return render(request, "accounts/login.html")

@login_required
def users(request):
    if not request.user.is_superuser and request.user.level != "executive":
        raise PermissionDenied

    # deal with user deletion or level editing if submit was pressed
    if request.method == "POST":
        action = request.POST.get("action")
        username = request.POST.get("username")
        level = request.POST.get("level")

        try:
            account = User.objects.get(username=username)

            if action == "delete":
                account.delete()
                messages.success(request, "User deleted successfully.")

            elif action == "edit":
                if level in ["staff", "director", "executive"]:
                    account.level = level
                    account.save()
                    messages.success(request, "User level updated successfully.")
                else:
                    messages.error(request, "Invalid user level.")

            else:
                messages.error(request, "Invalid action.")

        except User.DoesNotExist:
            messages.error(request, "User not found.")

    # get the criteria to sort the users by
    sort_by = request.GET.get("sort", "username")
    sort_options = {
        "name": "username",
        "email": "email",
        "office": "office__name",
        "level": "level",
    }

    # sort the users, default is username
    order = sort_options.get(sort_by, "username")

    all_users = User.objects.all().order_by(order)

    return render(request, "aggregator/users.html", {"users": all_users})


# function to process the data upload
def process_upload(uploaded):
    content = uploaded.read().decode("utf-8-sig")

    # get a list of dictionaries from a CSV, if that was the file type
    if uploaded.name.lower().endswith(".csv"):
        reader = DictReader(content.splitlines())
        return list(reader)

    # get a list of dictionaries from a JSON, if that was the file type
    elif uploaded.name.lower().endswith(".json"):
        data = loads(content)
        return data

    else:
        raise ValueError("Unsupported file type")
    

"""
def TEST_setup_models(user):
    #this function is only used to setup tables in order to test data validation
    #use `python manage.py flush` before this to clear all data

    #create office and assign to logged in user
    new_office = Office(name = "Retriever Essentials")
    new_office.save()
    user.office = new_office
    user.save()

    users_office = user.office

    #create metrics and assign to user's  office
    metrics_to_add = ["record_id","office_id","office_name","period_start","period_end","student_level","metric","value","unit"]
    for metric_o_o in metrics_to_add:
        new_metric = Metric(name=metric_o_o)
        new_metric.save()
        new_metric.offices.set([users_office])


#TODO make it so the standard columns (record_id, office_id, etc) aren't treated as office specific metrics.
#TODO essentially only check if the value in the metric column matches a metric in that office

#TODO the current way this validates is not correct
"""

@transaction.atomic
def data_to_model(data, user, filename, comment=""):
    #this function should only be called if data is already validated

    # Create CSV file object
    new_file = CSVFile(
        filename=filename,
        office=user.office,
        user=user,
        comment=comment
    )
    new_file.save()

    # Retrieve office metrics once
    office_metrics = {
        metric.name: metric
        for metric in user.office.metrics.all()
    }

    for record in data:

        # skip records with empty metric values
        if record["value"] is None or str(record["value"]).strip() == "":
            continue

        # Create data record
        new_record = DataRecord(
            period_start = parse_date(record["period_start"]),
            period_end = parse_date(record["period_end"]),
            student_level=record["student_level"],
            csv_file=new_file
        )
        new_record.save()

        # Retrieve corresponding metric
        assign_metric = office_metrics[record["metric"]]

        # Create metric value
        new_value = MetricValue(
            value=float(record["value"]),
            unit=record["unit"],
            data_record=new_record,
            metric=assign_metric
        )
        new_value.save()

    print(new_file.filename + " saved!")

#####################################################################
# HELPER FUNCTIONS
def parse_date(value):
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return datetime.strptime(value, "%m/%d/%Y").date()

def validate_data(data, user):
    if not user.office:
        return False

    required_columns = [
        "record_id",
        "office_id",
        "office_name",
        "period_start",
        "period_end",
        "student_level",
        "metric",
        "value",
        "unit"
    ]

    office_metrics = list(
        user.office.metrics.values_list("name", flat=True)
    )

    for record in data:

        # Validate required columns
        for column in required_columns:
            if column not in record:
                print("INVALID DATA. Missing column:", column)
                return False

        # Validate office
        if record["office_name"] != user.office.name:
            print("INVALID DATA. Incorrect office")
            return False

        # Validate metric
        print(record["metric"])
        if record["metric"] not in office_metrics:
            print("INVALID DATA. Incorrect metric")
            return False

        # Validate unit
        if record["unit"] != METRIC_UNITS.get(record["metric"]):
            print("INVALID DATA. Incorrect unit")
            return False

    return True

######################################################################
# SETUP FUNCTIONS
# run this function in python manage.py shell after running from aggregator.views import setup_office_metrics in shell
def setup_office_metrics():
    for office_name, metrics in OFFICE_METRICS.items():

        # Create office if it doesn't exist
        office, created = Office.objects.get_or_create(
            name=office_name
        )

        # Create metrics and associate them with the office
        for metric_name in metrics:
            metric, created = Metric.objects.get_or_create(
                name=metric_name
            )

            metric.offices.add(office)


##############################################################
# CONSTANTS
# used to show metrics for the individual data upload
OFFICE_METRICS = {
    "Retriever Essentials": {
        "service_interactions": "Service Interactions",
        "unique_students": "Unique Students",
        "referrals_made": "Referrals Made",
        "food_distributed_lb": "Food Distributed (lb)",
    },

    "Retriever CARE": {
        "students_assisted": "Students Assisted",
        "care_referrals_received": "CARE Referrals Received",
        "case_management_meetings": "Case Management Meetings",
        "cases_resolved": "Cases Resolved",
    },

    "Pride Center": {
        "center_visits": "Center Visits",
        "event_attendance": "Event Attendance",
        "lgbtq_programs_hosted": "LGBTQ+ Programs Hosted",
        "student_satisfaction": "Student Satisfaction",
    },

    "Mosaic Center": {
        "center_visits": "Center Visits",
        "cultural_programs_hosted": "Cultural Programs Hosted",
        "event_attendance": "Event Attendance",
        "diversity_and_inclusion_workshops": "Diversity and Inclusion Workshops",
    },

    "Graduate Student Life": {
        "graduate_student_participation": "Graduate Student Participation",
        "professional_development_workshops": "Professional Development Workshops",
        "graduate_student_events_hosted": "Graduate Student Events Hosted",
        "student_satisfaction": "Student Satisfaction",
    },
}

# used to show a metric's corresponding units for the individual data upload
METRIC_UNITS = {
    # Retriever Essentials
    "service_interactions": "interactions",
    "unique_students": "students",
    "referrals_made": "referrals",
    "food_distributed_lb": "lb",

    # Retriever CARE
    "students_assisted": "students",
    "care_referrals_received": "referrals",
    "case_management_meetings": "meetings",
    "cases_resolved": "cases",

    # Pride Center
    "center_visits": "visits",
    "event_attendance": "attendees",
    "lgbtq_programs_hosted": "programs",
    "student_satisfaction": "percentage",

    # Mosaic Center
    "cultural_programs_hosted": "programs",
    "diversity_and_inclusion_workshops": "workshops",

    # Graduate Student Life
    "graduate_student_participation": "students",
    "professional_development_workshops": "workshops",
    "graduate_student_events_hosted": "events",
}

# used to determine which KPIs and visuals are shown
OFFICE_DASHBOARDS = {
    "Retriever Essentials": {
        "kpis": [
            "service_interactions",
            "referrals_made",
            "food_distributed_lb",
        ],
        "donut": "service_interactions",
        "bar": None,
        "line": "unique_students",
        "secondary_line": "food_distributed_lb",
        "horizontal_bar": "referrals_made",
    },

    "Retriever CARE": {
        "kpis": [
            "students_assisted",
            "care_referrals_received",
            "cases_resolved",
        ],
        "donut": "students_assisted",
        "bar": None,
        "line": "care_referrals_received",
        "secondary_line": "cases_resolved",
        "horizontal_bar": "case_management_meetings",
    },

    "Pride Center": {
        "kpis": [
            "center_visits",
            "event_attendance",
            "student_satisfaction",
        ],
        "donut": "center_visits",
        "bar": None,
        "line": "event_attendance",
        "secondary_line": "student_satisfaction",
        "horizontal_bar": "lgbtq_programs_hosted",
    },

    "Mosaic Center": {
        "kpis": [
            "center_visits",
            "event_attendance",
            "cultural_programs_hosted",
        ],
        "donut": "center_visits",
        "bar": None,
        "line": "event_attendance",
        "secondary_line": "cultural_programs_hosted",
        "horizontal_bar": "diversity_and_inclusion_workshops",
    },

    "Graduate Student Life": {
        "kpis": [
            "graduate_student_participation",
            "graduate_student_events_hosted",
            "student_satisfaction",
        ],
        "donut": None,
        "bar": "graduate_student_events_hosted",
        "line": "graduate_student_participation",
        "secondary_line": "student_satisfaction",
        "horizontal_bar": "professional_development_workshops",
    },
}