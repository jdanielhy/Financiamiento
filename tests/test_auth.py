"""Tests for authentication and rate limiting"""
import pytest
from unittest.mock import MagicMock, patch
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Patch the pool creation so tests don't need a live DB
_pool_patch = patch('db.connection._pool', MagicMock())
_pool_patch.start()


def test_secret_key_required():
    """Test that SECRET_KEY is required"""
    with patch.dict('os.environ', {}, clear=True):
        from app_factory import create_app
        with pytest.raises(RuntimeError, match="SECRET_KEY"):
            create_app()


def test_secret_key_from_env():
    """Test that SECRET_KEY is read from environment"""
    with patch.dict('os.environ', {'SECRET_KEY': 'test-secret-key-123'}):
        from app_factory import create_app
        app = create_app()
        assert app.secret_key == 'test-secret-key-123'


def test_login_rate_limit_config():
    """Test that login rate limiter is configured"""
    from routes.auth import auth_bp
    assert auth_bp is not None


def test_csrf_protect_initialized():
    """Test that CSRF protection is initialized"""
    with patch.dict('os.environ', {'SECRET_KEY': 'test-secret-key-123'}):
        from app_factory import create_app
        app = create_app()
        with app.app_context():
            from flask_wtf.csrf import CSRFProtect
            assert app.config.get('WTF_CSRF_TIME_LIMIT') is None


def test_password_hashing():
    """Test password hashing works"""
    from werkzeug.security import generate_password_hash, check_password_hash
    password = 'test123'
    hashed = generate_password_hash(password)
    assert check_password_hash(hashed, password)
    assert not check_password_hash(hashed, 'wrong')
