import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from main import IntelligentTradingSystem
from src.trading_system.core.orchestrator import MarketRegion
from src.trading_system.execution.risk_manager import Position


def test_classify_actual_movement_labels() -> None:
    assert IntelligentTradingSystem._classify_actual_movement(100.0, 100.2) == 1
    assert IntelligentTradingSystem._classify_actual_movement(100.0, 99.8) == -1
    assert IntelligentTradingSystem._classify_actual_movement(100.0, 100.05) == 0


def test_resolve_pending_prediction_records_actual() -> None:
    system = IntelligentTradingSystem.__new__(IntelligentTradingSystem)
    captured: dict[str, object] = {}
    system._save_pending_predictions = lambda: None

    def _record_live_prediction(**kwargs):
        captured.update(kwargs)
        return {"recorded": True}

    system.digital_twin = SimpleNamespace(record_live_prediction=_record_live_prediction)
    system._pending_predictions = {
        "AAPL": {
            "prediction": 1,
            "confidence": 0.72,
            "price": 100.0,
        }
    }

    system._resolve_pending_prediction("AAPL", 100.3)

    assert captured["symbol"] == "AAPL"
    assert captured["prediction"] == 1
    assert captured["actual"] == 1
    assert abs(float(captured["confidence"]) - 0.72) < 1e-9
    assert system._pending_predictions == {}


def test_pending_prediction_state_persists(tmp_path) -> None:
    system = IntelligentTradingSystem.__new__(IntelligentTradingSystem)
    system._pending_predictions = {
        "MSFT": {
            "prediction": -1,
            "confidence": 0.61,
            "price": 412.5,
        }
    }
    system._pending_predictions_path = tmp_path / "pending_predictions.json"

    system._save_pending_predictions()
    system._pending_predictions = {}
    system._load_pending_predictions()

    assert system._pending_predictions["MSFT"]["prediction"] == -1


def test_reconcile_closed_positions_records_trade() -> None:
    system = IntelligentTradingSystem.__new__(IntelligentTradingSystem)
    recorded_trades = []
    compared = []
    audited = []
    closed_position = Position(
        symbol="AAPL",
        region=MarketRegion.US,
        quantity=5.0,
        entry_price=100.0,
        current_price=105.0,
        unrealized_pnl=0.0,
        realized_pnl=25.0,
    )

    system.risk_manager = SimpleNamespace(
        drain_closed_positions=lambda: [closed_position]
    )
    system.performance_tracker = SimpleNamespace(
        record_trade=lambda trade: recorded_trades.append(trade)
    )
    system.digital_twin = SimpleNamespace(
        compare_trading_strategies=lambda **kwargs: compared.append(kwargs) or {"divergence_pct": 0.0}
    )
    system._audit_event = lambda event_type, payload: audited.append((event_type, payload))
    system._position_metadata = {
        "AAPL": {
            "entry_time": datetime(2026, 3, 16, 10, 0, 0).isoformat(),
            "region": "us",
            "side": "buy",
            "confidence": 0.73,
            "signal_source": "ensemble",
            "paper_entry_price": 100.0,
            "paper_quantity": 5.0,
        }
    }

    system._reconcile_closed_positions()

    assert len(recorded_trades) == 1
    assert recorded_trades[0].symbol == "AAPL"
    assert recorded_trades[0].pnl == 25.0
    assert len(compared) == 1
    assert compared[0]["live_pnl"] == 25.0
    assert audited[0][0] == "position_closed"
