"""Clearly labelled deterministic fallback questions when Gemini is unavailable."""

from __future__ import annotations

import re

from config.prompts import (
    AdaptiveTurnDecision,
    CriterionScore,
    GeneratedQuestion,
    JobRequirementsProfile,
    ResumeJDGapAnalysis,
    ResumeProfile,
    TurnEvaluationSchema,
)

_FALLBACK_BANKS: dict[str, list[tuple[str, str]]] = {
    "Technical": [
        (
            "DATA STRUCTURES",
            "Explain the trade-offs between using a list and a dictionary (hash map) in Python. Give a concrete scenario where each is preferable.",
        ),
        (
            "DEBUGGING & PROBLEM SOLVING",
            "Describe how you would systematically isolate a bug in a function that passes small test inputs but fails on edge cases.",
        ),
        (
            "SOFTWARE DESIGN",
            "Why do we separate database access code from user-interface code in an application?",
        ),
        (
            "APIS & VALIDATION",
            "What input checks should you perform before processing user-submitted text or files in a web application?",
        ),
        (
            "COMPLEXITY & PERFORMANCE",
            "How would you optimize a loop that searches for matching items across two large lists?",
        ),
        (
            "TESTING & RELIABILITY",
            "What is the difference between a unit test and an integration test, and why are both useful?",
        ),
        (
            "VERSION CONTROL",
            "Why is it important to keep secrets like API keys out of Git commits using .env and .gitignore?",
        ),
    ],
    "HR": [
        (
            "SELF INTRODUCTION",
            "Introduce yourself in 60–90 seconds, highlighting your academic background, a project you built, and what you hope to learn in this role.",
        ),
        (
            "MOTIVATION & ROLE FIT",
            "What drew you to this specific role, and which skills from your coursework or projects align with it?",
        ),
        (
            "LEARNING AGILITY",
            "Tell me about a time you had to learn an unfamiliar tool or concept under a tight deadline. How did you approach it?",
        ),
        (
            "FEEDBACK RECEPTIVENESS",
            "Describe constructive criticism you received on a project or assignment and how you responded to it.",
        ),
        (
            "WORK PRIORITIZATION",
            "When you have multiple deadlines in the same week, how do you decide what to tackle first?",
        ),
        (
            "STRENGTHS & GROWTH",
            "What is one technical or communication skill you are actively working to improve right now, and how?",
        ),
        (
            "CLOSING GOALS",
            "What kind of team environment and mentorship helps you do your best work as a fresher?",
        ),
    ],
    "Behavioural": [
        (
            "OWNERSHIP & INITIATIVE",
            "Tell me about a challenging project where something went wrong unexpectedly. What actions did you personally take to resolve it?",
        ),
        (
            "TEAM COLLABORATION",
            "Describe a disagreement or differing technical opinion in a group project. How did your team reach a decision?",
        ),
        (
            "ADAPTABILITY",
            "Share a situation where requirements changed mid-way through a task. How did you adjust your plan?",
        ),
        (
            "TIME MANAGEMENT",
            "Tell me about a time you underestimated how long a task would take. What did you learn from the experience?",
        ),
        (
            "COMMUNICATION",
            "Describe a time you had to explain a technical concept to someone without a technical background.",
        ),
        (
            "ATTENTION TO QUALITY",
            "Give an example of a mistake you caught before submitting a project. How did you catch and fix it?",
        ),
        (
            "PERSEVERANCE",
            "Tell me about a problem you could not solve on the first attempt. What steps kept you moving forward?",
        ),
    ],
}


def _select_bank(category: str) -> list[tuple[str, str]]:
    if category in _FALLBACK_BANKS:
        return _FALLBACK_BANKS[category]
    # Mixed (Technical + HR): interleave Technical, HR, Behavioural
    tech = _FALLBACK_BANKS["Technical"]
    hr = _FALLBACK_BANKS["HR"]
    beh = _FALLBACK_BANKS["Behavioural"]
    mixed: list[tuple[str, str]] = []
    for i in range(max(len(tech), len(hr), len(beh))):
        if i < len(tech):
            mixed.append(tech[i])
        if i < len(hr):
            mixed.append(hr[i])
        if i < len(beh):
            mixed.append(beh[i])
    return mixed


