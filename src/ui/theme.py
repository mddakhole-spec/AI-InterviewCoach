"""Strict Swiss International Style CSS theme for Streamlit."""

from __future__ import annotations

import streamlit as st

SWISS_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;700;900&display=swap');

:root {
    --swiss-bg: #FFFFFF;
    --swiss-surface: #F2F2F2;
    --swiss-ink: #000000;
    --swiss-accent: #FF3000;
    --swiss-border: #000000;
}

/* Global typography & flat canvas */
html, body, [class*="css"], .stApp {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Helvetica Neue', Arial, sans-serif !important;
    background-color: var(--swiss-bg) !important;
    color: var(--swiss-ink) !important;
    border-radius: 0px !important;
}

/* Remove Streamlit default top colored decoration & footer */
#MainMenu, footer, [data-testid="stDecoration"] {
    display: none !important;
}

header[data-testid="stHeader"] {
    background-color: #FFFFFF !important;
    border-bottom: 1px solid #000000 !important;
}

.block-container {
    padding-top: 2rem !important;
    padding-bottom: 3rem !important;
    max-width: 1240px !important;
}

/* Enforce 0px border-radius globally */
*, *::before, *::after {
    border-radius: 0px !important;
    box-shadow: none !important;
}

/* Subtle Swiss textures (light surfaces only) */
.swiss-grid-bg {
    background-color: #FFFFFF;
    background-image:
        linear-gradient(to right, rgba(0, 0, 0, 0.06) 1px, transparent 1px),
        linear-gradient(to bottom, rgba(0, 0, 0, 0.06) 1px, transparent 1px);
    background-size: 24px 24px;
}

.swiss-dot-bg {
    background-color: #F2F2F2;
    background-image: radial-gradient(rgba(0, 0, 0, 0.16) 1px, transparent 1px);
    background-size: 16px 16px;
}

.swiss-diag-bg {
    background-color: #F2F2F2;
    background-image: repeating-linear-gradient(
        -45deg,
        transparent,
        transparent 8px,
        rgba(0, 0, 0, 0.05) 8px,
        rgba(0, 0, 0, 0.05) 9px
    );
}

/* Swiss Typographic Hierarchy */
.swiss-hero-title {
    font-size: clamp(2.4rem, 5.2vw, 4.5rem);
    font-weight: 900;
    line-height: 0.96;
    letter-spacing: -0.03em;
    text-transform: uppercase;
    color: #000000;
    margin: 0 0 1.25rem 0;
}

.swiss-page-title {
    font-size: clamp(1.6rem, 3vw, 2.5rem);
    font-weight: 900;
    line-height: 1.05;
    letter-spacing: -0.02em;
    text-transform: uppercase;
    color: #000000;
    margin: 0;
}

.swiss-kicker {
    font-size: 0.75rem;
    font-weight: 700;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: #FF3000;
    margin-bottom: 0.4rem;
}

.swiss-label {
    font-size: 0.75rem;
    font-weight: 700;
    letter-spacing: 0.09em;
    text-transform: uppercase;
    color: #000000;
}

.swiss-body {
    font-size: 0.975rem;
    font-weight: 400;
    line-height: 1.55;
    color: #000000;
}

/* Structural cards and separators */
.swiss-card {
    background-color: #FFFFFF;
    border: 1px solid #000000;
    padding: 1.25rem 1.5rem;
    margin-bottom: 1rem;
}

.swiss-card-muted {
    background-color: #F2F2F2;
    border: 1px solid #000000;
    padding: 1.25rem 1.5rem;
    margin-bottom: 1rem;
}

.swiss-card-heavy {
    background-color: #FFFFFF;
    border: 2px solid #000000;
    padding: 1.5rem;
    margin-bottom: 1rem;
}

.swiss-rule {
    border: none;
    border-top: 2px solid #000000;
    margin: 1.25rem 0;
}

.swiss-rule-thin {
    border: none;
    border-top: 1px solid #000000;
    margin: 1rem 0;
}

/* Sidebar styling */
section[data-testid="stSidebar"] {
    background-color: #F2F2F2 !important;
    border-right: 2px solid #000000 !important;
}

section[data-testid="stSidebar"] .block-container {
    padding-top: 1.5rem !important;
}

/* Buttons (min 44px touch target, uppercase, crisp 150ms inversion) */
.stButton > button,
.stDownloadButton > button,
.stFormSubmitButton > button {
    min-height: 44px !important;
    border-radius: 0px !important;
    font-family: 'Inter', sans-serif !important;
    font-size: 0.8rem !important;
    font-weight: 700 !important;
    letter-spacing: 0.08em !important;
    text-transform: uppercase !important;
    padding: 0.6rem 1.25rem !important;
    transition: background-color 150ms ease, color 150ms ease, border-color 150ms ease !important;
}

.stButton > button[kind="primary"],
.stFormSubmitButton > button[kind="primary"] {
    background-color: #000000 !important;
    color: #FFFFFF !important;
    border: 2px solid #000000 !important;
}

