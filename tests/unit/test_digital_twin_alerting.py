import sys
import asyncio
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from main import IntelligentTradingSystem


def test_monitor_digital_twin_health_sends_warning_once() -> None:
    system = IntelligentTradingSystem.__new__(IntelligentTradingSystem)
    system.digital_twin = SimpleNamespace(
        get_health_report=lambda: {
            "system_status": "⚠️  WARNING - Drift Detected",
            "recommendations": ["Model retraining recommended due to drift"],
        }
    )
    system.notification_manager = MagicMock()
    system.notification_manager.send_alert_notification.return_value = True
    system._last_digital_twin_alert_status = None

    now = datetime(2026, 3, 16, 10, 0, 0)

    asyncio.run(system._monitor_digital_twin_health(current_time=now))
    asyncio.run(system._monitor_digital_twin_health(current_time=now))

    assert system.notification_manager.send_alert_notification.call_count == 1
    _, kwargs = system.notification_manager.send_alert_notification.call_args
    assert kwargs["priority"] == "high"


def test_monitor_digital_twin_health_uses_critical_priority() -> None:
    system = IntelligentTradingSystem.__new__(IntelligentTradingSystem)
    system.digital_twin = SimpleNamespace(
        get_health_report=lambda: {
            "system_status": "🔴 CRITICAL - Low Accuracy",
            "recommendations": ["Consider parameter tuning or model refinement"],
        }
    )
    system.notification_manager = MagicMock()
    system.notification_manager.send_alert_notification.return_value = True
    system._last_digital_twin_alert_status = None

    now = datetime(2026, 3, 16, 10, 5, 0)

    asyncio.run(system._monitor_digital_twin_health(current_time=now))

    system.notification_manager.send_alert_notification.assert_called_once()
    _, kwargs = system.notification_manager.send_alert_notification.call_args
    assert kwargs["priority"] == "critical"
