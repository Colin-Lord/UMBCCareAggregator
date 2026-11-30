from django.shortcuts import render, redirect
from csv import DictReader
from json import loads
from aggregator.models import CSVFile, DataRecord, MetricValue, User, Office, Metric
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction
from datetime import datetime
from .visuals import *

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

    # Get all metric values belonging to the user's office
    records = MetricValue.objects.none()

    if request.user.office:
        records = MetricValue.objects.filter(
            data_record__csv_file__office=request.user.office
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
    if start_date:
        records = records.filter(
            data_record__period_start__gte=parse_date(start_date)
        )

    if end_date:
        records = records.filter(
            data_record__period_end__lte=parse_date(end_date)
        )

    # Generate visualizations
    bar_chart = generate_bar_chart(records)

    context = {
        "bar_chart": bar_chart,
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
    if request.method == "POST":
        uploaded = request.FILES.get("csv_file")

        if uploaded:
            try:
                records = process_upload(uploaded)
                if validate_data(records, request.user): #validate data
                    print("Data is valid!")

                    #TODO Convert data into models on the database if valid
                    data_to_model(records, request.user, uploaded.name)
                    

            # TODO: make this code display an error message on the Data page
            except (ValueError, UnicodeDecodeError) as e:
                print(f"Upload error: {e}")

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

        # Check if metric belongs to the user's office
        if metric not in metrics:
            messages.error(request, "Invalid metric for your office.")
            return redirect("upload_record")

        # Automatically retrieve the corresponding unit
        unit = METRIC_UNITS[metric]

    context = {
        "metrics": metrics,
    }
    return render(request, "aggregator/record.html", context)

@login_required
def office(request):
    if request.method == "POST":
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

    members = User.objects.filter(office=request.user.office)
    context = {"members": members}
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
                if level in ["staff", "director", "admin"]:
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
def data_to_model(data, user, filename):
    #this function should only be called if data is already validated

    # Create CSV file object
    new_file = CSVFile(
        filename=filename,
        office=user.office,
        user=user
    )
    new_file.save()

    # Retrieve office metrics once
    office_metrics = {
        metric.name: metric
        for metric in user.office.metrics.all()
    }

    for record in data:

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