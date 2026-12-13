"""Surf-Club Editorial CSS theme and shared design tokens for Streamlit 1.68+."""

from __future__ import annotations

import streamlit as st

# ---------------------------------------------------------------------------
# Centralized Colour & Typography Tokens (single source of truth)
# ---------------------------------------------------------------------------
NAVY = "#1B2A4A"
SAND = "#E8DCBE"
SAND_LIGHT = "#F3EBD3"
SAND_DARK = "#CFC3A2"
TANGERINE = "#F58A25"  # FILLS only on sand; text safe on navy
TANGERINE_TEXT = "#C75A00"  # Large display text accents on sand
TANGERINE_SMALL = "#9A4200"  # Small accessible text accents on sand
MUTED = "#4A5775"
MUTED_ON_NAVY = "#B9C0D6"
NAVY_RULE_30 = "rgba(27, 42, 74, 0.30)"

FONT_DISPLAY = "'Anton', Impact, 'Arial Narrow', sans-serif"
FONT_BODY = "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif"

PLOTLY_BASE_LAYOUT: dict[str, object] = {
    "plot_bgcolor": SAND,
    "paper_bgcolor": SAND,
    "font": {"family": "Inter, sans-serif", "color": NAVY, "size": 12},
    "showlegend": False,
}

SURF_CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Anton&family=Inter:wght@400;600;700&display=swap');

:root {{
    --navy: {NAVY};
    --sand: {SAND};
    --sand-light: {SAND_LIGHT};
    --sand-dark: {SAND_DARK};
    --tangerine: {TANGERINE};
    --tangerine-text: {TANGERINE_TEXT};
    --tangerine-small: {TANGERINE_SMALL};
    --muted: {MUTED};
    --muted-on-navy: {MUTED_ON_NAVY};
    --navy-rule-30: {NAVY_RULE_30};
}}

/* Streamlit root canvas & typography (targets stAppViewContainer / stApp across Streamlit 1.41–1.68+) */
html, body, [class*="css"], .stApp, [data-testid="stAppViewContainer"] {{
    font-family: {FONT_BODY} !important;
    font-size: 15px;
    line-height: 1.55;
    background-color: var(--sand) !important;
    color: var(--navy) !important;
    box-shadow: none !important;
}}

/* Hide Streamlit chrome (#MainMenu, footer, top rainbow decoration, deploy button, status widget)
   while keeping header[data-testid="stHeader"] functional so the sidebar expand/collapse toggle works. */
#MainMenu,
footer,
[data-testid="stDecoration"],
[data-testid="stAppDeployButton"],
[data-testid="stStatusWidget"] {{
    display: none !important;
}}

/* Transparent minimal header keeping stExpandSidebarButton / stSidebarCollapseButton accessible */
header[data-testid="stHeader"] {{
    background: transparent !important;
    border-bottom: none !important;
    box-shadow: none !important;
}}

/* Main block container rhythm (Streamlit 1.68 stMainBlockContainer / legacy .block-container) */
[data-testid="stMainBlockContainer"],
.block-container {{
    padding-top: 1.5rem !important;
    padding-bottom: 2.5rem !important;
    max-width: 1220px !important;
}}

/* Global shadow ban (no drop shadows or glassmorphism) */
*, *::before, *::after {{
    box-shadow: none !important;
}}

/* Display & Editorial Typography */
.surf-display,
.swiss-hero-title {{
    font-family: {FONT_DISPLAY} !important;
    font-size: clamp(2.8rem, 6vw, 5.25rem) !important;
    font-weight: 400 !important;
    line-height: 0.95 !important;
    letter-spacing: 0.01em !important;
    text-transform: uppercase !important;
    color: var(--navy) !important;
    margin: 0 0 0.75rem 0 !important;
}}

.surf-display-accent {{
    color: var(--tangerine-text) !important;
    display: block;
}}

.surf-page-title,
.swiss-page-title {{
    font-family: {FONT_DISPLAY} !important;
    font-size: clamp(2.1rem, 4vw, 3.35rem) !important;
    font-weight: 400 !important;
    line-height: 0.98 !important;
    letter-spacing: 0.015em !important;
    text-transform: uppercase !important;
    color: var(--navy) !important;
    margin: 0 !important;
}}

.surf-anton-num {{
    font-family: {FONT_DISPLAY} !important;
    font-size: clamp(2.4rem, 4vw, 3.4rem) !important;
    line-height: 1 !important;
    letter-spacing: 0.01em !important;
    color: var(--navy) !important;
}}

