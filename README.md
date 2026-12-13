# InterviewIQ — AI Interview Coach

An AI-powered interview practice platform built in **Python** with **Streamlit**, **SQLite**, **Google Gemini**, **faster-whisper**, **OpenCV / MediaPipe**, and a strict **Swiss International Design System** (`#FFFFFF`, `#000000`, `#F2F2F2`, `#FF3000`).

Designed for college students, freshers, and internship/placement candidates to practise structured interviews, receive grounded six-criteria coaching feedback, review optional delivery observations, track real progress over time, and export Swiss-styled PDF performance reports.

---

## Implemented Features (Phases 1–7)

### Phase 1 — Foundation, Auth & Swiss UI/UX
- Eight-screen architecture: **Landing**, **Login/Register**, **Dashboard**, **Interview Setup**, **Interview Workspace**, **Performance Report**, **Progress Analytics**, and **Settings & Privacy**.
- `bcrypt` password hashing, validation, Demo Student quick-access account, and SQLite foreign-key cascade deletion.
- Strict International Typographic Style (`0px` border radius, rectangular grids, `Inter` typography, black/white/grey palette with `#FF3000` accent).

### Phase 2 — Adaptive AI Interviewer
- Supports **Technical**, **HR**, **Behavioural**, and **Mixed (Technical + HR)** interviews across difficulty levels and durations.
- Generates role-specific questions and adaptive follow-up questions based on the candidate's actual previous response, with atomic single-click progression in the Interview Workspace.
- Supports deterministic offline fallback when Gemini API is unavailable or disabled.

### Phase 3 — Resume & Job Description Analysis
- Validated `.pdf` (via `pypdf`) and `.docx` (via `python-docx`) upload handling (`<= 5 MB`, magic-byte verification, path-traversal filename sanitization).
- Extracts factual resume details (education, skills, projects, experience) separately from AI preparation notes, compares them against target job descriptions without fabricating credentials, and personalizes interview questions.

### Phase 4 — Six-Criteria AI Answer Evaluation
- Evaluates each answered turn independently on a **1.0–5.0** scale across:
  1. Relevance
  2. Clarity
  3. Answer Structure
  4. Completeness
  5. Technical Understanding
  6. Communication Quality
- Computes turn and session means deterministically in Python (`EvaluationService.compute_arithmetic_mean`).
- Distinguishes concise correct answers, technical misconceptions, partial answers, irrelevant replies, and honest admissions of not knowing (`"I don't know"`).
- Reuses existing evaluations automatically to prevent redundant API calls unless the user explicitly confirms re-evaluation.

### Phase 5 — Optional Speech & Snapshot Visual Analysis
- **Voice Answering:** Browser audio capture (`st.audio_input`), acoustic pause/duration analysis via `scipy`/`wave`, local-first speech-to-text via `faster-whisper` (cached lazily via `@st.cache_resource`), context-aware filler detection (`um`, `uh`, contextual `like`/`so`/`actually`/`basically`), and transcript review/editing prior to evaluation.
- **Opt-In Cloud Transcription:** Gemini audio transcription runs only if explicitly opted in by the user.
- **Snapshot Camera Check:** Opt-in single-snapshot framing & posture check using **MediaPipe Tasks** when `.task` models exist in `data/models/`, falling back cleanly to **OpenCV Haar** framing inspection with explicit limitations disclosed.
- Temporary audio files are deleted in `finally:` blocks and camera frames are discarded immediately after in-memory processing.

### Phase 6 — Performance Reports, Analytics & PDF Export
- **Comprehensive Reports:** InterviewIQ report header, overall rubric score, six-criteria breakdown, question-wise score distribution chart, weak-answer revision spotlight, JD gap context, and optional speech/visual summaries.
- **Read-Only Archive Protection:** Completed historical reports open read-only with evaluation/re-evaluation controls collapsed inside an explicit confirmation expander.
- **Real Progress Tracking:** `AnalyticsService` excludes incomplete (`in_progress`) and unevaluated sessions from score trends and criterion averages—never plotting `0.0` or synthetic progress. Supports side-by-side multi-session comparison and spoken delivery trends.
- **Swiss PDF Export:** Pure-Python `fpdf2` export generating clean vector reports while redacting API key patterns, local file paths, and omitting internal DB IDs/user emails.

