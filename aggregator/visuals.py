# This file contains the functions for all the visuals/KPIs for the dashboard
import pandas as pd
import plotly.express as px

# this is the horizontal bar chart
def generate_bar_chart(records):

    # Get service interaction data
    bar_data = records.filter(
        metric__name="service_interactions"
    ).values(
        "data_record__student_level",
        "value"
    )

    # Convert query results into a DataFrame
    df = pd.DataFrame(list(bar_data))

    # Return None if no data exists
    if df.empty:
        return None

    # Generate bar chart
    fig = px.bar(
        df,
        x="data_record__student_level",
        y="value",
        color="data_record__student_level",
        title="Service Interactions",
        labels={
            "data_record__student_level": "Student Level",
            "value": "Interactions"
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