.surf-section-label,
.swiss-kicker,
.swiss-label {{
    font-family: {FONT_BODY} !important;
    font-size: 11px !important;
    font-weight: 700 !important;
    letter-spacing: 1.5px !important;
    text-transform: uppercase !important;
    color: var(--muted) !important;
    margin-bottom: 0.45rem;
}}

.surf-kicker-accent {{
    color: var(--tangerine-small) !important;
}}

.swiss-body {{
    font-family: {FONT_BODY} !important;
    font-size: 15px !important;
    font-weight: 400 !important;
    line-height: 1.55 !important;
    color: var(--navy) !important;
}}

.surf-question-text {{
    font-family: {FONT_BODY} !important;
    font-size: clamp(1.35rem, 2.4vw, 2rem) !important;
    font-weight: 600 !important;
    line-height: 1.2 !important;
    color: var(--sand) !important;
}}

/* Editorial Masthead / Top Nav Visual Band */
.surf-navbar {{
    background-color: var(--navy);
    color: var(--sand);
    padding: 0.85rem 1.35rem;
    border: 2px solid var(--navy);
    border-radius: 0px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 1rem;
    flex-wrap: wrap;
    margin-bottom: 1.5rem;
}}

.surf-logo {{
    font-family: {FONT_DISPLAY};
    font-size: 1.65rem;
    line-height: 1;
    letter-spacing: 0.04em;
    text-transform: uppercase;
}}

.surf-nav-links {{
    display: flex;
    align-items: center;
    gap: 0.5rem;
    flex-wrap: wrap;
}}

.surf-nav-item {{
    font-family: {FONT_BODY};
    font-size: 13px;
    font-weight: 600;
    letter-spacing: 0.05em;
    text-transform: uppercase;
    color: var(--sand);
    padding: 0.35rem 0.85rem;
    border-radius: 999px;
}}

.surf-nav-item-active {{
    background-color: var(--tangerine);
    color: var(--navy) !important;
    font-weight: 700;
}}

/* Panels & Cards (square corners, chunky outlines, no shadows/gradients) */
.surf-navy-panel {{
    background-color: var(--navy);
    color: var(--sand);
    border: 2px solid var(--navy);
    border-radius: 0px;
    padding: 24px;
    margin-bottom: 1rem;
}}

.surf-navy-panel .swiss-body,
.surf-navy-panel p,
.surf-navy-panel li {{
    color: var(--sand) !important;
}}

.surf-navy-panel .surf-panel-muted {{
    color: var(--muted-on-navy) !important;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1.5px;
    text-transform: uppercase;
}}

/* Optional st.container(border=True) styling hook (Streamlit 1.68+ data-testid="stVerticalBlockBorderWrapper") */
div[data-testid="stVerticalBlockBorderWrapper"] {{
    border: 2px solid var(--navy) !important;
    border-radius: 0px !important;
    background-color: var(--sand-light) !important;
    padding: 1.25rem !important;
}}

.swiss-card {{
    background-color: var(--sand-light);
    border: 2px solid var(--navy);
    border-radius: 0px;
    padding: 24px;
    margin-bottom: 1rem;
}}

.swiss-card-muted {{
    background-color: var(--sand);
    border: 2px solid var(--navy);
    border-radius: 0px;
    padding: 24px;
    margin-bottom: 1rem;
}}

.swiss-card-heavy {{
    background-color: var(--navy);
    color: var(--sand) !important;
    border: 2px solid var(--navy);
    border-radius: 0px;
    padding: 24px;
    margin-bottom: 1rem;
}}

.swiss-card-heavy .swiss-kicker,
.swiss-card-heavy .swiss-label {{
    color: var(--muted-on-navy) !important;
}}

.swiss-card-heavy .swiss-body,
.swiss-card-heavy p,
.swiss-card-heavy li,
.swiss-card-heavy div {{
    color: var(--sand);
}}

/* Horizontal Rules */
.swiss-rule {{
    border: none;
    border-top: 2px solid var(--navy);
    margin: 1.35rem 0;
}}

.swiss-rule-thin {{
    border: none;
    border-top: 1px solid var(--navy-rule-30);
    margin: 0.9rem 0;
}}

/* ---------------------------------------------------------------------------
   Sidebar Navigation (targets Streamlit stSidebar & stSidebarContent)
   --------------------------------------------------------------------------- */
section[data-testid="stSidebar"] {{
    background-color: var(--navy) !important;
    border-right: 2px solid var(--navy) !important;
    color: var(--sand) !important;
}}

