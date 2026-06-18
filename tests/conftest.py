import pytest
import asyncio
from unittest.mock import MagicMock, patch
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

@pytest.fixture
def mock_db():
    """Mock database connection"""
    with patch('db.connection.get_db') as mock:
        conn = MagicMock()
        mock.return_value = conn
        yield conn

@pytest.fixture
def mock_state():
    """Mock application state"""
    return {
        'currentFinanciamientos': [],
        'currentBeneficiarios': [],
        'currentUsuarios': [],
        'currentRecuperacion': [],
        'finPage': 1,
        'benPage': 1,
        'solPage': 1,
        'ME': {}
    }

@pytest.fixture(scope="session")
def event_loop():
    """Create event loop for async tests"""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()