.stButton > button[kind="primary"]:hover,
.stFormSubmitButton > button[kind="primary"]:hover {
    background-color: #FF3000 !important;
    border-color: #FF3000 !important;
    color: #FFFFFF !important;
}

.stButton > button[kind="secondary"],
.stFormSubmitButton > button[kind="secondary"] {
    background-color: #FFFFFF !important;
    color: #000000 !important;
    border: 1.5px solid #000000 !important;
}

.stButton > button[kind="secondary"]:hover,
.stFormSubmitButton > button[kind="secondary"]:hover {
    background-color: #000000 !important;
    color: #FFFFFF !important;
}

.stButton > button:focus-visible,
.stFormSubmitButton > button:focus-visible,
input:focus-visible,
textarea:focus-visible,
select:focus-visible {
    outline: 2px solid #FF3000 !important;
    outline-offset: 2px !important;
}

/* Inputs, Textareas, Selectboxes */
div[data-baseweb="input"] > div,
div[data-baseweb="textarea"] > div,
div[data-baseweb="select"] > div {
    background-color: #FFFFFF !important;
    border: 1.5px solid #000000 !important;
    border-radius: 0px !important;
    min-height: 44px !important;
    color: #000000 !important;
}

div[data-baseweb="input"] > div:focus-within,
div[data-baseweb="textarea"] > div:focus-within,
div[data-baseweb="select"] > div:focus-within {
    border-color: #FF3000 !important;
    box-shadow: inset 0 0 0 1px #FF3000 !important;
}

/* File Uploader */
[data-testid="stFileUploaderDropzone"] {
    background-color: #F2F2F2 !important;
    border: 1.5px dashed #000000 !important;
    border-radius: 0px !important;
}

/* Tabs */
button[data-baseweb="tab"] {
    font-weight: 700 !important;
    text-transform: uppercase !important;
    letter-spacing: 0.08em !important;
    font-size: 0.8rem !important;
    color: #000000 !important;
    min-height: 44px !important;
}

button[data-baseweb="tab"][aria-selected="true"] {
    color: #FF3000 !important;
    border-bottom: 3px solid #FF3000 !important;
}

/* Progress bar */
div[data-testid="stProgress"] > div > div {
    background-color: #F2F2F2 !important;
    border: 1px solid #000000 !important;
}

div[data-testid="stProgress"] > div > div > div {
    background-color: #FF3000 !important;
}

/* Strict Swiss override for Streamlit Alerts (no green/blue/yellow) */
div[data-testid="stAlert"] {
    background-color: #F2F2F2 !important;
    color: #000000 !important;
    border: 1.5px solid #000000 !important;
    border-left: 5px solid #000000 !important;
}

/* Metrics */
div[data-testid="stMetric"] {
    background-color: #FFFFFF !important;
    border: 1.5px solid #000000 !important;
    padding: 1rem 1.25rem !important;
}

div[data-testid="stMetricLabel"] p {
    font-size: 0.75rem !important;
    font-weight: 700 !important;
    letter-spacing: 0.08em !important;
    text-transform: uppercase !important;
    color: #000000 !important;
}

div[data-testid="stMetricValue"] {
    font-weight: 900 !important;
    color: #000000 !important;
}

/* Tables */
.swiss-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 0.9rem;
    background-color: #FFFFFF;
}

.swiss-table th {
    text-align: left;
    font-size: 0.72rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    padding: 0.75rem 0.9rem;
    border-top: 2px solid #000000;
    border-bottom: 2px solid #000000;
    background-color: #F2F2F2;
}

.swiss-table td {
    padding: 0.85rem 0.9rem;
    border-bottom: 1px solid #000000;
    vertical-align: top;
}

/* Status badges */
.swiss-badge {
    display: inline-block;
    padding: 0.2rem 0.55rem;
    font-size: 0.7rem;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    border: 1px solid #000000;
    background-color: #FFFFFF;
    color: #000000;
}

.swiss-badge-accent {
    background-color: #FF3000;
    border-color: #FF3000;
    color: #FFFFFF;
}

.swiss-badge-black {
    background-color: #000000;
    border-color: #000000;
    color: #FFFFFF;
}

/* Reduced motion preference */
@media (prefers-reduced-motion: reduce) {
    *, *::before, *::after {
        transition: none !important;
        animation: none !important;
    }
}

/* Responsive adjustments */
@media (max-width: 768px) {
    .block-container {
        padding-left: 1rem !important;
        padding-right: 1rem !important;
    }
    .swiss-card, .swiss-card-heavy, .swiss-card-muted {
        padding: 1rem !important;
    }
}
</style>
"""


def inject_swiss_theme() -> None:
    """Inject the strict Swiss International CSS stylesheet into Streamlit."""
    st.markdown(SWISS_CSS, unsafe_allow_html=True)