section[data-testid="stSidebar"] [data-testid="stSidebarContent"] {{
    padding-top: 1.25rem !important;
}}

section[data-testid="stSidebar"] p,
section[data-testid="stSidebar"] span,
section[data-testid="stSidebar"] label {{
    color: var(--sand);
}}

/* Sidebar navigation buttons styled as pill links */
section[data-testid="stSidebar"] .stButton > button {{
    border-radius: 999px !important;
    min-height: 44px !important;
    font-family: {FONT_BODY} !important;
    font-size: 13px !important;
    font-weight: 600 !important;
    letter-spacing: 0.06em !important;
    text-transform: uppercase !important;
    justify-content: flex-start !important;
    padding: 0.55rem 1.1rem !important;
}}

section[data-testid="stSidebar"] .stButton > button[kind="secondary"],
section[data-testid="stSidebar"] .stButton > button[data-testid="stBaseButton-secondary"] {{
    background-color: transparent !important;
    color: var(--sand) !important;
    border: 1.5px solid rgba(232, 220, 190, 0.35) !important;
}}

section[data-testid="stSidebar"] .stButton > button[kind="secondary"]:hover,
section[data-testid="stSidebar"] .stButton > button[data-testid="stBaseButton-secondary"]:hover {{
    background-color: rgba(243, 235, 211, 0.12) !important;
    border-color: var(--sand) !important;
    color: var(--sand) !important;
}}

section[data-testid="stSidebar"] .stButton > button[kind="primary"],
section[data-testid="stSidebar"] .stButton > button[data-testid="stBaseButton-primary"] {{
    background-color: var(--tangerine) !important;
    color: var(--navy) !important;
    border: 2px solid var(--tangerine) !important;
    font-weight: 700 !important;
}}

/* Sign-out button in sidebar (st-key-nav_sign_out supported in Streamlit 1.39+ / 1.68) */
section[data-testid="stSidebar"] .st-key-nav_sign_out button {{
    background-color: transparent !important;
    color: var(--sand) !important;
    border: 2px solid var(--sand) !important;
}}

/* Collapse/expand sidebar toggle icon color */
[data-testid="stSidebarCollapseButton"] svg,
[data-testid="stExpandSidebarButton"] svg {{
    fill: var(--navy) !important;
    color: var(--navy) !important;
}}

section[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] svg {{
    fill: var(--sand) !important;
    color: var(--sand) !important;
}}

/* ---------------------------------------------------------------------------
   Main Canvas Pill Buttons (targets stButton, stFormSubmitButton, stDownloadButton)
   --------------------------------------------------------------------------- */
.stButton > button,
.stDownloadButton > button,
.stFormSubmitButton > button {{
    min-height: 44px !important;
    border-radius: 999px !important;
    font-family: {FONT_BODY} !important;
    font-size: 13px !important;
    font-weight: 700 !important;
    letter-spacing: 0.06em !important;
    text-transform: uppercase !important;
    padding: 0.6rem 1.35rem !important;
    transition: background-color 140ms ease, color 140ms ease, border-color 140ms ease !important;
}}

/* Primary = Tangerine fill, Navy ink */
.stButton > button[kind="primary"],
.stFormSubmitButton > button[kind="primary"],
.stDownloadButton > button[kind="primary"],
.stButton > button[data-testid="stBaseButton-primary"],
.stFormSubmitButton > button[data-testid="stBaseButton-primary"],
.stDownloadButton > button[data-testid="stBaseButton-primary"] {{
    background-color: var(--tangerine) !important;
    color: var(--navy) !important;
    border: 2px solid var(--navy) !important;
}}

.stButton > button[kind="primary"]:hover,
.stFormSubmitButton > button[kind="primary"]:hover,
.stDownloadButton > button[kind="primary"]:hover,
.stButton > button[data-testid="stBaseButton-primary"]:hover,
.stFormSubmitButton > button[data-testid="stBaseButton-primary"]:hover,
.stDownloadButton > button[data-testid="stBaseButton-primary"]:hover {{
    background-color: var(--navy) !important;
    color: var(--sand) !important;
    border-color: var(--navy) !important;
}}

/* Secondary = Navy fill, Sand text */
.stButton > button[kind="secondary"],
.stFormSubmitButton > button[kind="secondary"],
.stDownloadButton > button[kind="secondary"],
.stButton > button[data-testid="stBaseButton-secondary"],
.stFormSubmitButton > button[data-testid="stBaseButton-secondary"],
.stDownloadButton > button[data-testid="stBaseButton-secondary"] {{
    background-color: var(--navy) !important;
    color: var(--sand) !important;
    border: 2px solid var(--navy) !important;
}}