def generate_fallback_initial_question(
    role_title: str,
    category: str,
    resume_context: str = "",
    jd_context: str = "",
) -> GeneratedQuestion:
    """Return a clearly labelled deterministic opening question when offline."""
    if resume_context.strip():
        return GeneratedQuestion(
            topic="RESUME PROJECT WALKTHROUGH [LOCAL FALLBACK]",
            question=(
                f"[{role_title}] Walk me through one key project or technical skill listed on your resume. "
                "What problem did it solve, and what was your personal contribution?"
            ),
            rationale="Offline fallback personalised prompt referencing uploaded resume.",
        )
    if jd_context.strip():
        return GeneratedQuestion(
            topic="ROLE ALIGNMENT [LOCAL FALLBACK]",
            question=(
                f"[{role_title}] Based on the target job description, which required skill are you most "
                "confident demonstrating today, and where are you currently building depth?"
            ),
            rationale="Offline fallback personalised prompt referencing job description.",
        )

    bank = _select_bank(category)
    topic, question = bank[0]
    return GeneratedQuestion(
        topic=f"{topic} [LOCAL FALLBACK]",
        question=f"[{role_title}] {question}",
        rationale="Deterministic local practice question (Gemini AI not active).",
    )


def generate_fallback_next_turn(
    role_title: str,
    category: str,
    core_questions_asked: int,
    followup_allowed: bool,
    last_answer: str,
    last_topic: str,
    resume_context: str = "",
    jd_context: str = "",
) -> AdaptiveTurnDecision:
    """Return either a simple length-based follow-up probe or next fallback core question."""
    word_count = len(last_answer.strip().split())
    if followup_allowed and word_count < 18:
        clean_topic = last_topic.replace(" [LOCAL FALLBACK]", "")
        return AdaptiveTurnDecision(
            ask_followup=True,
            topic=f"{clean_topic} — FOLLOW-UP [LOCAL FALLBACK]",
            question=(
                "Your previous answer was brief. Can you expand with a concrete example, "
                "reasoning, or trade-off from your coursework or projects?"
            ),
            decision_reason="Offline fallback triggered follow-up because the previous response was under 18 words.",
        )

    if core_questions_asked == 1 and jd_context.strip():
        return AdaptiveTurnDecision(
            ask_followup=False,
            topic="JD GAP PREPARATION [LOCAL FALLBACK]",
            question=(
                f"[{role_title}] Looking at the job description requirements you provided, how would you "
                "approach a task involving a tool or concept you have not used extensively yet?"
            ),
            decision_reason="Offline fallback probed JD alignment & learning readiness.",
        )
    if core_questions_asked == 2 and resume_context.strip():
        return AdaptiveTurnDecision(
            ask_followup=False,
            topic="RESUME TECHNICAL DEPTH [LOCAL FALLBACK]",
            question=(
                f"[{role_title}] Pick one technical decision or challenge from a project on your resume. "
                "What alternative approach did you consider, and why did you choose yours?"
            ),
            decision_reason="Offline fallback probed resume project trade-offs.",
        )

    bank = _select_bank(category)
    idx = core_questions_asked % len(bank)
    topic, question = bank[idx]
    return AdaptiveTurnDecision(
        ask_followup=False,
        topic=f"{topic} [LOCAL FALLBACK]",
        question=f"[{role_title}] {question}",
        decision_reason="Advanced to next local fallback core question.",
    )


