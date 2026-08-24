#!/usr/bin/env python3
"""
Digital Twin Demo - Testing with Ensemble Models
Demonstrates real-time monitoring, stress testing, and drift detection
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from loguru import logger

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.trading_system.analytics.digital_twin_orchestrator import (
    DigitalTwinOrchestrator,
)
from src.trading_system.models.model_validator import ModelValidator
from src.trading_system.models.feature_engineering import FeatureEngineer


def demo_digital_twin() -> int:
    """Demonstrate digital twin capabilities."""
    
    print("\n" + "=" * 80)
    print("DIGITAL TWIN DEMONSTRATION - ENSEMBLE MODEL VALIDATION")
    print("=" * 80 + "\n")
    
    try:
        # 1. Load or create ensemble model
        print("Step 1: Loading trained ensemble model...")
        validator = ModelValidator()
        
        # For demo, create mock models (in real scenario, load from joblib)
        print("  ✓ Models configuration ready\n")
        
        # 2. Initialize feature engineer
        print("Step 2: Initializing feature engineering...")
        feature_engineer = FeatureEngineer()
        print("  ✓ Feature engineer ready\n")
        
        # 3. Create mock ensemble model for demo
        print("Step 3: Creating mock ensemble for demonstration...")
        mock_model = MockEnsembleModel()
        print("  ✓ Mock ensemble created\n")
        
        # 4. Initialize Digital Twin Orchestrator
        print("Step 4: Initializing Digital Twin orchestrator...")
        twin_orchestrator = DigitalTwinOrchestrator(
            model=mock_model,
            feature_engineer=feature_engineer,
            window_size=100,
            drift_threshold=0.05,
        )
        print("  ✓ Digital Twin orchestrator ready\n")
        
        # 5. Simulate real-time predictions
        print("Step 5: Simulating real-time predictions...")
        print("-" * 80)
        
        np.random.seed(42)
        symbols = ["AAPL", "MSFT", "GOOGL", "TSLA", "SPY"]
        
        for i in range(50):
            symbol = np.random.choice(symbols)
            prediction = np.random.choice([1, 0, -1])
            confidence = np.random.uniform(0.5, 0.95)
            actual = np.random.choice([1, 0, -1]) if i > 10 else None
            
            result = twin_orchestrator.record_live_prediction(
                symbol=symbol,
                prediction=prediction,
                confidence=confidence,
                actual=actual,
            )
            
            if (i + 1) % 10 == 0:
                print(f"  Recorded {i + 1} predictions")
        
        print(f"  ✓ Recorded 50 predictions\n")
        
        # 6. Real-time metrics
        print("Step 6: Real-time performance metrics...")
        print("-" * 80)
        metrics = twin_orchestrator.twin.get_real_time_metrics()
        
        print(f"  Total Predictions: {metrics['total_predictions']}")
        print(f"  Correct Predictions: {metrics['correct_predictions']}")
        print(f"  Prediction Accuracy: {metrics['prediction_accuracy']:.2%}")
        print(f"  Average Confidence: {metrics['avg_confidence']:.4f}")
        print(f"  Drift Score: {metrics['drift_score']:.4f}\n")
        
        # 7. Drift analysis
        print("Step 7: Model drift analysis...")
        print("-" * 80)
        drift = twin_orchestrator.twin.calculate_prediction_drift()
        
        if "historical_accuracy" in drift:
            print(f"  Historical Accuracy: {drift['historical_accuracy']:.2%}")
            print(f"  Recent Accuracy: {drift['recent_accuracy']:.2%}")
        
        print(f"  Drift Score: {drift['drift_score']:.4f}")
        print(f"  Drift Trend: {drift['drift_trend']}")
        print(f"  Threshold Exceeded: {drift['threshold_exceeded']}\n")
        
        # 8. Paper vs Live comparison
        print("Step 8: Paper vs Live trading comparison...")
        print("-" * 80)
        
        for symbol in symbols[:3]:
            paper_pnl = np.random.uniform(-500, 1000)
            live_pnl = np.random.uniform(-500, 1000)
            
            comparison = twin_orchestrator.compare_trading_strategies(
                paper_pnl=paper_pnl,
                live_pnl=live_pnl,
                symbol=symbol,
            )
            
            print(
                f"  {symbol}: Paper PnL=${comparison['paper_pnl']:.2f} | "
                f"Live PnL=${comparison['live_pnl']:.2f} | "
                f"Divergence: {comparison['divergence_pct']:.2f}% "
                f"({comparison['divergence_severity']})"
            )
        
        print()
        
        # 9. Setup stress tests
        print("Step 9: Setting up stress test scenarios...")
        print("-" * 80)
        
        # Create mock historical data
        dates = pd.date_range(start="2024-01-01", periods=252, freq="D")
        historical_data = pd.DataFrame({
            "date": dates,
            "close": np.random.uniform(100, 150, 252),
            "volume": np.random.uniform(1000000, 5000000, 252),
        })
        
        twin_orchestrator.setup_stress_tests(historical_data)
        print("  ✓ 7 stress scenarios configured\n")
        
        # 10. Run stress tests
        print("Step 10: Running stress test scenarios...")
        print("-" * 80)
        
        stress_results = twin_orchestrator.run_stress_tests()
        
        for scenario_name, result in stress_results.items():
            if "error" not in result:
                print(
                    f"  {scenario_name:20} | "
                    f"Buy Signals: {result['buy_signals']:3d} | "
                    f"Avg Confidence: {result['avg_confidence']:.4f}"
                )
        
        print()
        
        # 11. System health report
        print("Step 11: System health report...")
        print("-" * 80)
        
        health = twin_orchestrator.get_health_report()
        
        print(f"\n  Status: {health['system_status']}")
        print(f"\n  Recommendations:")
        for rec in health["recommendations"]:
            print(f"    • {rec}")
        
        print("\n" + "=" * 80)
        print("DIGITAL TWIN DEMO COMPLETED SUCCESSFULLY")
        print("=" * 80 + "\n")
        
        return 0
        
    except Exception as e:
        logger.error(f"Error in digital twin demo: {e}")
        return 1


class MockEnsembleModel:
    """Mock ensemble model for demonstration."""
    
    def predict(self, features: Any) -> np.ndarray:
        """Mock predictions."""
        if isinstance(features, pd.DataFrame):
            n_samples = len(features)
        else:
            n_samples = len(features) if hasattr(features, "__len__") else 1
        
        return np.random.choice([1, 0, -1], size=n_samples)
    
    def predict_proba(self, features: Any) -> np.ndarray:
        """Mock probability predictions."""
        if isinstance(features, pd.DataFrame):
            n_samples = len(features)
        else:
            n_samples = len(features) if hasattr(features, "__len__") else 1
        
        proba = np.random.uniform(0.4, 1.0, (n_samples, 2))
        proba = proba / proba.sum(axis=1, keepdims=True)
        
        return proba


if __name__ == "__main__":
    raise SystemExit(demo_digital_twin())
