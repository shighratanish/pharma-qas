"""Plotly figures for the active quality workspace."""

import plotly.express as px

PASS_FAIL = {"Pass": "#237b64", "Fail": "#c84750"}
STATUS = {"High": "#c84750", "Medium": "#c38329", "Low": "#61869d", "None": "#237b64", "Unclear": "#8c99aa",
          "Pass": "#237b64", "Reject": "#c84750", "Manual Review": "#c38329"}


def style(fig):
    fig.update_layout(
        height=330, margin=dict(l=18, r=18, t=55, b=20),
        font=dict(family="system-ui, sans-serif"),
        legend=dict(orientation="h", y=-0.23, title_text=""),
    )
    return fig


def pass_fail_pie(summary):
    return style(px.pie(names=["Pass", "Fail"], values=[summary["passed"], summary["failed"]],
                        color=["Pass", "Fail"], color_discrete_map=PASS_FAIL, hole=0.67,
                        title="Recorded pass and fail"))


def parameter_distribution(df, column, valid_range, title):
    fig = px.histogram(df, x=column, color="Result", color_discrete_map=PASS_FAIL,
                       title=title, nbins=24, barmode="overlay", opacity=0.72,
                       category_orders={"Result": ["Pass", "Fail"]})
    fig.update_yaxes(title="Batches")
    for edge in valid_range:
        fig.add_vline(x=edge, line_dash="dash", line_color="#8196a6")
    return style(fig)


def parameter_trend(df, column, limits):
    fig = px.line(df, x="Batch No", y=column, title=f"{column} by CSV row order", markers=True,
                  hover_data=["Result"], color_discrete_sequence=["#237b85"])
    fig.add_hrect(y0=limits[0], y1=limits[1], line_width=0, fillcolor="#237b64", opacity=0.13)
    fig.update_xaxes(type="category", nticks=12, title="Batch")
    return style(fig)


def counts_chart(counts, title, axis="Batches", colors=None):
    labels, values = list(counts), list(counts.values())
    fig = px.bar(x=values, y=labels, orientation="h", color=labels, text=values,
                 labels={"x": axis, "y": "", "color": ""}, title=title,
                 color_discrete_map=colors or {}, color_discrete_sequence=["#237b85"])
    fig.update_layout(showlegend=False, yaxis=dict(autorange="reversed"))
    return style(fig)


def failure_category_breakdown(category_counts):
    return counts_chart(category_counts, "Manufacturing incident categories")


def correlation(df, columns):
    fig = px.imshow(df[columns].corr(), zmin=-1, zmax=1, color_continuous_scale="RdBu",
                    text_auto=".2f", title="Manufacturing parameter correlation")
    return style(fig)


def batch_summary_cards(summary):
    return {
        "Total batches": summary["total_batches"],
        "Recorded passed": summary["passed"],
        "Recorded failed": summary["failed"],
        "Recorded pass rate": f"{summary['pass_pct']:g}%",
        "Recorded fail rate": f"{summary['fail_pct']:g}%",
    }