_KNOWN_SKILLS: tuple[str, ...] = (
    "Python",
    "SQL",
    "SQLite",
    "PostgreSQL",
    "Git",
    "GitHub",
    "Streamlit",
    "FastAPI",
    "Flask",
    "Django",
    "HTML",
    "CSS",
    "JavaScript",
    "Java",
    "C++",
    "C",
    "Pandas",
    "NumPy",
    "Scikit-learn",
    "Machine Learning",
    "Data Analysis",
    "REST API",
    "Docker",
    "Linux",
    "Pytest",
    "Unit Testing",
    "OOP",
    "Data Structures",
    "Algorithms",
    "Excel",
    "Communication",
    "Problem Solving",
    "Teamwork",
)


def _extract_matching_skills(text: str) -> list[str]:
    found: list[str] = []
    for skill in _KNOWN_SKILLS:
        pattern = re.compile(rf"(?<!\w){re.escape(skill)}(?!\w)", re.IGNORECASE)
        if pattern.search(text):
            found.append(skill)
    return found


def fallback_extract_resume_profile(raw_text: str) -> ResumeProfile:
    """Deterministically extract explicitly present lines/keywords when offline."""
    lines = [ln.strip(" •-\t") for ln in raw_text.splitlines() if ln.strip()]
    skills = _extract_matching_skills(raw_text)

    edu_kw = ("b.tech", "b.e", "b.sc", "bca", "mca", "m.tech", "class 12", "cbse", "university", "college", "cgpa", "gpa", "degree", "diploma")
    proj_kw = ("project", "built", "developed", "implemented", "created", "application", "system")
    exp_kw = ("intern", "internship", "experience", "developer", "engineer", "worked", "volunteer", "lead")
    qual_kw = ("certif", "award", "winner", "hackathon", "merit", "scholarship", "course")

    education = [ln for ln in lines if any(k in ln.lower() for k in edu_kw)][:6]
    projects = [ln for ln in lines if any(k in ln.lower() for k in proj_kw)][:6]
    experience = [ln for ln in lines if any(k in ln.lower() for k in exp_kw)][:6]
    qualifications = [ln for ln in lines if any(k in ln.lower() for k in qual_kw)][:5]

    prep_notes = [
        "Be ready to walk through each listed project's architecture, inputs/outputs, and one bug you fixed.",
    ]
    if skills:
        prep_notes.append(f"Review fundamentals and trade-offs for your listed skills: {', '.join(skills[:6])}.")
    if not experience:
        prep_notes.append("Use coursework and academic projects to illustrate teamwork and ownership.")

    return ResumeProfile(
        education=education,
        skills=skills,
        projects=projects,
        experience=experience,
        qualifications=qualifications,
        preparation_notes=prep_notes,
    )


def fallback_analyze_jd(jd_text: str, role_title: str = "") -> JobRequirementsProfile:
    """Deterministically extract explicitly stated JD skills and requirement lines when offline."""
    lines = [ln.strip(" •-\t") for ln in jd_text.splitlines() if len(ln.strip()) > 10]
    skills = _extract_matching_skills(jd_text)
    qual_kw = ("degree", "bachelor", "graduate", "fresher", "student", "year", "qualification")
    qualifications = [ln for ln in lines if any(k in ln.lower() for k in qual_kw)][:5]
    responsibilities = [ln for ln in lines if ln not in qualifications][:6]

    role_label = role_title.strip() or "the target role"
    summary = (
        f"[LOCAL FALLBACK] Extracted {len(skills)} recognized skill keywords and "
        f"{len(responsibilities)} requirement lines from the provided {role_label} job description."
    )
    return JobRequirementsProfile(
        role_summary=summary,
        required_skills=skills,
        preferred_skills=[],
        key_responsibilities=responsibilities,
        qualifications=qualifications,
    )


