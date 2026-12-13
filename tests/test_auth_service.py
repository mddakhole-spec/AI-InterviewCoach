"""Unit and integration tests for AuthService."""

from __future__ import annotations

from pathlib import Path

from src.db.connection import init_db
from src.db.repositories import UserRepository
from src.services.auth_service import AuthService


def _make_auth_service(tmp_path: Path) -> AuthService:
    db_path = tmp_path / "auth_test.db"
    init_db(db_path)
    return AuthService(UserRepository(db_path))


def test_register_and_authenticate_success(tmp_path: Path) -> None:
    auth = _make_auth_service(tmp_path)
    reg = auth.register_user("student@example.com", "Student Name", "StrongPass1")
    assert reg.success is True
    assert reg.user is not None

    # Duplicate email rejected
    dup = auth.register_user("student@example.com", "Other Name", "StrongPass1")
    assert dup.success is False

    # Valid login
    login_ok = auth.authenticate_user("student@example.com", "StrongPass1")
    assert login_ok.success is True
    assert login_ok.user is not None and login_ok.user.email == "student@example.com"

    # Wrong password rejected
    login_bad = auth.authenticate_user("student@example.com", "WrongPass9")
    assert login_bad.success is False


def test_update_preferences_and_change_password(tmp_path: Path) -> None:
    auth = _make_auth_service(tmp_path)
    user = auth.register_user("prefs@example.com", "Initial Name", "InitialPass1").user
    assert user is not None

    pref_res = auth.update_preferences(
        user_id=user.id,
        full_name="Updated Name",
        speech_consent_default=True,
        camera_consent_default=False,
        auto_delete_audio=True,
    )
    assert pref_res.success is True
    assert pref_res.user is not None
    assert pref_res.user.full_name == "Updated Name"
    assert pref_res.user.speech_consent_default is True

    pw_bad = auth.change_password(user.id, user.email, "WrongCurrent1", "NewPass123")
    assert pw_bad.success is False

    pw_ok = auth.change_password(user.id, user.email, "InitialPass1", "NewPass123")
    assert pw_ok.success is True
    assert auth.authenticate_user(user.email, "NewPass123").success is True


def test_ensure_demo_user_idempotent(tmp_path: Path) -> None:
    auth = _make_auth_service(tmp_path)
    u1 = auth.ensure_demo_user()
    u2 = auth.ensure_demo_user()
    assert u1.id == u2.id
    assert u1.email == "demo@aicoach.local"
