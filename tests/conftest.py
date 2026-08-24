"""Pytest configuration and fixtures."""

import pytest


@pytest.fixture
def sample_data():
    """Provide sample test data."""
    return {
        "prices": [100, 101, 102, 101, 100],
        "volumes": [1000, 1100, 900, 1050, 950],
    }


@pytest.fixture
def trading_config():
    """Provide sample trading configuration."""
    return {
        "initial_capital": 10000,
        "max_position_size": 0.05,
        "stop_loss_percent": 2.0,
        "take_profit_percent": 5.0,
    }