def fallback_compare_resume_and_jd(
    resume_profile: ResumeProfile | None,
    jd_profile: JobRequirementsProfile,
) -> ResumeJDGapAnalysis:
    """Compare extracted resume skills against JD requirements deterministically."""
    resume_skills_lower = {s.lower(): s for s in (resume_profile.skills if resume_profile else [])}
    resume_blob = " ".join(
        (resume_profile.projects + resume_profile.experience + resume_profile.qualifications)
        if resume_profile
        else []
    ).lower()

    all_jd_skills = list(dict.fromkeys(jd_profile.required_skills + jd_profile.preferred_skills))
    matched: list[str] = []
    missing: list[str] = []
    for skill in all_jd_skills:
        s_low = skill.lower()
        if s_low in resume_skills_lower or s_low in resume_blob:
            matched.append(skill)
        else:
            missing.append(skill)

    if resume_profile is None:
        summary = (
            "[LOCAL FALLBACK] No resume was attached, so comparison reflects JD requirements only. "
            "Upload a resume to check skill alignment."
        )
    else:
        summary = (
            f"[LOCAL FALLBACK] Matched {len(matched)} of {len(all_jd_skills)} identified JD skills "
            f"against your extracted resume profile. {len(missing)} JD skills were not explicitly found "
            "in the uploaded resume."
        )

    focus_topics = [f"Prepare foundational examples and key concepts for: {s}" for s in missing[:4]]
    if matched:
        focus_topics.insert(0, f"Connect your real project experience to matched skills: {', '.join(matched[:4])}")

    return ResumeJDGapAnalysis(
        matched_skills=matched,
        missing_or_gap_skills=missing,
        transferable_evidence=[],
        honest_gap_summary=summary,
        recommended_focus_topics=focus_topics,
    )