.stButton > button[kind="secondary"]:hover,
.stFormSubmitButton > button[kind="secondary"]:hover,
.stDownloadButton > button[kind="secondary"]:hover,
.stButton > button[data-testid="stBaseButton-secondary"]:hover,
.stFormSubmitButton > button[data-testid="stBaseButton-secondary"]:hover,
.stDownloadButton > button[data-testid="stBaseButton-secondary"]:hover {{
    background-color: var(--tangerine) !important;
    color: var(--navy) !important;
    border-color: var(--navy) !important;
}}

/* Tertiary / Outlined buttons (targets Streamlit type="tertiary" & destructive/outline widget keys) */
.stButton > button[kind="tertiary"],
.stButton > button[data-testid="stBaseButton-tertiary"],
[class*="st-key-ws_end_early_"] button,
.st-key-settings_wipe_history button,
.st-key-settings_delete_acct button,
.st-key-auth_back button {{
    background-color: transparent !important;
    color: var(--navy) !important;
    border: 2px solid var(--navy) !important;
}}

[class*="st-key-ws_end_early_"] button:hover,
.st-key-settings_wipe_history button:hover,
.st-key-settings_delete_acct button:hover,
.st-key-auth_back button:hover {{
    background-color: var(--navy) !important;
    color: var(--sand) !important;
}}

/* Keyboard accessible focus ring (3px navy outline, 2px offset) */
.stButton > button:focus-visible,
.stFormSubmitButton > button:focus-visible,
.stDownloadButton > button:focus-visible,
input:focus-visible,
textarea:focus-visible,
select:focus-visible {{
    outline: 3px solid var(--navy) !important;
    outline-offset: 2px !important;
}}

/* ---------------------------------------------------------------------------
   Inputs, Textareas, Selectboxes, Sliders, File Uploader & Checkboxes
   (targets BaseWeb widgets used by Streamlit 1.68)
   --------------------------------------------------------------------------- */
div[data-baseweb="input"] > div,
div[data-baseweb="textarea"] > div,
div[data-baseweb="select"] > div {{
    background-color: var(--sand-light) !important;
    border: 2px solid var(--navy) !important;
    border-radius: 8px !important;
    min-height: 44px !important;
    color: var(--navy) !important;
}}

div[data-baseweb="input"] input,
div[data-baseweb="textarea"] textarea {{
    color: var(--navy) !important;
    background-color: var(--sand-light) !important;
    font-family: {FONT_BODY} !important;
}}

div[data-baseweb="input"] > div:focus-within,
div[data-baseweb="textarea"] > div:focus-within,
div[data-baseweb="select"] > div:focus-within {{
    outline: 3px solid var(--navy) !important;
    outline-offset: 2px !important;
}}

/* Input widget labels (targets stWidgetLabel) */
[data-testid="stWidgetLabel"] p,
[data-testid="stWidgetLabel"] label {{
    font-family: {FONT_BODY} !important;
    font-size: 11px !important;
    font-weight: 700 !important;
    letter-spacing: 1.5px !important;
    text-transform: uppercase !important;
    color: var(--navy) !important;
}}

/* Checkbox / Toggle tangerine accent (targets stCheckbox & BaseWeb checkbox) */
[data-testid="stCheckbox"] input:checked + div,
[data-testid="stCheckbox"] label span[aria-checked="true"] {{
    background-color: var(--tangerine) !important;
    border-color: var(--navy) !important;
}}

/* File Uploader (targets stFileUploaderDropzone) */
[data-testid="stFileUploaderDropzone"] {{
    background-color: var(--sand-light) !important;
    border: 2px dashed var(--navy) !important;
    border-radius: 8px !important;
    color: var(--navy) !important;
}}

/* Camera & Audio wrapper framing (style wrapper only, preserve inner controls) */
[data-testid="stAudioInput"],
[data-testid="stCameraInput"] {{
    background-color: var(--sand-light) !important;
    border: 2px solid var(--navy) !important;
    border-radius: 8px !important;
    padding: 0.65rem !important;
}}

/* Tabs (targets BaseWeb tablist) */
button[data-baseweb="tab"] {{
    font-family: {FONT_BODY} !important;
    font-weight: 700 !important;
    text-transform: uppercase !important;
    letter-spacing: 1.2px !important;
    font-size: 12px !important;
    color: var(--muted) !important;
    min-height: 44px !important;
}}

button[data-baseweb="tab"][aria-selected="true"] {{
    color: var(--navy) !important;
    border-bottom: 3px solid var(--tangerine) !important;
}}

