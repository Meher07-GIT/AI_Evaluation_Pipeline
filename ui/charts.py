"""NOIRÉ Editorial & Semantic Plotly visualizations (zero pie charts, >=20px titles, >=14px labels)."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from ui.theme import get_active_theme_name, get_theme_tokens, get_type_scale

FONT_FAMILY = '"Satoshi", "Inter", "Segoe UI", system-ui, sans-serif'
TITLE_FONT = '"Boska", Georgia, "Times New Roman", serif'


def _base_layout(fig: go.Figure, title: str, *, height: int = 340, show_legend: bool = True, top_margin: int = 72) -> go.Figure:
    t = get_theme_tokens()
    sc = get_type_scale()
    tpl = "plotly_dark" if get_active_theme_name() == "dark" else "plotly_white"
    fig.update_layout(
        template=tpl,
        autosize=True,
        height=height,
        title=dict(
            text=title,
            x=0.0,
            xanchor="left",
            y=0.96,
            font=dict(size=sc["chart_title"], color=t["text"], family=TITLE_FONT),
        ),
        paper_bgcolor=t["surface"],
        plot_bgcolor=t["surface"],
        font=dict(color=t["text"], size=sc["chart_label"], family=FONT_FAMILY),
        margin=dict(l=24, r=48, t=top_margin, b=82 if show_legend else 48),
        showlegend=show_legend,
        legend=dict(
            orientation="h",
            yanchor="top",
            y=-0.22,
            xanchor="left",
            x=0.0,
            font=dict(size=sc["chart_label"], color=t["text"], family=FONT_FAMILY),
        ),
        xaxis=dict(
            gridcolor=t["border"],
            linecolor=t["border"],
            zerolinecolor=t["border"],
            tickfont=dict(size=sc["chart_label"], color=t["text"]),
            title_font=dict(size=sc["chart_label"], color=t["muted"]),
        ),
        yaxis=dict(
            gridcolor=t["border"],
            linecolor=t["border"],
            zerolinecolor=t["border"],
            tickfont=dict(size=sc["chart_label"], color=t["text"]),
            title_font=dict(size=sc["chart_label"], color=t["muted"]),
            automargin=True,
        ),
    )
    return fig


def verified_accuracy_hbar(summary_df: pd.DataFrame) -> go.Figure | None:
    """1. Horizontal bar chart of Verified Accuracy (%) strictly for models with verified items."""
    t = get_theme_tokens()
    rows = []
    for _, r in summary_df.iterrows():
        denom = int(r["verified_correct"]) + int(r["verified_incorrect"])
        if denom > 0:
            rows.append(
                {
                    "model": r["model_display_name"],
                    "acc": int(r["verified_correct"]) / denom * 100.0,
                    "label": f"{int(r['verified_correct'])}/{denom} ({int(r['verified_correct']) / denom * 100:.0f}%)",
                }
            )
    if not rows:
        return None
    pdf = pd.DataFrame(rows)
    fig = go.Figure(
        go.Bar(
            y=pdf["model"],
            x=pdf["acc"],
            orientation="h",
            marker_color=t["accent"],
            text=pdf["label"],
            textposition="outside",
            textfont=dict(size=14, color=t["text"]),
        )
    )
    fig.update_traces(cliponaxis=False)
    fig.update_layout(xaxis_title="Verified accuracy (%)", xaxis_range=[0, 100])
    return _base_layout(fig, "Verified Accuracy Comparison", height=max(260, 140 + 58 * len(pdf)), show_legend=False, top_margin=64)


def latency_hbar(summary_df: pd.DataFrame) -> go.Figure:
    """2. Horizontal bar chart showing actual average response time in seconds."""
    t = get_theme_tokens()
    plot_df = summary_df.dropna(subset=["avg_latency_ms"]).copy()
    plot_df["avg_s"] = plot_df["avg_latency_ms"] / 1000.0
    max_s = float(plot_df["avg_s"].max()) if not plot_df.empty else 1.0
    fig = go.Figure(
        go.Bar(
            y=plot_df["model_display_name"],
            x=plot_df["avg_s"],
            orientation="h",
            marker_color=t["accent_deep"] if get_active_theme_name() == "light" else t["accent"],
            text=[f"{v:.2f} s" for v in plot_df["avg_s"]],
            textposition="outside",
            textfont=dict(size=14, color=t["text"]),
        )
    )
    fig.update_layout(xaxis_title="Average response time (seconds)", xaxis_range=[0, max(1.0, max_s * 1.28)])
    return _base_layout(fig, "Average Response Time", height=max(260, 140 + 58 * len(plot_df)), show_legend=False, top_margin=64)


def correctness_stacked_hbar(summary_df: pd.DataFrame) -> go.Figure:
    """3. Answer Distribution — horizontal stacked bar separating every response state."""
    t = get_theme_tokens()
    unv_color = "#6B655A" if get_active_theme_name() == "dark" else "#A39C8F"
    fail_color = "#A65A4E" if get_active_theme_name() == "dark" else "#823D32"
    fig = go.Figure()
    for col, label, color in [
        ("verified_correct", "Verified Correct", "#52734E"),
        ("verified_incorrect", "Verified Incorrect", "#944A3F"),
        ("reference_match", "Reference Match", "#6E8B6A"),
        ("partial_match", "Partial Match", "#B9966A"),
        ("unverified", "Unverified", unv_color),
        ("incomplete", "Incomplete", "#DEC098"),
        ("failed", "Failed", fail_color),
    ]:
        vals = summary_df[col].tolist() if col in summary_df.columns else [0] * len(summary_df)
        fig.add_trace(
            go.Bar(
                name=label,
                y=summary_df["model_display_name"],
                x=vals,
                orientation="h",
                marker_color=color,
                text=[str(int(v)) if v > 0 else "" for v in vals],
                textposition="inside",
                insidetextanchor="middle",
                textfont=dict(size=14, color="#0D0C0A" if label in ("Incomplete", "Partial Match") else "#FFFFFF"),
            )
        )
    fig.update_layout(barmode="stack", xaxis_title="Number of responses")
    return _base_layout(fig, "Answer Distribution", height=max(290, 165 + 60 * len(summary_df)), show_legend=True)


def render_coverage_progress_bars(summary_df: pd.DataFrame) -> None:
    """4. Individual per-model verification coverage bars (0-100%, zero grey block)."""
    st.markdown('<h3 style="font-size:20px;margin:0.8rem 0 0.5rem 0;">Answers We Could Verify (Coverage)</h3>', unsafe_allow_html=True)
    for _, r in summary_df.iterrows():
        verified = int(r["verified_correct"]) + int(r["verified_incorrect"])
        planned = int(r.get("planned_total", verified))
        pct = (verified / planned * 100.0) if planned > 0 else 0.0
        left, right = st.columns([3.2, 1.5])
        with left:
            st.markdown(f"**{r['model_display_name']}**")
            st.progress(min(1.0, max(0.0, pct / 100.0)))
        with right:
            st.markdown(f"<div style='padding-top:1.45rem;font-size:15px;'><strong>{verified} of {planned}</strong> ({pct:.0f}%)</div>", unsafe_allow_html=True)


def completion_rate_hbar(summary_df: pd.DataFrame) -> go.Figure:
    """5. Request Completion Rate — complete responses / attempted requests."""
    t = get_theme_tokens()
    fig = go.Figure(
        go.Bar(
            y=summary_df["model_display_name"],
            x=summary_df["completion_rate_pct"],
            orientation="h",
            marker_color=t["accent"],
            text=[f"{v:.0f}%" for v in summary_df["completion_rate_pct"]],
            textposition="outside",
            textfont=dict(size=14, color=t["text"]),
        )
    )
    fig.update_traces(cliponaxis=False)
    fig.update_layout(xaxis_title="Requests completed (%)", xaxis_range=[0, 100])
    return _base_layout(fig, "Request Completion Rate", height=max(260, 140 + 58 * len(summary_df)), show_legend=False, top_margin=64)


def reliability_hbar(summary_df: pd.DataFrame) -> go.Figure:
    """Reliability Breakdown — Completed vs Incomplete Generation vs Failed."""
    t = get_theme_tokens()
    fig = go.Figure()
    for col, label, color in [
        ("completed_ok", "Completed", t["ok_fg"]),
        ("incomplete", "Incomplete Generation", t["warn_fg"]),
        ("failed", "Failed Requests", t["err_fg"]),
    ]:
        vals = summary_df[col].tolist() if col in summary_df.columns else [0] * len(summary_df)
        fig.add_trace(
            go.Bar(
                name=label,
                y=summary_df["model_display_name"],
                x=vals,
                orientation="h",
                marker_color=color,
                text=[str(int(v)) if v > 0 else "" for v in vals],
                textposition="inside",
                textfont=dict(size=14, color="#FFFFFF" if label != "Incomplete Generation" else "#18181B"),
            )
        )
    fig.update_layout(barmode="group", xaxis_title="Number of requests")
    return _base_layout(fig, "Reliability Breakdown", height=max(290, 165 + 64 * len(summary_df)), show_legend=True)


def category_grouped_bar(cat_df: pd.DataFrame) -> go.Figure:
    """6. Grouped bar chart comparing model verified accuracy across categories."""
    is_dark = get_active_theme_name() == "dark"
    palette = ["#B9966A", "#C9C0B2", "#6E8B6A", "#A65A4E"] if is_dark else ["#1A1813", "#B9966A", "#6E8B6A", "#6B655A"]
    fig = go.Figure()
    for idx, m in enumerate(sorted(cat_df["model_display_name"].unique().tolist())):
        sub = cat_df[cat_df["model_display_name"] == m]
        fig.add_trace(
            go.Bar(
                name=m,
                x=sub["category"],
                y=sub["accuracy_pct"],
                marker_color=palette[idx % len(palette)],
                text=[f"{v:.0f}%" for v in sub["accuracy_pct"]],
                textposition="outside",
                textfont=dict(size=14),
            )
        )
    fig.update_traces(cliponaxis=False)
    fig.update_layout(barmode="group", yaxis_title="Verified accuracy (%)", yaxis_range=[0, 100])
    return _base_layout(fig, "Category Performance (Verified Questions)", height=360, show_legend=True)


def question_heatmap(df: pd.DataFrame) -> go.Figure:
    """7. Question-Level Performance Heatmap (rows = questions, columns = models)."""
    t = get_theme_tokens()
    code_map = {
        "Verified Correct": (1.0, "Correct"),
        "Matches Provided Reference": (0.8, "Ref Match"),
        "Reference Match": (0.8, "Ref Match"),
        "Evidence Supported": (0.75, "Evidence"),
        "Partial Match": (0.55, "Partial"),
        "AI-Assessed": (0.55, "AI Judge"),
        "Reference Mismatch": (0.4, "Ref Issue"),
        "Unverified": (0.35, "Unverified"),
        "Pending Review": (0.35, "Pending"),
        "Incomplete Generation": (0.2, "Incomplete"),
        "Request Failed": (0.1, "Failed"),
        "Evidence Conflict": (0.05, "Conflict"),
        "Verified Incorrect": (0.0, "Incorrect"),
    }
    models = sorted(df["model_display_name"].dropna().unique().tolist())
    q_ids = df["question_id"].dropna().unique().tolist()
    z_vals, txt_vals = [], []
    for qid in q_ids:
        zr, tr = [], []
        sub = df[df["question_id"] == qid]
        for m in models:
            mr = sub[sub["model_display_name"] == m]
            if mr.empty:
                zr.append(None)
                tr.append("—")
            else:
                st_v = str(mr.iloc[0].get("display_status") or mr.iloc[0].get("verification_status") or "Unverified")
                num, lbl = code_map.get(st_v, (0.35, st_v[:10]))
                zr.append(num)
                tr.append(lbl)
        z_vals.append(zr)
        txt_vals.append(tr)
    colorscale = [[0.0, t["err_fg"]], [0.2, t["warn_fg"]], [0.4, "#8E878A"], [0.75, t["accent"]], [1.0, t["ok_fg"]]]
    fig = go.Figure(
        data=go.Heatmap(
            z=z_vals,
            x=models,
            y=q_ids,
            text=txt_vals,
            texttemplate="%{text}",
            textfont=dict(size=14, color="#FFFFFF"),
            colorscale=colorscale,
            zmin=0.0,
            zmax=1.0,
            showscale=False,
            xgap=3,
            ygap=3,
        )
    )
    fig.update_yaxes(autorange="reversed")
    return _base_layout(fig, "Question-Level Performance", height=max(260, 130 + 48 * len(q_ids)), show_legend=False, top_margin=64)


def historical_trend_line(trends_df: pd.DataFrame) -> go.Figure:
    """8. Historical Verified Accuracy line chart (strictly when >=2 comparable runs exist)."""
    t = get_theme_tokens()
    fig = go.Figure(
        go.Scatter(
            x=trends_df["label"],
            y=trends_df["accuracy_pct"],
            mode="lines+markers+text",
            text=[f"{v:.0f}%" for v in trends_df["accuracy_pct"]],
            textposition="top center",
            line=dict(color=t["accent"], width=3),
            marker=dict(size=9, color=t["accent"]),
            textfont=dict(size=14, color=t["text"]),
        )
    )
    fig.update_traces(cliponaxis=False)
    fig.update_layout(yaxis_title="Verified accuracy (%)", yaxis_range=[0, 100])
    return _base_layout(fig, "Historical Verified Accuracy", height=320, show_legend=False, top_margin=64)