def fallback_evaluate_turn(
    category: str,
    question_text: str,
    answer_text: str,
    question_topic: str = "",
    is_followup: bool = False,
    conversation_context: str = "",
) -> TurnEvaluationSchema:
    """Deterministic heuristic evaluation when Gemini AI is unconfigured/unavailable.

    Distinguishes admissions of not knowing, lack of practical experience, known
    misconceptions, irrelevant/low-substance answers, concise accurate answers, and
    unverified technical claims without inflating scores or fabricating experience.
    """
    cleaned = answer_text.strip()
    normalized = re.sub(r"[^\w\s']", " ", cleaned.lower())
    normalized = re.sub(r"\s+", " ", normalized).strip()
    words = re.findall(r"[A-Za-z0-9_+#.-]+", cleaned)
    word_count = len(words)

    topic_label = question_topic.replace(" [LOCAL FALLBACK]", "").strip() or "the prompt"

    # 1. Explicit admissions of not knowing or trivial non-answers
    dont_know_patterns = (
        r"\bi\s+(really\s+)?(do\s+not|don't|dont)\s+know\b",
        r"\b(have\s+)?no\s+idea\b",
        r"\bnot\s+sure\b",
        r"\b(haven't|have\s+not|never)\s+(studied|learned|covered|used)\b",
        r"\b(can't|cannot|don't|dont)\s+(remember|recall)\b",
        r"^(idk|na|n/a|none|nothing|skip|pass|no)$",
    )
    is_dont_know = word_count < 2 or any(re.search(pat, normalized) for pat in dont_know_patterns)

    # 2. Explicit admissions of lacking practical experience / projects
    no_experience_patterns = (
        r"\b(don't|do\s+not|dont)\s+have\s+(any\s+)?(projects?|experience|internships?|examples?)\b",
        r"\bno\s+(projects?|experience|internships?)\b",
        r"\b(haven't|have\s+not|never)\s+(built|done|completed|worked\s+on)\s+(any\s+)?(projects?|internships?)\b",
    )
    is_no_experience = (not is_dont_know) and any(re.search(pat, normalized) for pat in no_experience_patterns)

    # 3. Verifiable technical misconceptions (narrow, high-confidence rules)
    misconception_msg = _detect_technical_misconception(normalized)

    # 4. Verifiable core concept facts (only award confident technical credit when verified)
    verified_concepts = _detect_verified_concepts(question_text.lower(), normalized)

    # 5. Meaningful question & domain overlap (excluding generic meta nouns)
    stop_and_meta = {
        "explain", "describe", "would", "could", "about", "which", "where", "there",
        "their", "what", "when", "project", "projects", "example", "examples", "idea",
        "know", "question", "answer", "think", "really", "something", "anything", "thing",
        "have", "with", "from", "that", "this", "your", "into", "more", "most",
    }
    q_tokens = {
        tok.lower()
        for tok in re.findall(r"[A-Za-z0-9_+#]{4,}", question_text)
        if tok.lower() not in stop_and_meta
    }
    a_tokens = {tok.lower().strip(".,;:!?") for tok in words}
    substantive_overlap = q_tokens & a_tokens

    domain_vocab = {
        "python", "list", "lists", "tuple", "tuples", "dict", "dictionary", "hash",
        "hashable", "mutable", "immutable", "memory", "complexity", "sets", "sql",
        "sqlite", "database", "schema", "query", "api", "endpoint", "rest",
        "validation", "debug", "debugging", "breakpoint", "logging", "reproduce",
        "pytest", "mock", "mocks", "mocking", "unittest", "integration", "git",
        "commit", "branch", "function", "exception", "keyerror", "traceback",
        "algorithm", "loop", "iteration", "generator", "class", "object", "oop",
        "architecture", "module", "separation", "frontend", "backend", "fastapi", "docker",
    }
    hr_behavioural_vocab = {
        "team", "teammate", "conflict", "disagreement", "deadline", "prioritize",
        "priority", "feedback", "learned", "mistake", "responsibility", "ownership",
        "communication", "stakeholder", "plan", "goal", "coursework", "assignment",
        "challenge", "resolved", "solution", "outcome", "result", "collaborated",
        "mentorship", "adapt", "adapted", "schedule", "tested", "verified",
    }
    matched_domain = a_tokens & domain_vocab
    matched_hr = a_tokens & hr_behavioural_vocab
    has_relevant_vocab = bool(
        substantive_overlap
        or verified_concepts
        or (category in {"Technical", "Mixed (Technical + HR)"} and matched_domain)
        or (category in {"HR", "Behavioural", "Mixed (Technical + HR)"} and matched_hr)
    )

    reasoning_cues = (
        "because", "since", "therefore", "whereas", "while", "however",
        "for example", "such as", "first", "second", "finally", "result",
        "trade-off", "instead", "so that", "in order to",
    )
    has_reasoning = any(cue in normalized for cue in reasoning_cues)
    has_example = any(
        cue in normalized
        for cue in ("for example", "in my project", "i built", "i developed", "i used", "in coursework", "when i")
    )
    sentence_punct = any(ch in cleaned for ch in (".", ",", ";"))
    clear_sentence = word_count >= 3 and (sentence_punct or word_count <= 30)

    # Check if question explicitly asks multiple distinct parts
    is_multipart_question = (
        question_text.count("?") >= 2
        or any(
            cue in question_text.lower()
            for cue in ("when would you", "and what", "and how", "give a concrete", "why are both")
        )
    )

    # Score & generate answer-specific feedback based on classification
    if is_dont_know:
        rel = 1.0
        clar = 3.0 if clear_sentence else 1.5
        struct = 1.2
        comp = 1.0
        tech = 1.0
        comm = 3.0 if word_count >= 3 else 1.5
        strengths = f"[LOCAL FALLBACK] Candidly acknowledged unfamiliarity with {topic_label} rather than guessing."
        improvements = (
            f"[LOCAL FALLBACK] No substantive answer was given for {topic_label}. "
            "Review the core definition and one practical use case; in interviews, briefly state any "
            "related fundamentals you do know and how you would reason toward an answer."
        )
        rationale_lead = (
            f"Candidate stated '{cleaned[:80]}' without addressing {topic_label}, so Relevance, "
            "Completeness, and Technical Understanding are scored at the floor (1.0), while clear honest phrasing is kept separate."
        )
        tech_just = "[LOCAL FALLBACK] No technical reasoning or knowledge was demonstrated."
        rel_just = "[LOCAL FALLBACK] Response explicitly indicated not knowing rather than answering the question."
        comp_just = "[LOCAL FALLBACK] None of the requested question elements were addressed."

    elif is_no_experience:
        rel = 2.0
        clar = 3.5 if clear_sentence else 2.5
        struct = 1.6
        comp = 1.2
        tech = 1.2
        comm = 3.5
        strengths = (
            f"[LOCAL FALLBACK] Communicated honestly about lacking project experience on {topic_label} "
            "without inventing unsupported claims."
        )
        improvements = (
            "[LOCAL FALLBACK] Practical project experience was not demonstrated. Next time, pivot honestly "
            "to a small coursework exercise, lab assignment, or debugging task you have completed—never fabricate projects."
        )
        rationale_lead = (
            f"Honest admission ('{cleaned[:80]}') keeps Clarity/Communication separate, while Completeness "
            "and Technical Understanding remain low because no practical example was demonstrated."
        )
        tech_just = "[LOCAL FALLBACK] No practical technical or project application was demonstrated."
        rel_just = "[LOCAL FALLBACK] Directly responded to the prompt honestly, but could not supply a project example."
        comp_just = "[LOCAL FALLBACK] Requested project problem and personal contribution were not provided."

    elif misconception_msg is not None:
        rel = 3.0
        clar = 4.0 if clear_sentence else 2.8
        struct = 2.6 if has_reasoning else 2.2
        comp = 1.8
        tech = 1.3
        comm = 3.8 if clear_sentence else 2.8
        strengths = (
            f"[LOCAL FALLBACK] Attempted {topic_label} directly with clear phrasing, even though the technical claim is incorrect."
        )
        improvements = f"[LOCAL FALLBACK] {misconception_msg} Correct this core concept before revising advanced topics."
        rationale_lead = (
            f"{misconception_msg} Technical Understanding is scored low (1.3), independent of clear sentence delivery."
        )
        tech_just = f"[LOCAL FALLBACK] {misconception_msg}"
        rel_just = "[LOCAL FALLBACK] Addressed the topic asked, but relied on an inaccurate technical premise."
        comp_just = "[LOCAL FALLBACK] Core technical explanation is incorrect and omits accurate reasoning."

    elif not has_relevant_vocab:
        # Irrelevant short answer OR lengthy low-substance / off-topic text
        is_lengthy_filler = word_count >= 25
        rel = 1.6 if is_lengthy_filler else 1.2
        clar = 2.6 if clear_sentence else 2.0
        struct = 2.0 if (is_lengthy_filler and has_reasoning) else 1.4
        comp = 1.4
        tech = 1.4
        comm = 2.6 if clear_sentence else 2.2
        strengths = (
            "[LOCAL FALLBACK] Submitted a coherent sentence, though it did not connect to the question's topic."
        )
        improvements = (
            f"[LOCAL FALLBACK] The response lacked relevant concepts for {topic_label}. "
            + (
                "Avoid lengthy filler; focus directly on the technical/situational terms asked."
                if is_lengthy_filler
                else "Address the actual question directly with domain-specific reasoning."
            )
        )
        rationale_lead = (
            f"Response contained no substantive concept overlap with {topic_label}"
            + (" despite length; verbosity without relevant content is not rewarded." if is_lengthy_filler else ".")
        )
        tech_just = f"[LOCAL FALLBACK] No relevant technical or domain concepts for {topic_label} were observed."
        rel_just = "[LOCAL FALLBACK] Answer did not address the substance of the question."
        comp_just = "[LOCAL FALLBACK] Key concepts required by the prompt were missing."

    else:
        # Substantive, relevant response: distinguish verified precision vs unverified claims
        rel = 4.5 if (verified_concepts or substantive_overlap) else 3.8
        clar = 4.4 if clear_sentence else 3.4
        struct = 4.2 if (has_reasoning and has_example) else (3.8 if (has_reasoning or has_example) else 3.4)

        has_use_case_or_example = has_example or any(
            cue in normalized for cue in ("use ", "choose", "prefer", "when ", "scenario", "case", "application")
        )

        if verified_concepts:
            # Verified technical accuracy — concise correct answers are NOT penalized for brevity,
            # while multi-part questions require addressing the second part/use case for full completeness.
            if is_multipart_question and not has_use_case_or_example:
                comp = 3.2
            else:
                comp = 4.4 if (has_reasoning or has_use_case_or_example) else 4.1
            tech = 4.5 if (has_reasoning or len(verified_concepts) >= 2) else 4.3
            tech_just = f"[LOCAL FALLBACK] Verified accurate concept(s): {', '.join(verified_concepts)}."
            strengths = (
                f"[LOCAL FALLBACK] Accurately demonstrated {', '.join(verified_concepts)} for {topic_label} "
                + ("with concise, direct phrasing." if word_count <= 18 else "with supporting reasoning.")
            )
        elif category in {"HR", "Behavioural"}:
            comp = 4.2 if (has_reasoning and has_use_case_or_example) else (3.5 if (has_reasoning or has_use_case_or_example) else 3.0)
            tech = 3.5 if (has_reasoning or has_use_case_or_example) else 3.0
            tech_just = "[LOCAL FALLBACK] Non-technical HR/Behavioural prompt; evaluated for role/situational awareness."
            strengths = (
                f"[LOCAL FALLBACK] Addressed {topic_label} using relevant workplace/situational terms"
                + (" and clear reasoning." if has_reasoning else ".")
            )
        else:
            # Unverified technical claim: do NOT assume technical correctness!
            comp = 3.2 if (has_reasoning or has_use_case_or_example) else 2.8
            tech = 3.0
            tech_just = (
                "[LOCAL FALLBACK — UNVERIFIED] Response uses relevant domain terms, but local heuristics "
                "cannot verify technical accuracy; configure GEMINI_API_KEY for semantic verification."
            )
            strengths = (
                f"[LOCAL FALLBACK] Engaged with relevant domain terms for {topic_label}"
                + (" and structured reasoning." if has_reasoning else ".")
            )

        comm = 4.2 if (clear_sentence and word_count >= 5) else 3.6

        imp_parts: list[str] = []
        if is_multipart_question and not has_use_case_or_example:
            imp_parts.append(
                "Your core point is accurate, but the question also asked for practical context/when to apply it—add a brief use case."
            )
        elif not has_reasoning:
            imp_parts.append("Add brief cause-and-effect reasoning ('because...') to deepen your explanation.")
        if not has_use_case_or_example and category in {"Technical", "Behavioural", "Mixed (Technical + HR)"}:
            imp_parts.append("Ground your answer with one real example from coursework or a project you worked on.")
        if not verified_concepts and category in {"Technical", "Mixed (Technical + HR)"}:
            imp_parts.append("Run evaluation with Gemini AI configured in .env to verify deep technical correctness.")
        improvements = "[LOCAL FALLBACK] " + (" ".join(imp_parts) if imp_parts else "Well-structured and accurate response.")
        rationale_lead = (
            f"Evaluated on {topic_label} without penalizing brevity."
            if word_count <= 18
            else f"Evaluated on {topic_label} based on concept relevance, structure, and completeness."
        )
        rel_just = f"[LOCAL FALLBACK] Directly engaged with {topic_label}."
        comp_just = (
            "[LOCAL FALLBACK] Answered the main definition accurately, though a second prompt part/example was omitted."
            if (is_multipart_question and comp < 3.6)
            else "[LOCAL FALLBACK] Covered key response elements relative to the prompt."
        )

    if is_followup and conversation_context.strip():
        rationale_lead += " Follow-up evaluated independently within prior turn context without score carryover."

    example_outline = (
        "1. Situation/Context (from your own coursework or team task) -> 2. Your Specific Action -> 3. Measurable or Concrete Outcome"
        if category in {"Behavioural", "HR"}
        else f"1. Direct Answer for {topic_label} -> 2. Why/How It Works (trade-off or mechanism) -> 3. One Grounded Example"
    )

    criteria = [
        CriterionScore(criterion="Relevance", score=rel, justification=rel_just),
        CriterionScore(
            criterion="Clarity",
            score=clar,
            justification="[LOCAL FALLBACK] Assessed phrasing clarity independently of technical correctness and length.",
        ),
        CriterionScore(
            criterion="Answer Structure",
            score=struct,
            justification="[LOCAL FALLBACK] Evaluated logical flow, reasoning connectors, and example framing.",
        ),
        CriterionScore(criterion="Completeness", score=comp, justification=comp_just),
        CriterionScore(criterion="Technical Understanding", score=tech, justification=tech_just),
        CriterionScore(
            criterion="Communication Quality",
            score=comm,
            justification="[LOCAL FALLBACK] Assessed coherence and professional articulation.",
        ),
    ]

    return TurnEvaluationSchema(
        criteria=criteria,
        strengths=strengths,
        improvements=improvements,
        example_structure=example_outline,
        scoring_rationale=(
            f"[LOCAL FALLBACK EVALUATION] {rationale_lead} "
            "Heuristic rules cannot judge arbitrary technical claims with the semantic depth of Gemini AI."
        ),
    )