### Phase 7 — Security, Concurrency, Configuration & Production Readiness
- SQLite `WAL` journal mode, `busy_timeout = 5000`, `timeout = 15.0`, and query indexes on sessions, turns, resumes, and reports.
- Thread-safe lazy caching of Whisper model weights and schema initialization (`@st.cache_resource`) with zero user-specific data stored in shared cache objects.
- Cross-user authorization checks, `SecretRedactionFilter` log scrubbing (env keys, bearer tokens, query parameters, bcrypt hashes), and `.streamlit/config.toml` hardening (`enableXsrfProtection = true`, `gatherUsageStats = false`, `maxUploadSize = 5`).

---

## Project Structure

```text
AI-InterviewCoach/
├── app.py                              # Main Streamlit entrypoint, @st.cache_resource setup & routing
├── requirements.txt                    # Pinned Python dependencies
├── pytest.ini                          # Pytest configuration
├── .env.example                        # Safe environment variable template (no real secrets)
├── .gitignore                          # Excludes .env, .venv, data/*.db, logs/, __pycache__/
├── .streamlit/
│   └── config.toml                     # XSRF, upload size, telemetry off, Swiss theme defaults
├── config/
│   ├── settings.py                     # Server-side env loading & Gemini configuration check
│   └── prompts.py                      # Structured Pydantic schemas & system prompts
├── src/
│   ├── ai/
│   │   ├── gemini_client.py            # Google GenAI SDK wrapper with retries & error mapping
│   │   └── fallbacks.py                # Deterministic offline fallbacks for testing/offline mode
│   ├── db/
│   │   ├── connection.py               # SQLite schema, WAL mode, busy timeout & query indexes
│   │   ├── models.py                   # Typed domain & projection dataclasses
│   │   └── repositories.py             # User, Session, Resume & Report SQLite repositories
│   ├── services/
│   │   ├── auth_service.py             # bcrypt registration, login, preferences & cascade deletion
│   │   ├── interviewer_service.py      # Adaptive session lifecycle & turn persistence
│   │   ├── resume_service.py           # PDF/DOCX text extraction & profile structuring
│   │   ├── jd_service.py               # Job description parsing & resume-JD gap comparison
│   │   ├── evaluation_service.py       # 6-criteria answer evaluation & session report builder
│   │   ├── speech_service.py           # faster-whisper STT, acoustic pauses & filler detection
│   │   ├── vision_service.py           # MediaPipe Tasks / OpenCV Haar snapshot framing checks
│   │   ├── analytics_service.py        # Cross-session trends, comparisons & dashboard insights
│   │   ├── pdf_export_service.py       # Swiss International PDF exporter (fpdf2)
│   │   └── sample_data.py              # Clearly labelled sample previews for brand-new users
│   ├── ui/
│   │   ├── theme.py                    # Swiss International CSS tokens & layout styles
│   │   ├── components.py               # Shared Swiss headers, badges, turn cards & eval controls
│   │   ├── icons.py                    # Functional Lucide-style SVG icons
│   │   └── pages/                      # 8 modular screen renderers (landing -> settings)
│   └── utils/
│       ├── logger.py                   # Rotating file & stream logger with SecretRedactionFilter
│       └── validators.py               # Email, password, filename & resume upload validation
└── tests/                              # Unit, security, fallback, UI smoke & server health suites
```

---

## Setup Instructions (Windows & PyCharm — Python 3.14.3)

### 1. Create and Activate the Virtual Environment
From the project root (`AI-InterviewCoach`):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Verify Python version (`3.14.3` verified in project development; Python `3.11+` compatible):
```powershell
.\.venv\Scripts\python.exe --version
```

### 2. Install Dependencies
```powershell
pip install -r requirements.txt
```

### 3. Configure `.env` Securely
Copy `.env.example` to `.env`:
```powershell
Copy-Item .env.example .env
```
Edit `.env` locally and set your Google AI Studio key (keep `.env` private; `.gitignore` excludes it from Git):
```env
GEMINI_API_KEY=your_actual_google_ai_studio_key
GEMINI_MODEL=gemini-2.5-flash
APP_ENV=production
DB_PATH=data/app.db
LOG_LEVEL=INFO
WHISPER_MODEL_SIZE=tiny
```

### 4. PyCharm Configuration
1. Open the `AI-InterviewCoach` folder in **PyCharm**.
2. Set the Project Interpreter (**Settings -> Project -> Python Interpreter -> Add Interpreter -> Add Local Interpreter -> Existing**) to `.venv\Scripts\python.exe`.
3. Add a Run Configuration (**Run -> Edit Configurations -> + -> Python**):
   - **Script / Module:** choose **module** `streamlit`
   - **Parameters:** `run app.py`
   - **Working directory:** `AI-InterviewCoach`

