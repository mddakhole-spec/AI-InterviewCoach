"""Screen 3: Main Dashboard page backed by real SQLite progress & preparation focus."""

from __future__ import annotations

import html

import plotly.graph_objects as go
import streamlit as st

from src.db.models import SessionSummary, User
from src.db.repositories import ReportRepository, SessionRepository
from src.services.analytics_service import AnalyticsService
from src.services.sample_data import SAMPLE_PREPARATION_RECOMMENDATIONS, SAMPLE_SESSIONS
from src.ui.components import (
    nav_bar,
    render_sample_banner,
    render_status_badge,
    score_sun,
    section_label,
    wave_footer,
)
from src.ui.theme import (
    FONT_DISPLAY,
    NAVY,
    NAVY_RULE_30,
    PLOTLY_BASE_LAYOUT,
    SAND_DARK,
    TANGERINE,
    TANGERINE_SMALL,
    inject_css,
)


def render_dashboard_page(
    user: User,
    session_repo: SessionRepository,
    report_repo: ReportRepository | None = None,
) -> None:
    """Render user statistics, recent interview history, quick actions, and prep focus."""
    inject_css()
    st.markdown(nav_bar("dashboard"), unsafe_allow_html=True)

    real_sessions = session_repo.list_user_sessions(user.id)
    showing_sample = len(real_sessions) == 0
    sessions: list[SessionSummary] = SAMPLE_SESSIONS if showing_sample else real_sessions

    resolved_report_repo = report_repo or ReportRepository(session_repo._db_path)
    analytics_service = AnalyticsService(session_repo=session_repo, report_repo=resolved_report_repo)
    progress = None if showing_sample else analytics_service.compute_user_progress(user.id)

    if showing_sample:
        completed_scores = [s.overall_score for s in sessions if s.overall_score is not None]
        avg_score_num: float | None = (
            round(sum(completed_scores) / len(completed_scores), 2) if completed_scores else None
        )
    else:
        assert progress is not None
        avg_score_num = progress.mean_overall_score

    # Editorial Hero Row: Two-tone Anton headline left, Score Sun right
    hero_col, sun_col = st.columns([9, 3], gap="large")
    with hero_col:
        st.markdown(
            f"""
            <div style="border-bottom:2px solid {NAVY};padding-bottom:1rem;margin-bottom:1rem;">
                {section_label("SECTION 03 // DASHBOARD")}
                <h1 class="surf-display">
                    WELCOME, {html.escape(user.full_name.upper())}
                    <span class="surf-display-accent">READINESS LOGBOOK</span>
                </h1>
                <p class="swiss-body" style="max-width:60ch;margin:0;">
                    Review your interview readiness, resume recent sessions, or launch a tailored practice round.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with sun_col:
        sun_caption = "SAMPLE AVG" if showing_sample else "AVG SCORE"
        st.markdown(
            f'<div style="display:flex;justify-content:center;align-items:center;padding-top:0.4rem;">'
            f'{score_sun(avg_score_num, caption=sun_caption)}</div>',
            unsafe_allow_html=True,
        )

    if showing_sample:
        render_sample_banner("SAMPLE DASHBOARD DATA — PREVIEW")

    # Primary CTA & Quick Actions Row (widget keys & labels preserved verbatim)
    cta_col, q1, q2 = st.columns([4, 4, 4], gap="medium")
    with cta_col:
        if st.button("START NEW INTERVIEW", key="dash_start_interview", type="primary", use_container_width=True):
            st.session_state["page"] = "setup"
            st.rerun()
    with q1:
        if st.button("VIEW LATEST REPORT", key="dash_latest_report", type="secondary", use_container_width=True):
            if progress and progress.evaluated_reports:
                st.session_state["report_session_id"] = progress.evaluated_reports[-1].session_id
                st.session_state["report_nav_jump"] = True
            st.session_state["page"] = "report"
            st.rerun()
    with q2:
        if st.button("OPEN PROGRESS ANALYTICS", key="dash_analytics", type="secondary", use_container_width=True):
            st.session_state["page"] = "analytics"
            st.rerun()

    st.markdown('<div style="height:0.75rem;"></div>', unsafe_allow_html=True)

    # Concise KPI Strip
    avg_score_display = f"{avg_score_num:.2f} / 5.0" if avg_score_num is not None else "Not Evaluated Yet"
    latest_role = sessions[0].role_title if sessions else "None yet"

    m1, m2, m3 = st.columns(3, gap="medium")
    with m1:
        label = "SESSIONS RECORDED (SAMPLE)" if showing_sample else "SESSIONS RECORDED"
        st.metric(label=label, value=str(len(sessions)))
    with m2:
        score_label = "AVG RUBRIC SCORE (SAMPLE)" if showing_sample else "AVG RUBRIC SCORE (EVALUATED)"
        st.metric(label=score_label, value=avg_score_display)
    with m3:
        st.metric(label="MOST RECENT ROLE", value=latest_role)

    st.markdown('<hr class="swiss-rule">', unsafe_allow_html=True)

    # Recent Scores Chart (uses already-computed data) beside Recent Activity List
    chart_col, hist_col = st.columns([5, 7], gap="large")
    with chart_col:
        st.markdown(section_label("RECENT SCORES"), unsafe_allow_html=True)
        if showing_sample:
            ordered_sample = [s for s in reversed(sessions) if s.overall_score is not None]
            chart_labels = [f"#{s.id}" for s in ordered_sample]
            chart_scores = [float(s.overall_score) for s in ordered_sample if s.overall_score is not None]
        else:
            assert progress is not None
            chart_labels = [f"#{pt.session_id}" for pt in progress.trend_points[-6:]]
            chart_scores = [pt.overall_score for pt in progress.trend_points[-6:]]

        if chart_scores:
            bar_colors = [NAVY] * max(0, len(chart_scores) - 1) + [TANGERINE]
            fig = go.Figure(
                go.Bar(
                    x=chart_labels,
                    y=chart_scores,
                    marker={"color": bar_colors, "line": {"color": NAVY, "width": 1.5}},
                    text=[f"{v:.1f}" for v in chart_scores],
                    textposition="outside",
                )
            )
            fig.update_layout(
                **PLOTLY_BASE_LAYOUT,
                margin={"l": 36, "r": 16, "t": 24, "b": 32},
                yaxis={"range": [0, 5.5], "gridcolor": SAND_DARK, "linecolor": NAVY, "linewidth": 2},
                xaxis={"linecolor": NAVY, "linewidth": 2},
                height=275,
            )
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
        else:
            st.markdown(
                """
                <div class="swiss-card-muted" style="padding:1.25rem;">
                    <div class="surf-section-label">NO EVALUATED SCORES YET</div>
                    <p class="swiss-body" style="font-size:0.88rem;margin:0;">
                        Complete and evaluate an interview session to plot your recent score bars here.
                    </p>
                </div>
                """,
                unsafe_allow_html=True,
            )

    with hist_col:
        st.markdown(section_label("RECENT INTERVIEW HISTORY"), unsafe_allow_html=True)
        rows_html = ""
        for item in sessions[:5]:
            badge = render_status_badge(
                "SAMPLE" if item.is_sample else item.status.upper(),
                "accent" if item.is_sample else "black",
            )
            score_txt = f"{item.overall_score:.2f} / 5.0" if item.overall_score is not None else "Awaiting Evaluation"
            rows_html += (
                f"<tr>"
                f"<td><strong>{html.escape(item.role_title)}</strong><br>"
                f"<span style='font-size:0.78rem;'>{html.escape(item.started_at)}</span></td>"
                f"<td>{html.escape(item.category)}<br>"
                f"<span style='font-size:0.78rem;'>{html.escape(item.difficulty)}</span></td>"
                f"<td><strong>{html.escape(score_txt)}</strong></td>"
                f"<td>{badge}</td>"
                f"</tr>"
            )

        st.markdown(
            f"""
            <table class="swiss-table">
                <thead>
                    <tr>
                        <th>ROLE &amp; DATE</th>
                        <th>FORMAT</th>
                        <th>SCORE</th>
                        <th>STATUS</th>
                    </tr>
                </thead>
                <tbody>{rows_html}</tbody>
            </table>
            """,
            unsafe_allow_html=True,
        )

        if not showing_sample and real_sessions:
            latest = real_sessions[0]
            st.markdown('<div style="height:0.65rem;"></div>', unsafe_allow_html=True)
            b_ws, b_rep = st.columns(2, gap="small")
            with b_ws:
                action_label = (
                    f"RESUME SESSION #{latest.id}"
                    if latest.status == "in_progress"
                    else f"OPEN SESSION #{latest.id} & EVALUATE"
                )
                if st.button(action_label, key="dash_open_latest_session", type="secondary", use_container_width=True):
                    st.session_state["active_session_id"] = latest.id
                    st.session_state["page"] = "workspace"
                    st.rerun()
            with b_rep:
                if latest.overall_score is not None:
                    if st.button(f"VIEW REPORT #{latest.id}", key="dash_open_latest_report", type="secondary", use_container_width=True):
                        st.session_state["report_session_id"] = latest.id
                        st.session_state["report_nav_jump"] = True
                        st.session_state["page"] = "report"
                        st.rerun()

    st.markdown('<hr class="swiss-rule">', unsafe_allow_html=True)

    # Preparation Recommendations Section (grounded in real stored data when present)
    st.markdown(section_label("PREPARATION RECOMMENDATIONS"), unsafe_allow_html=True)
    if showing_sample:
        rec_cols = st.columns(len(SAMPLE_PREPARATION_RECOMMENDATIONS), gap="medium")
        for col, rec in zip(rec_cols, SAMPLE_PREPARATION_RECOMMENDATIONS):
            with col:
                st.markdown(
                    f"""
                    <div class="swiss-card" style="height:100%;padding:1.15rem;">
                        <div class="swiss-label" style="color:{TANGERINE_SMALL} !important;">FOCUS {html.escape(rec['code'])} (SAMPLE)</div>
                        <div style="font-family:{FONT_DISPLAY};font-size:1.15rem;letter-spacing:0.01em;margin:0.25rem 0 0.4rem 0;color:{NAVY};">
                            {html.escape(rec['title'].upper())}
                        </div>
                        <p class="swiss-body" style="font-size:0.88rem;margin:0;">{html.escape(rec['detail'])}</p>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
    else:
        assert progress is not None
        real_recs = analytics_service.derive_dashboard_recommendations(progress)
        if not real_recs:
            st.markdown(
                f"""
                <div class="swiss-card-muted" style="padding:1.15rem;">
                    <div class="swiss-label" style="border-bottom:1px solid {NAVY_RULE_30};padding-bottom:0.3rem;">AWAITING EVALUATION</div>
                    <p class="swiss-body" style="font-size:0.88rem;margin:0.45rem 0 0 0;">
                        Complete and evaluate at least one interview session to generate personalized
                        preparation focus topics grounded in your real performance data.
                    </p>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            rec_cols = st.columns(len(real_recs), gap="medium")
            for col, rec in zip(rec_cols, real_recs):
                with col:
                    st.markdown(
                        f"""
                        <div class="swiss-card" style="height:100%;padding:1.15rem;">
                            <div class="swiss-label" style="color:{TANGERINE_SMALL} !important;">FOCUS {html.escape(rec.code)}</div>
                            <div style="font-family:{FONT_DISPLAY};font-size:1.15rem;letter-spacing:0.01em;margin:0.25rem 0 0.4rem 0;color:{NAVY};">
                                {html.escape(rec.title.upper())}
                            </div>
                            <p class="swiss-body" style="font-size:0.88rem;margin:0;">{html.escape(rec.detail)}</p>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

    st.markdown(wave_footer(), unsafe_allow_html=True)