def _detect_technical_misconception(normalized: str) -> str | None:
    """Detect verifiable technical contradictions in common fresher CS answers."""
    checks: tuple[tuple[str, str], ...] = (
        (
            r"\btuples?\s+(are|is)\s+mutable\b",
            "Detected technical misconception: Python tuples are immutable, not mutable.",
        ),
        (
            r"\blists?\s+(are|is)\s+immutable\b",
            "Detected technical misconception: Python lists are mutable, not immutable.",
        ),
        (
            r"\bsets?\s+(allow|store|keep)\s+duplicates?\b",
            "Detected technical misconception: Python sets store unique elements and automatically discard duplicates.",
        ),
        (
            r"\b(dict|dictionary|hash\s*map)\s+keys?\s+(can|must)\s+be\s+mutable\b",
            "Detected technical misconception: Dictionary keys must be hashable (immutable), not mutable.",
        ),
        (
            r"\bunit\s+tests?\s+(require|must\s+use)\s+production\b",
            "Detected technical misconception: Unit tests isolate code with mocks/test fixtures rather than running against production systems.",
        ),
    )
    for pattern, message in checks:
        if re.search(pattern, normalized):
            return message
    return None


def _detect_verified_concepts(question_lower: str, normalized: str) -> list[str]:
    """Identify narrow, explicitly verifiable technical concepts present in the answer."""
    verified: list[str] = []
    if ("list" in question_lower or "tuple" in question_lower) and (
        re.search(r"\blists?\b[^.]{0,40}\bmutable\b", normalized)
        and re.search(r"\btuples?\b[^.]{0,40}\bimmutable\b", normalized)
    ):
        verified.append("list mutability vs tuple immutability")
    if ("hash" in question_lower or "dict" in question_lower or "set" in question_lower) and (
        re.search(r"\b(hash|hashable|o\s*\(\s*1\s*\)|constant\s+time)\b", normalized)
    ):
        verified.append("hashing / O(1) lookup")
    if ("unit test" in question_lower or "mock" in question_lower or "test" in question_lower) and (
        re.search(r"\b(isolate|isolated|mock|mocks|mocking|regression|verify|verifies)\b", normalized)
    ):
        verified.append("test isolation / verification")
    if ("bug" in question_lower or "debug" in question_lower or "edge case" in question_lower) and (
        re.search(r"\b(reproduce|breakpoint|logging|log|print|step|isolate|boundary|edge\s+case)\b", normalized)
    ):
        verified.append("systematic debugging / edge-case reproduction")
    return verified
