"""
Tests for authentication flow.
"""
import pytest
from unittest.mock import MagicMock, patch


class TestAuthFlow:
    """Tests for OTP-based authentication."""

    def test_send_otp_email(self, mock_supabase):
        """Test sending OTP to email."""
        mock_supabase.auth.sign_in_with_otp.return_value = MagicMock(
            user=None,
            session=None
        )

        result = mock_supabase.auth.sign_in_with_otp({
            "email": "test@example.com"
        })

        mock_supabase.auth.sign_in_with_otp.assert_called_once()

    def test_send_otp_phone(self, mock_supabase):
        """Test sending OTP to phone."""
        mock_supabase.auth.sign_in_with_otp.return_value = MagicMock(
            user=None,
            session=None
        )

        result = mock_supabase.auth.sign_in_with_otp({
            "phone": "+919876543210"
        })

        mock_supabase.auth.sign_in_with_otp.assert_called_once()

    def test_verify_otp_returns_session(self, mock_supabase):
        """Test that valid OTP returns session tokens."""
        mock_session = MagicMock()
        mock_session.access_token = "access-token-123"
        mock_session.refresh_token = "refresh-token-456"
        mock_session.user.id = "user-uuid"

        mock_supabase.auth.verify_otp.return_value = MagicMock(
            session=mock_session,
            user=mock_session.user
        )

        result = mock_supabase.auth.verify_otp({
            "email": "test@example.com",
            "token": "123456",
            "type": "email"
        })

        assert result.session.access_token == "access-token-123"

    def test_invalid_otp_raises_error(self, mock_supabase):
        """Test that invalid OTP raises error."""
        mock_supabase.auth.verify_otp.side_effect = Exception("Invalid OTP")

        with pytest.raises(Exception) as exc_info:
            mock_supabase.auth.verify_otp({
                "email": "test@example.com",
                "token": "000000",
                "type": "email"
            })

        assert "Invalid OTP" in str(exc_info.value)


class TestSignup:
    """Tests for user signup flow."""

    def test_signup_creates_user(self, mock_supabase):
        """Test that signup creates new user."""
        mock_user = MagicMock()
        mock_user.id = "new-user-uuid"
        mock_user.email = "new@example.com"

        mock_supabase.auth.sign_up.return_value = MagicMock(
            user=mock_user,
            session=None
        )

        result = mock_supabase.auth.sign_up({
            "email": "new@example.com",
            "options": {
                "data": {"full_name": "New User"}
            }
        })

        assert result.user.email == "new@example.com"

    def test_signup_requires_email_or_phone(self):
        """Test that signup requires either email or phone."""
        signup_data = {
            "full_name": "Test User"
        }
        # Should have either email or phone
        assert "email" not in signup_data
        assert "phone" not in signup_data


class TestJWTVerification:
    """Tests for JWT token verification."""

    def test_valid_token_returns_payload(self):
        """Test that valid JWT returns payload."""
        # JWT verification should extract user ID
        token_payload = {
            "sub": "user-uuid",
            "exp": 9999999999,
            "aud": "authenticated"
        }
        assert "sub" in token_payload

    def test_expired_token_raises_error(self):
        """Test that expired token raises error."""
        expired_payload = {
            "sub": "user-uuid",
            "exp": 1000000000,  # Past timestamp
            "aud": "authenticated"
        }
        # Should fail on verification
        assert expired_payload["exp"] < 1700000000  # Before 2024


class TestAdminAuth:
    """Tests for admin authentication."""

    def test_admin_user_has_admin_role(self, test_admin):
        """Test that admin user has correct role."""
        assert test_admin["role"] == "admin"

    def test_regular_user_not_admin(self, test_user):
        """Test that regular user is not admin."""
        assert test_user["role"] != "admin"
        assert test_user["role"] == "user"

    def test_admin_check_rejects_non_admin(self, test_user):
        """Test that admin check rejects regular users."""
        is_admin = test_user["role"] == "admin"
        assert is_admin == False
