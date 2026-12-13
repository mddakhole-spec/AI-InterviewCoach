"""Authentication, password management, and account privacy service."""

from __future__ import annotations

from dataclasses import dataclass

import bcrypt

from src.db.models import User
from src.db.repositories import UserRepository
from src.utils.validators import (
    validate_email,
    validate_full_name,
    validate_password,
)


@dataclass(frozen=True)
class AuthResult:
    """Result object returned by authentication operations."""

    success: bool
    message: str
    user: User | None = None


class AuthService:
    """Handles user registration, login verification, and data deletion."""

    def __init__(self, user_repo: UserRepository) -> None:
        self._user_repo = user_repo

    def register_user(self, email: str, full_name: str, password: str) -> AuthResult:
        """Validate inputs, hash password, and create a new user account."""
        name_check = validate_full_name(full_name)
        if not name_check.is_valid:
            return AuthResult(False, name_check.message)

        email_check = validate_email(email)
        if not email_check.is_valid:
            return AuthResult(False, email_check.message)

        pw_check = validate_password(password)
        if not pw_check.is_valid:
            return AuthResult(False, pw_check.message)

        if self._user_repo.get_by_email(email) is not None:
            return AuthResult(False, "An account with this email already exists.")

        password_hash = self._hash_password(password)
        user = self._user_repo.create_user(email=email, full_name=full_name, password_hash=password_hash)
        return AuthResult(True, "Account created successfully.", user=user)

    def authenticate_user(self, email: str, password: str) -> AuthResult:
        """Verify email and password against stored bcrypt hash."""
        email_check = validate_email(email)
        if not email_check.is_valid:
            return AuthResult(False, email_check.message)
        if not password:
            return AuthResult(False, "Password is required.")

        record = self._user_repo.get_by_email(email)
        if record is None:
            return AuthResult(False, "Invalid email or password.")

        user, stored_hash = record
        if not self._verify_password(password, stored_hash):
            return AuthResult(False, "Invalid email or password.")

        return AuthResult(True, "Signed in successfully.", user=user)

    def ensure_demo_user(self, demo_email: str = "demo@aicoach.local") -> User:
        """Return or create the local student demo account for evaluation."""
        existing = self._user_repo.get_by_email(demo_email)
        if existing is not None:
            return existing[0]
        demo_hash = self._hash_password("DemoPass123")
        return self._user_repo.create_user(
            email=demo_email,
            full_name="Aarav Sharma (Demo Student)",
            password_hash=demo_hash,
        )

    def update_preferences(
        self,
        user_id: int,
        full_name: str,
        speech_consent_default: bool,
        camera_consent_default: bool,
        auto_delete_audio: bool,
    ) -> AuthResult:
        """Validate and persist user profile and privacy settings."""
        name_check = validate_full_name(full_name)
        if not name_check.is_valid:
            return AuthResult(False, name_check.message)

        updated = self._user_repo.update_preferences(
            user_id=user_id,
            full_name=full_name,
            speech_consent_default=speech_consent_default,
            camera_consent_default=camera_consent_default,
            auto_delete_audio=auto_delete_audio,
        )
        if updated is None:
            return AuthResult(False, "User account not found.")
        return AuthResult(True, "Preferences saved.", user=updated)

    def change_password(self, user_id: int, email: str, current_password: str, new_password: str) -> AuthResult:
        """Verify current password and store a new hashed password."""
        record = self._user_repo.get_by_email(email)
        if record is None:
            return AuthResult(False, "User account not found.")
        _, stored_hash = record
        if not self._verify_password(current_password, stored_hash):
            return AuthResult(False, "Current password is incorrect.")

        pw_check = validate_password(new_password)
        if not pw_check.is_valid:
            return AuthResult(False, pw_check.message)

        self._user_repo.update_password_hash(user_id, self._hash_password(new_password))
        return AuthResult(True, "Password updated successfully.")

    def wipe_user_history(self, user_id: int) -> None:
        """Delete all saved interview history and resumes for a user."""
        self._user_repo.delete_user_data(user_id)

    def delete_account(self, user_id: int) -> None:
        """Permanently remove user account and all associated records."""
        self._user_repo.delete_user_account(user_id)

    @staticmethod
    def _hash_password(password: str) -> str:
        salt = bcrypt.gensalt()
        return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")

    @staticmethod
    def _verify_password(password: str, stored_hash: str) -> bool:
        try:
            return bcrypt.checkpw(password.encode("utf-8"), stored_hash.encode("utf-8"))
        except ValueError:
            return False
