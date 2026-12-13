"""Screen 3: Main Dashboard page backed by real SQLite progress & preparation focus."""

from __future__ import annotations

import html

import streamlit as st

from src.db.models import SessionSummary, User
from src.db.repositories import ReportRepository, SessionRepository
from src.services.analytics_service import AnalyticsService
from src.services.sample_data import SAMPLE_PREPARATION_RECOMMENDATIONS, SAMPLE_SESSIONS
from src.ui.components import render_page_header, render_sample_banner, render_status_badge


def render_dashboard_page(
    user: User,
    session_repo: SessionRepository,
    report_repo: ReportRepository | None = None,
) -> None:
    """Render user statistics, recent interview history, quick actions, and prep focus."""
    render_page_header(
        "03",
        f"WELCOME, {user.full_name.upper()}",
        "Review your interview readiness, resume recent sessions, or launch a tailored practice round.",
    )

    real_sessions = session_repo.list_user_sessions(user.id)
    showing_sample = len(real_sessions) == 0
    sessions: list[SessionSummary] = SAMPLE_SESSIONS if showing_sample else real_sessions

    resolved_report_repo = report_repo or ReportRepository(session_repo._db_path)
    analytics_service = AnalyticsService(session_repo=session_repo, report_repo=resolved_report_repo)
    progress = None if showing_sample else analytics_service.compute_user_progress(user.id)

    if showing_sample:
        render_sample_banner("SAMPLE DASHBOARD DATA — PHASE 1 PREVIEW")

    # Primary CTA & Quick Actions Row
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
    if showing_sample:
        completed_scores = [s.overall_score for s in sessions if s.overall_score is not None]
        avg_score_display = (
            f"{(sum(completed_scores) / len(completed_scores)):.2f} / 5.0"
            if completed_scores
            else "Not Evaluated Yet"
        )
    else:
        assert progress is not None
        avg_score_display = (
            f"{progress.mean_overall_score:.2f} / 5.0"
            if progress.mean_overall_score is not None
            else "Not Evaluated Yet"
        )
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

    # Asymmetrical Lower Grid: History Table (7) + Preparation Recommendations (5)
    col_hist, col_rec = st.columns([7, 5], gap="large")

    with col_hist:
        st.markdown('<div class="swiss-kicker">RECENT INTERVIEW HISTORY</div>', unsafe_allow_html=True)
        rows_html = ""
        for item in sessions[:5]:
            badge = render_status_badge("SAMPLE" if item.is_sample else item.status.upper(), "accent" if item.is_sample else "black")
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

    with col_rec:
        st.markdown('<div class="swiss-kicker">PREPARATION RECOMMENDATIONS</div>', unsafe_allow_html=True)
        if showing_sample:
            for rec in SAMPLE_PREPARATION_RECOMMENDATIONS:
                st.markdown(
                    f"""
                    <div class="swiss-card" style="margin-bottom:0.75rem;padding:1rem 1.15rem;">
                        <div class="swiss-label" style="color:#FF3000;">FOCUS {html.escape(rec['code'])} (SAMPLE)</div>
                        <div style="font-weight:900;font-size:0.95rem;margin:0.2rem 0 0.35rem 0;">
                            {html.escape(rec['title'])}
                        </div>
                        <p class="swiss-body" style="font-size:0.86rem;margin:0;">{html.escape(rec['detail'])}</p>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        else:
            assert progress is not None
            real_recs = analytics_service.derive_dashboard_recommendations(progress)
            if not real_recs:
                st.markdown(
                    """
                    <div class="swiss-card-muted" style="padding:1rem 1.15rem;">
                        <div class="swiss-label">AWAITING EVALUATION</div>
                        <p class="swiss-body" style="font-size:0.86rem;margin:0.35rem 0 0 0;">
                            Complete and evaluate at least one interview session to generate personalized
                            preparation focus topics grounded in your real performance data.
                        </p>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            else:
                for rec in real_recs:
                    st.markdown(
                        f"""
                        <div class="swiss-card" style="margin-bottom:0.75rem;padding:1rem 1.15rem;">
                            <div class="swiss-label" style="color:#FF3000;">FOCUS {html.escape(rec.code)}</div>
                            <div style="font-weight:900;font-size:0.95rem;margin:0.2rem 0 0.35rem 0;">
                                {html.escape(rec.title)}
                            </div>
                            <p class="swiss-body" style="font-size:0.86rem;margin:0;">{html.escape(rec.detail)}</p>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