/* Expanders (targets stExpander) */
details[data-testid="stExpander"] {{
    background-color: var(--sand-light) !important;
    border: 2px solid var(--navy) !important;
    border-radius: 0px !important;
}}

/* Alerts (flat sand-light + navy border, no semantic green/red/amber) */
div[data-testid="stAlert"] {{
    background-color: var(--sand-light) !important;
    color: var(--navy) !important;
    border: 2px solid var(--navy) !important;
    border-left: 6px solid var(--tangerine) !important;
    border-radius: 0px !important;
}}

/* Metrics (Anton numerals, uppercase label, 2px navy top rule) */
div[data-testid="stMetric"] {{
    background-color: var(--sand-light) !important;
    border: none !important;
    border-top: 2px solid var(--navy) !important;
    border-radius: 0px !important;
    padding: 0.9rem 0.25rem !important;
}}

div[data-testid="stMetricLabel"] p {{
    font-family: {FONT_BODY} !important;
    font-size: 11px !important;
    font-weight: 700 !important;
    letter-spacing: 1.5px !important;
    text-transform: uppercase !important;
    color: var(--muted) !important;
}}

div[data-testid="stMetricValue"] {{
    font-family: {FONT_DISPLAY} !important;
    font-size: 2.35rem !important;
    font-weight: 400 !important;
    line-height: 1.05 !important;
    color: var(--navy) !important;
}}

/* Tables & Display Lists */
.swiss-table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 0.92rem;
    background-color: var(--sand-light);
}}

.swiss-table th {{
    text-align: left;
    font-size: 11px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 1.4px;
    padding: 0.75rem 0.9rem;
    background-color: var(--navy);
    color: var(--sand);
    border-bottom: 2px solid var(--navy);
}}

.swiss-table td {{
    padding: 0.85rem 0.9rem;
    border-bottom: 1px solid var(--navy-rule-30);
    color: var(--navy);
    vertical-align: top;
}}

.surf-row-item {{
    padding: 0.85rem 0;
    border-bottom: 1px solid var(--navy-rule-30);
}}

/* Status badges (flat navy/tangerine/sand only — zero red/green/amber) */
.swiss-badge {{
    display: inline-block;
    padding: 0.2rem 0.65rem;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1.2px;
    text-transform: uppercase;
    border: 1.5px solid var(--navy);
    border-radius: 999px;
    background-color: var(--sand-light);
    color: var(--navy);
}}

.swiss-badge-accent {{
    background-color: var(--tangerine);
    border-color: var(--navy);
    color: var(--navy);
}}

.swiss-badge-black {{
    background-color: var(--navy);
    border-color: var(--navy);
    color: var(--sand);
}}

/* Score blocks (1–5 navy cells on sand-dark tracks) */
.surf-score-blocks {{
    display: inline-flex;
    align-items: center;
    gap: 5px;
}}

.surf-score-block {{
    width: 18px;
    height: 12px;
    border: 1.5px solid var(--navy);
    background-color: var(--sand-dark);
}}

.surf-score-block-filled {{
    background-color: var(--navy);
}}

/* Rotated tangerine sticker */
.surf-sticker {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    text-align: center;
    width: 88px;
    height: 88px;
    border-radius: 999px;
    background-color: var(--tangerine);
    border: 2px solid var(--navy);
    color: var(--navy);
    font-family: {FONT_DISPLAY};
    font-size: 0.95rem;
    line-height: 1.05;
    text-transform: uppercase;
    padding: 0.5rem;
    transform: rotate(-12deg);
}}

/* Reduced motion preference */
@media (prefers-reduced-motion: reduce) {{
    *, *::before, *::after {{
        transition: none !important;
        animation: none !important;
    }}
}}

/* Responsive adjustments */
@media (max-width: 768px) {{
    [data-testid="stMainBlockContainer"],
    .block-container {{
        padding-left: 1rem !important;
        padding-right: 1rem !important;
    }}
    .swiss-card, .swiss-card-heavy, .swiss-card-muted, .surf-navy-panel {{
        padding: 1rem !important;
    }}
}}
</style>
"""

# Backward-compatible CSS alias for existing imports
SWISS_CSS = SURF_CSS


def inject_css() -> None:
    """Inject the Surf-Club editorial CSS stylesheet into Streamlit."""
    st.markdown(SURF_CSS, unsafe_allow_html=True)


def inject_swiss_theme() -> None:
    """Backward-compatible alias calling inject_css()."""
    inject_css()
