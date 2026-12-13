"""Screen 7: Progress Analytics & Session History backed by real SQLite data."""

from __future__ import annotations

import html

import plotly.graph_objects as go
import streamlit as st

from src.db.models import User
from src.db.repositories import ReportRepository, SessionRepository
from src.services.analytics_service import AnalyticsService, UserProgressSummary
from src.services.sample_data import SAMPLE_REPORT, SAMPLE_SESSIONS
from src.ui.components import render_page_header, render_sample_banner, render_status_badge


def render_analytics_page(
    user: User,
    session_repo: SessionRepository,
    report_repo: ReportRepository | None = None,
) -> None:
    """Render real cross-session progress analytics, comparison tools, and session history."""
    render_page_header(
        "07",
        "PROGRESS ANALYTICS & HISTORY",
        "Track real rubric trends across evaluated interviews, compare sessions, and revisit archived reports.",
    )

    resolved_report_repo = report_repo or ReportRepository(session_repo._db_path)
    analytics_service = AnalyticsService(session_repo=session_repo, report_repo=resolved_report_repo)
    progress = analytics_service.compute_user_progress(user.id)

    if progress.total_sessions == 0:
        _render_sample_analytics_preview()
        return

    _render_kpi_strip(progress)
    st.markdown('<hr class="swiss-rule">', unsafe_allow_html=True)

    if progress.evaluated_completed_count == 0:
        st.markdown(
            f"""
            <div class="swiss-card-muted" style="margin-bottom:1.25rem;">
                <div class="swiss-kicker">NO EVALUATED COMPLETED SESSIONS YET</div>
                <p class="swiss-body" style="margin:0;">
                    You have {progress.total_sessions} recorded session(s), but none are both completed and evaluated yet.
                    Incomplete or unevaluated sessions are excluded from progress charts so averages are never distorted.
                    Open any session below to complete or evaluate your responses.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        _render_core_charts(progress)
        st.markdown('<hr class="swiss-rule">', unsafe_allow_html=True)
        _render_criteria_progress_and_insights(progress)
        st.markdown('<hr class="swiss-rule">', unsafe_allow_html=True)
        _render_session_comparison_section(progress, analytics_service)
        st.markdown('<hr class="swiss-rule">', unsafe_allow_html=True)
        _render_distribution_and_speech_charts(progress)
        st.markdown('<hr class="swiss-rule">', unsafe_allow_html=True)

    _render_session_history(progress)


def _render_kpi_strip(progress: UserProgressSummary) -> None:
    mean_txt = (
        f"{progress.mean_overall_score:.2f} / 5.0"
        if progress.mean_overall_score is not None
        else "Pending"
    )
    delta_txt = (
        f"{progress.overall_improvement_delta:+.2f}"
        if progress.overall_improvement_delta is not None
        else "Need 2+ Reports"
    )
    pending_total = progress.awaiting_evaluation_count + progress.incomplete_count

    m1, m2, m3, m4 = st.columns(4, gap="medium")
    with m1:
        st.metric(
            "EVALUATED SESSIONS",
            f"{progress.evaluated_completed_count} / {progress.completed_sessions} completed",
        )
    with m2:
        st.metric("MEAN RUBRIC SCORE", mean_txt)
    with m3:
        st.metric("FIRST TO LATEST DELTA", delta_txt)
    with m4:
        st.metric("PENDING / INCOMPLETE", str(pending_total))


def _render_core_charts(progress: UserProgressSummary) -> None:
    c_trend, c_crit = st.columns(2, gap="large")

    with c_trend:
        st.markdown('<div class="swiss-kicker">OVERALL PERFORMANCE TREND (EVALUATED ONLY)</div>', unsafe_allow_html=True)
        labels = [pt.label for pt in progress.trend_points]
        scores = [pt.overall_score for pt in progress.trend_points]
        fig_trend = go.Figure()
        fig_trend.add_trace(
            go.Scatter(
                x=labels,
                y=scores,
                mode="lines+markers",
                line={"color": "#000000", "width": 2.5},
                marker={
                    "size": [10] * (max(0, len(scores) - 1)) + ([13] if scores else []),
                    "color": ["#000000"] * (max(0, len(scores) - 1)) + (["#FF3000"] if scores else []),
                    "symbol": "square",
                },
                name="Overall Score",
            )
        )
        fig_trend.update_layout(
            plot_bgcolor="#FFFFFF",
            paper_bgcolor="#FFFFFF",
            font={"family": "Inter, sans-serif", "color": "#000000", "size": 12},
            margin={"l": 40, "r": 20, "t": 20, "b": 40},
            yaxis={"range": [0, 5.2], "gridcolor": "#E5E5E5", "linecolor": "#000000", "linewidth": 1.5},
            xaxis={"gridcolor": "#F2F2F2", "linecolor": "#000000", "linewidth": 1.5},
            showlegend=False,
            height=300,
        )
        st.plotly_chart(fig_trend, use_container_width=True, config={"displayModeBar": False})
        if len(progress.trend_points) == 1:
            st.caption("One evaluated session recorded so far. Complete a second evaluated session to plot progression deltas.")

    with c_crit:
        st.markdown('<div class="swiss-kicker">SIX-CRITERIA MEAN PROFILE (REAL SESSIONS)</div>', unsafe_allow_html=True)
        criteria_names = [cp.criterion for cp in progress.criteria_progress]
        criteria_vals = [cp.mean_score for cp in progress.criteria_progress]
        min_val = min(criteria_vals) if criteria_vals else 0.0
        bar_colors = ["#FF3000" if v == min_val else "#000000" for v in criteria_vals]

        fig_bar = go.Figure(
            go.Bar(
                x=criteria_vals,
                y=criteria_names,
                orientation="h",
                marker={"color": bar_colors},
                text=[f"{v:.2f}" for v in criteria_vals],
                textposition="outside",
            )
        )
        fig_bar.update_layout(
            plot_bgcolor="#FFFFFF",
            paper_bgcolor="#FFFFFF",
            font={"family": "Inter, sans-serif", "color": "#000000", "size": 12},
            margin={"l": 150, "r": 30, "t": 20, "b": 40},
            xaxis={"range": [0, 5.4], "gridcolor": "#E5E5E5", "linecolor": "#000000", "linewidth": 1.5},
            yaxis={"autorange": "reversed", "linecolor": "#000000", "linewidth": 1.5},
            showlegend=False,
            height=300,
        )
        st.plotly_chart(fig_bar, use_container_width=True, config={"displayModeBar": False})
        st.caption("Lowest-scoring criterion mean is marked in Swiss Red (#FF3000) for targeted practice.")


def _render_criteria_progress_and_insights(progress: UserProgressSummary) -> None:
    col_tbl, col_insights = st.columns([7, 5], gap="large")
    with col_tbl:
        st.markdown('<div class="swiss-kicker">CRITERIA TRACKING OVER TIME</div>', unsafe_allow_html=True)
        rows = ""
        for cp in progress.criteria_progress:
            delta_str = (
                f"{cp.delta_first_to_latest:+.2f}"
                if cp.delta_first_to_latest is not None
                else "Baseline"
            )
            delta_color = (
                "#FF3000"
                if (cp.delta_first_to_latest is not None and cp.delta_first_to_latest < 0)
                else "#000000"
            )
            rows += (
                f"<tr>"
                f"<td><strong>{html.escape(cp.criterion)}</strong></td>"
                f"<td>{cp.first_score:.2f}</td>"
                f"<td><strong>{cp.mean_score:.2f}</strong></td>"
                f"<td>{cp.latest_score:.2f}</td>"
                f"<td style='color:{delta_color};font-weight:700;'>{html.escape(delta_str)}</td>"
                f"</tr>"
            )
        st.markdown(
            f"""
            <table class="swiss-table">
                <thead>
                    <tr>
                        <th>CRITERION</th>
                        <th>FIRST</th>
                        <th>MEAN</th>
                        <th>LATEST</th>
                        <th>CHANGE</th>
                    </tr>
                </thead>
                <tbody>{rows}</tbody>
            </table>
            """,
            unsafe_allow_html=True,
        )

    with col_insights:
        st.markdown('<div class="swiss-kicker">CONSISTENT PATTERNS</div>', unsafe_allow_html=True)
        strengths_li = "".join(
            f"<li style='margin-bottom:0.3rem;'>{html.escape(s)}</li>" for s in progress.consistent_strengths
        )
        weak_li = "".join(
            f"<li style='margin-bottom:0.3rem;'>{html.escape(w)}</li>" for w in progress.priority_weak_areas
        )
        st.markdown(
            f"""
            <div class="swiss-card" style="padding:1rem 1.15rem;margin-bottom:0.75rem;">
                <div class="swiss-label">CONSISTENTLY STRONG CRITERIA</div>
                <ul style="padding-left:1.15rem;margin:0.4rem 0 0 0;font-size:0.88rem;">{strengths_li}</ul>
            </div>
            <div class="swiss-card-muted" style="border-left:4px solid #FF3000;padding:1rem 1.15rem;">
                <div class="swiss-label" style="color:#FF3000;">PRIORITY IMPROVEMENT AREAS</div>
                <ul style="padding-left:1.15rem;margin:0.4rem 0 0 0;font-size:0.88rem;">{weak_li}</ul>
            </div>
            """,
            unsafe_allow_html=True,
        )


def _render_session_comparison_section(
    progress: UserProgressSummary,
    analytics_service: AnalyticsService,
) -> None:
    st.markdown('<div class="swiss-kicker">MULTI-SESSION COMPARISON</div>', unsafe_allow_html=True)
    if len(progress.evaluated_reports) < 2:
        st.info("At least two completed and evaluated interview sessions are required for side-by-side comparison.")
        return

    reports_by_label = {
        f"Session #{r.session_id} — {r.role_title} ({r.started_at[:10]} · {r.overall_score:.2f}/5.0)": r
        for r in progress.evaluated_reports
    }
    labels = list(reports_by_label.keys())

    sel_a, sel_b = st.columns(2, gap="large")
    with sel_a:
        label_a = st.selectbox("BASELINE SESSION (A)", options=labels, index=0, key="analytics_cmp_a")
    with sel_b:
        label_b = st.selectbox(
            "COMPARISON SESSION (B)",
            options=labels,
            index=len(labels) - 1,
            key="analytics_cmp_b",
        )

    cmp_result = analytics_service.compare_sessions(reports_by_label[label_a], reports_by_label[label_b])
    delta_badge_tone = "black" if cmp_result.overall_delta >= 0 else "accent"
    delta_label = f"OVERALL CHANGE (B - A): {cmp_result.overall_delta:+.2f}"

    st.markdown(
        f'<div style="margin:0.4rem 0 0.75rem 0;">{render_status_badge(delta_label, delta_badge_tone)}</div>',
        unsafe_allow_html=True,
    )

    cmp_rows = ""
    for criterion, (val_a, val_b, delta) in cmp_result.criterion_deltas.items():
        d_color = "#FF3000" if delta < -0.1 else "#000000"
        cmp_rows += (
            f"<tr>"
            f"<td><strong>{html.escape(criterion)}</strong></td>"
            f"<td>{val_a:.2f}</td>"
            f"<td>{val_b:.2f}</td>"
            f"<td style='color:{d_color};font-weight:700;'>{delta:+.2f}</td>"
            f"</tr>"
        )
    st.markdown(
        f"""
        <table class="swiss-table">
            <thead><tr><th>CRITERION</th><th>SESSION A</th><th>SESSION B</th><th>DELTA</th></tr></thead>
            <tbody>{cmp_rows}</tbody>
        </table>
        """,
        unsafe_allow_html=True,
    )


def _render_distribution_and_speech_charts(progress: UserProgressSummary) -> None:
    has_speech = len(progress.speech_trends) > 0
    if has_speech:
        c_dist, c_sp = st.columns(2, gap="large")
    else:
        c_dist = st.container()
        c_sp = None

    with c_dist:
        st.markdown('<div class="swiss-kicker">QUESTION-WISE SCORE DISTRIBUTION (ALL EVALUATED TURNS)</div>', unsafe_allow_html=True)
        buckets = ["1.0–1.9", "2.0–2.9", "3.0–3.9", "4.0–5.0"]
        counts = [0, 0, 0, 0]
        for pt in progress.turn_score_distribution:
            if pt.overall_turn_score < 2.0:
                counts[0] += 1
            elif pt.overall_turn_score < 3.0:
                counts[1] += 1
            elif pt.overall_turn_score < 4.0:
                counts[2] += 1
            else:
                counts[3] += 1

        fig_dist = go.Figure(
            go.Bar(
                x=buckets,
                y=counts,
                marker={"color": ["#FF3000", "#FF3000", "#000000", "#000000"]},
                text=[str(c) for c in counts],
                textposition="outside",
            )
        )
        fig_dist.update_layout(
            plot_bgcolor="#FFFFFF",
            paper_bgcolor="#FFFFFF",
            font={"family": "Inter, sans-serif", "color": "#000000", "size": 12},
            margin={"l": 40, "r": 20, "t": 25, "b": 40},
            yaxis={"gridcolor": "#E5E5E5", "linecolor": "#000000", "linewidth": 1.5, "dtick": 1},
            xaxis={"linecolor": "#000000", "linewidth": 1.5},
            showlegend=False,
            height=280,
        )
        st.plotly_chart(fig_dist, use_container_width=True, config={"displayModeBar": False})

    if c_sp is not None:
        with c_sp:
            st.markdown('<div class="swiss-kicker">SPEECH DELIVERY TRENDS (SPOKEN SESSIONS ONLY)</div>', unsafe_allow_html=True)
            sp_labels = [s.label for s in progress.speech_trends]
            active_wpms = [s.avg_active_wpm for s in progress.speech_trends]
            fillers = [s.total_fillers for s in progress.speech_trends]
            fig_sp = go.Figure()
            fig_sp.add_trace(
                go.Bar(
                    x=sp_labels,
                    y=active_wpms,
                    name="Active WPM",
                    marker={"color": "#000000"},
                )
            )
            fig_sp.add_trace(
                go.Scatter(
                    x=sp_labels,
                    y=fillers,
                    mode="lines+markers",
                    name="Filler Words",
                    yaxis="y2",
                    line={"color": "#FF3000", "width": 2.5},
                    marker={"color": "#FF3000", "symbol": "square", "size": 9},
                )
            )
            fig_sp.update_layout(
                plot_bgcolor="#FFFFFF",
                paper_bgcolor="#FFFFFF",
                font={"family": "Inter, sans-serif", "color": "#000000", "size": 12},
                margin={"l": 45, "r": 45, "t": 25, "b": 40},
                yaxis={"title": "Active WPM", "gridcolor": "#E5E5E5", "linecolor": "#000000", "linewidth": 1.5},
                yaxis2={"title": "Fillers", "overlaying": "y", "side": "right", "rangemode": "tozero"},
                xaxis={"linecolor": "#000000", "linewidth": 1.5},
                legend={"orientation": "h", "y": 1.12},
                height=280,
            )
            st.plotly_chart(fig_sp, use_container_width=True, config={"displayModeBar": False})
            st.caption("Delivery pace and filler indicators reflect spoken sessions only and are coaching observations, not ability scores.")


def _render_session_history(progress: UserProgressSummary) -> None:
    st.markdown('<div class="swiss-kicker">INTERVIEW SESSION HISTORY</div>', unsafe_allow_html=True)
    st.caption(
        "Opening a completed report displays a read-only archive without altering saved scores or answers."
    )

    for item in progress.history_rows:
        score_str = f"{item.overall_score:.2f} / 5.0" if item.overall_score is not None else "—"
        badge_tone = "black" if item.status == "completed" and item.is_evaluated else "accent"
        status_badge = render_status_badge(item.evaluation_status_label, badge_tone)

        c_info, c_act = st.columns([9, 3], gap="medium")
        with c_info:
            st.markdown(
                f"""
                <div class="swiss-card" style="padding:0.85rem 1rem;margin-bottom:0.55rem;">
                    <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:0.4rem;">
                        <div>
                            <strong style="font-size:0.96rem;">Session #{item.id} · {html.escape(item.role_title)}</strong>
                            <span style="font-size:0.82rem;margin-left:0.5rem;">{html.escape(item.category)} · {html.escape(item.difficulty)}</span>
                        </div>
                        <div style="display:flex;gap:0.4rem;align-items:center;flex-wrap:wrap;">
                            {status_badge}
                            {render_status_badge(f"SCORE {score_str}", "default")}
                        </div>
                    </div>
                    <div style="font-size:0.82rem;margin-top:0.35rem;">
                        <strong>DATE:</strong> {html.escape(item.started_at)} ·
                        <strong>TURNS:</strong> {item.answered_turn_count} answered / {item.evaluated_turn_count} evaluated ·
                        <strong>TARGET:</strong> {html.escape(item.jd_summary)}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with c_act:
            if item.is_evaluated:
                if st.button(f"OPEN REPORT #{item.id}", key=f"hist_open_rep_{item.id}", type="secondary", use_container_width=True):
                    st.session_state["report_session_id"] = item.id
                    st.session_state["report_nav_jump"] = True
                    st.session_state["page"] = "report"
                    st.rerun()
            elif item.status == "in_progress":
                if st.button(f"RESUME #{item.id}", key=f"hist_resume_{item.id}", type="secondary", use_container_width=True):
                    st.session_state["active_session_id"] = item.id
                    st.session_state["page"] = "workspace"
                    st.rerun()
            else:
                if st.button(f"EVALUATE #{item.id}", key=f"hist_eval_{item.id}", type="primary", use_container_width=True):
                    st.session_state["report_session_id"] = item.id
                    st.session_state["report_nav_jump"] = True
                    st.session_state["page"] = "report"
                    st.rerun()


def _render_sample_analytics_preview() -> None:
    """Render the clearly labelled Phase 1 sample analytics preview before real sessions exist."""
    render_sample_banner("SAMPLE ANALYTICS — PHASE 1 PREVIEW")
    sessions = SAMPLE_SESSIONS
    ordered = list(reversed(sessions))
    labels = [f"#{s.id} {s.role_title[:16]}" for s in ordered]
    scores = [s.overall_score if s.overall_score is not None else 0.0 for s in ordered]

    c_trend, c_crit = st.columns(2, gap="large")
    with c_trend:
        st.markdown('<div class="swiss-kicker">RUBRIC SCORE TREND (SAMPLE PREVIEW)</div>', unsafe_allow_html=True)
        fig_trend = go.Figure()
        fig_trend.add_trace(
            go.Scatter(
                x=labels,
                y=scores,
                mode="lines+markers",
                line={"color": "#000000", "width": 2.5},
                marker={"size": [10] * (max(0, len(scores) - 1)) + ([13] if scores else []), "color": ["#000000"] * (max(0, len(scores) - 1)) + (["#FF3000"] if scores else []), "symbol": "square"},
                name="Overall Score",
            )
        )
        fig_trend.update_layout(
            plot_bgcolor="#FFFFFF",
            paper_bgcolor="#FFFFFF",
            font={"family": "Inter, sans-serif", "color": "#000000", "size": 12},
            margin={"l": 40, "r": 20, "t": 20, "b": 40},
            yaxis={"range": [0, 5.2], "gridcolor": "#E5E5E5", "linecolor": "#000000", "linewidth": 1.5},
            xaxis={"gridcolor": "#F2F2F2", "linecolor": "#000000", "linewidth": 1.5},
            showlegend=False,
            height=300,
        )
        st.plotly_chart(fig_trend, use_container_width=True, config={"displayModeBar": False})

    with c_crit:
        st.markdown('<div class="swiss-kicker">LATEST CRITERIA PROFILE (SAMPLE PREVIEW)</div>', unsafe_allow_html=True)
        criteria_names = list(SAMPLE_REPORT.criteria_averages.keys())
        criteria_vals = list(SAMPLE_REPORT.criteria_averages.values())
        bar_colors = ["#FF3000" if v == min(criteria_vals) else "#000000" for v in criteria_vals]
        fig_bar = go.Figure(
            go.Bar(x=criteria_vals, y=criteria_names, orientation="h", marker={"color": bar_colors})
        )
        fig_bar.update_layout(
            plot_bgcolor="#FFFFFF",
            paper_bgcolor="#FFFFFF",
            font={"family": "Inter, sans-serif", "color": "#000000", "size": 12},
            margin={"l": 140, "r": 20, "t": 20, "b": 40},
            xaxis={"range": [0, 5.2], "gridcolor": "#E5E5E5", "linecolor": "#000000", "linewidth": 1.5},
            yaxis={"autorange": "reversed", "linecolor": "#000000", "linewidth": 1.5},
            showlegend=False,
            height=300,
        )
        st.plotly_chart(fig_bar, use_container_width=True, config={"displayModeBar": False})

    st.markdown('<hr class="swiss-rule">', unsafe_allow_html=True)
    if st.button("OPEN SAMPLE REPORT VIEW", key="analytics_open_report", type="secondary"):
        st.session_state["page"] = "report"
        st.rerun()