---

## Launching & Testing

### Launch Locally
```powershell
.\.venv\Scripts\Activate.ps1
streamlit run app.py
```
Open `http://localhost:8501` in your browser. Press `Ctrl + C` in the terminal to stop the server cleanly.

### Run Automated Checks
```powershell
# Syntax compilation check across all modules & tests
.\.venv\Scripts\python.exe -m compileall -q app.py config src tests

# Dependency consistency check
.\.venv\Scripts\python.exe -m pip check

# Complete automated test suite (Phases 1-7 + live Streamlit HTTP health check)
.\.venv\Scripts\python.exe -m pytest -v
```

> **Environment note:** When running inside restricted terminals that block loopback ports or `%USERPROFILE%\.streamlit`, run `pytest -k "not test_streamlit_server_startup_and_http_health_check"` for offline unit/integration suites and run full `pytest -v` directly in a normal Windows PowerShell / PyCharm terminal.

---

## Privacy, Security & Honest Limitations

### Privacy & Security Controls Implemented
- **Server-Side Keys Only:** `GEMINI_API_KEY` is read exclusively server-side via `python-dotenv`; never rendered in UI or exported to PDFs; masked in logs via `SecretRedactionFilter`.
- **Password & Data Ownership:** Passwords are salted and hashed with `bcrypt`. All repository queries scope sessions, resumes, turns, and reports strictly to the authenticated `user_id`.
- **Immediate Media Cleanup:** Uploaded audio bytes are transcribed from short-lived temporary `.wav` files removed in `finally:` blocks; snapshot frames are processed in memory and discarded immediately (`audio`/`video` files are not stored in SQLite).
- **Full Deletion Controls:** In **08 // SETTINGS & PRIVACY**, users can wipe all practice history/resumes or permanently delete their account with `ON DELETE CASCADE` database cleanup.

### Honest Technical Limitations
- **AI Coaching Signals, Not Scientific Grades:** Rubric scores (1.0–5.0) are structured coaching indicators to guide revision—not psychometric assessments or hiring guarantees. Offline fallback mode uses deterministic lexical/structural heuristics and explicitly indicates that it is not equivalent to Gemini semantic evaluation.
- **Speech Delivery Observations:** WPM, pauses (`>= 1.0s`), and filler counts measure mechanical speech cadence only and do not evaluate intelligence, fluency quality, or employability. First-run `faster-whisper` usage may require downloading the small model weights if not yet cached locally.
- **Snapshot Visual Analysis:** Camera checks analyze single user-captured snapshots rather than continuous video, and never infer emotion, personality, honesty, or identity. Without optional `.task` models in `data/models/`, OpenCV Haar fallback performs framing/centering checks only rather than shoulder/head-pose landmark tracking.
- **Local SQLite Scope:** SQLite (`WAL` mode) supports concurrent local Streamlit usage cleanly for student/single-node deployments; multi-instance cloud hosting across ephemeral containers would require swapping SQLite for an external managed database.

---

## Deployment Checklist (Local Windows & Streamlit Community Cloud)

### Option A — Local Windows / Lab Server
1. Ensure `.venv` is activated with `requirements.txt` installed and `.env` configured.
2. Run `.\.venv\Scripts\python.exe -m pytest -v` and confirm all checks pass.
3. Launch headless if serving on a machine/network:
   ```powershell
   streamlit run app.py --server.headless true --server.port 8501
   ```
4. Back up `data/app.db` periodically while the server is stopped (or using SQLite backup API when WAL is active).

### Option B — Streamlit Community Cloud
1. Push repository files to GitHub while keeping `.env` and `data/*.db` **untracked** (verified via `.gitignore`).
2. Create a new app pointing to `app.py` (Python 3.11+ or matching supported runtime; note optional heavy media models depend on cloud memory limits).
3. Add `GEMINI_API_KEY`, `GEMINI_MODEL`, and `APP_ENV=production` inside Streamlit **App Settings -> Secrets** (or environment variables) rather than committing secrets.
4. Note that Streamlit Community Cloud filesystems are ephemeral across restarts, so SQLite data stored on local disk does not persist across container rebuilds unless paired with external persistent storage.
