# This file contains the functions for all the visuals/KPIs for the dashboard
import pandas as pd
import plotly.express as px
from django.db.models import Sum, Avg


# this is the horizontal bar chart
def generate_bar_chart(records, metric, title,
                       group_by="data_record__student_level"):

    # Get data for the selected metric
    bar_data = records.filter(
        metric__name=metric
    ).values(
        group_by,
        "value"
    )

    # Convert query results into a DataFrame
    df = pd.DataFrame(list(bar_data))

    # Return None if no data exists
    if df.empty:
        return None

    # Group and sum values
    df = df.groupby(group_by, as_index=False)["value"].sum()

    # Determine the x-axis label
    labels = {
        "data_record__student_level": "Student Level",
        "data_record__period_start": "Date",
    }

    # Generate bar chart
    fig = px.bar(
        df,
        x=group_by,
        y="value",
        color=group_by,
        title=title,
        labels={
            group_by: labels.get(group_by, group_by),
            "value": title
        }
    )

    fig.update_layout(
        height=250,
        showlegend=False,
        autosize=True,
        margin=dict(l=40, r=20, t=50, b=40)
    )

    return fig.to_html(
        full_html=False,
        include_plotlyjs="cdn"
    )

# this is the donut chart (pie chart with a middle hole)
def generate_donut_chart(records, metric, title,
                         group_by="data_record__student_level"):

    # Get data for the selected metric
    donut_data = records.filter(
        metric__name=metric
    ).values(
        group_by,
        "value"
    )

    # Convert query results into a DataFrame
    df = pd.DataFrame(list(donut_data))

    # Return None if no data exists
    if df.empty:
        return None

    # Group and sum values
    df = df.groupby(group_by, as_index=False)["value"].sum()

    # Return None if there is no positive total
    if df["value"].sum() <= 0 or (df["value"] < 0).any():
        return None

    # Generate donut chart
    fig = px.pie(
        df,
        names=group_by,
        values="value",
        title=title,
        hole=0.5
    )

    fig.update_traces(
        textposition="inside",
        textinfo="percent"
    )

    fig.update_layout(
        height=250,
        showlegend=True,
        autosize=True,
        legend=dict(
            orientation="h",
            x=0.5,
            xanchor="center",
            y=-0.1
        ),
        margin=dict(l=20, r=20, t=50, b=40)
    )

    return fig.to_html(
        full_html=False,
        include_plotlyjs="cdn"
    )

# this is the horizontal bar chart
def generate_horizontal_bar_chart(
        records, metric, title,
        group_by="data_record__student_level"):

    # Get data for the selected metric
    bar_data = records.filter(
        metric__name=metric
    ).values(
        group_by,
        "value"
    )

    # Convert query results into a DataFrame
    df = pd.DataFrame(list(bar_data))

    # Return None if no data exists
    if df.empty:
        return None

    # Group and sum values
    df = df.groupby(group_by, as_index=False)["value"].sum()

    # Determine the axis labels
    labels = {
        "data_record__student_level": "Student Level",
        "data_record__period_start": "Date",
    }

    # Generate horizontal bar chart
    fig = px.bar(
        df,
        x="value",
        y=group_by,
        color=group_by,
        orientation="h",
        title=title,
        labels={
            group_by: labels.get(group_by, group_by),
            "value": title
        }
    )

    fig.update_layout(
        height=250,
        showlegend=False,
        autosize=True,
        margin=dict(l=40, r=20, t=50, b=40)
    )

    return fig.to_html(
        full_html=False,
        include_plotlyjs="cdn"
    )

# this is the line chart
def generate_line_chart(
        records, metric, title,
        group_by="data_record__period_start",
        aggregation="sum"):

    # Get data for the selected metric
    line_data = records.filter(
        metric__name=metric
    ).values(
        group_by,
        "value"
    )

    # Convert query results into a DataFrame
    df = pd.DataFrame(list(line_data))

    # Return None if no data exists
    if df.empty:
        return None

    # Convert dates to datetime
    if group_by == "data_record__period_start":
        df[group_by] = pd.to_datetime(df[group_by])

    # Group and aggregate values
    if aggregation == "average":
        df = df.groupby(group_by, as_index=False)["value"].mean()
    else:
        df = df.groupby(group_by, as_index=False)["value"].sum()

    # Sort data chronologically
    df = df.sort_values(group_by)

    # Determine the axis labels
    labels = {
        "data_record__student_level": "Student Level",
        "data_record__period_start": "Date",
    }

    # Generate line chart
    fig = px.line(
        df,
        x=group_by,
        y="value",
        title=title,
        markers=True,
        labels={
            group_by: labels.get(group_by, group_by),
            "value": title
        }
    )

    fig.update_layout(
        height=250,
        showlegend=False,
        autosize=True,
        margin=dict(l=40, r=20, t=50, b=40)
    )

    return fig.to_html(
        full_html=False,
        include_plotlyjs="cdn"
    )

def generate_kpis(records, kpi_metrics, metrics):
    kpis = []

    for metric in kpi_metrics:

        # Retrieve records for the current metric
        metric_records = records.filter(metric__name=metric)

        # Calculate average for satisfaction, total for other metrics
        if metric == "student_satisfaction":
            value = metric_records.aggregate(
                result=Avg("value")
            )["result"]
        else:
            value = metric_records.aggregate(
                result=Sum("value")
            )["result"]

        # Create KPI dictionary
        kpis.append({
            "title": metrics.get(metric, metric),
            "value": value,
            "unit": METRIC_UNITS.get(metric, ""),
        })

    return kpis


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