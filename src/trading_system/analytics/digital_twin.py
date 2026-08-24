"""
Digital Twin for Trading System
Real-time parallel simulation and validation of trading models
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Optional
from collections import deque

import numpy as np
import pandas as pd
from loguru import logger


class DigitalTwin:
    """
    Virtual replica of the trading system for risk-free testing and validation.
    
    Monitors:
    - Real-time model predictions vs actual outcomes
    - Paper trading vs live trading divergence
    - Model drift and degradation
    - Scenario simulations for stress testing
    """
    
    def __init__(
        self,
        window_size: int = 100,
        drift_threshold: float = 0.05,
        artifacts_dir: str = "artifacts/digital_twin",
    ):
        self.window_size = window_size
        self.drift_threshold = drift_threshold
        self.artifacts_dir = Path(artifacts_dir)
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)
        
        # Time-series buffers for monitoring
        self.prediction_buffer: deque[dict[str, Any]] = deque(maxlen=window_size)
        self.actual_buffer: deque[int] = deque(maxlen=window_size)
        self.confidence_buffer: deque[float] = deque(maxlen=window_size)
        self.paper_trade_buffer: deque[float] = deque(maxlen=window_size)
        self.live_trade_buffer: deque[float] = deque(maxlen=window_size)
        
        # Performance tracking
        self.metrics: dict[str, Any] = {
            "total_predictions": 0,
            "correct_predictions": 0,
            "prediction_accuracy": 0.0,
            "avg_confidence": 0.0,
            "paper_vs_live_diff": 0.0,
            "drift_score": 0.0,
            "last_updated": None,
        }
        
        # Scenario results cache
        self.scenario_results: dict[str, Any] = {}
        
        logger.info(
            f"Digital Twin initialized | Window: {window_size} | "
            f"Drift Threshold: {drift_threshold}"
        )
    
    def record_prediction(
        self,
        symbol: str,
        prediction: int,
        confidence: float,
        actual: Optional[int] = None,
    ) -> None:
        """
        Record a model prediction for tracking and validation.
        
        Args:
            symbol: Trading symbol
            prediction: Model prediction (1=buy, 0=hold/sell, -1=sell)
            confidence: Confidence score (0-1)
            actual: Actual outcome (if available)
        """
        entry: dict[str, Any] = {
            "timestamp": datetime.now().isoformat(),
            "symbol": symbol,
            "prediction": prediction,
            "confidence": confidence,
            "actual": actual,
            "correct": prediction == actual if actual is not None else None,
        }
        
        self.prediction_buffer.append(entry)
        self.confidence_buffer.append(confidence)
        self.metrics["total_predictions"] += 1
        
        if actual is not None:
            self.actual_buffer.append(actual)
            if prediction == actual:
                self.metrics["correct_predictions"] += 1
    
    def compare_paper_vs_live(
        self,
        paper_pnl: float,
        live_pnl: float,
        symbol: str,
    ) -> dict[str, Any]:
        """
        Compare paper trading performance vs live trading.
        
        Args:
            paper_pnl: Paper trading P&L
            live_pnl: Live trading P&L
            symbol: Trading symbol
            
        Returns:
            Comparison metrics
        """
        divergence = abs(paper_pnl - live_pnl) / max(abs(live_pnl), 1)
        
        comparison: dict[str, Any] = {
            "symbol": symbol,
            "timestamp": datetime.now().isoformat(),
            "paper_pnl": float(paper_pnl),
            "live_pnl": float(live_pnl),
            "divergence_pct": float(divergence * 100),
            "divergence_severity": self._classify_divergence(divergence),
        }
        
        self.paper_trade_buffer.append(paper_pnl)
        self.live_trade_buffer.append(live_pnl)
        
        return comparison
    
    def calculate_prediction_drift(self) -> dict[str, Any]:
        """
        Calculate model prediction drift over time.
        
        Returns:
            Drift metrics
        """
        if len(self.prediction_buffer) < 20:
            return {"drift_score": 0.0, "drift_trend": "insufficient_data"}
        
        # Split into recent and historical windows
        buffer_list = list(self.prediction_buffer)
        mid_point = len(buffer_list) // 2
        
        historical = buffer_list[:mid_point]
        recent = buffer_list[mid_point:]
        
        # Calculate accuracy for each period
        hist_correct = sum(1 for p in historical if p["correct"])
        recent_correct = sum(1 for p in recent if p["correct"])
        
        hist_accuracy = hist_correct / max(len(historical), 1)
        recent_accuracy = recent_correct / max(len(recent), 1)
        
        drift = abs(hist_accuracy - recent_accuracy)
        
        drift_metrics: dict[str, Any] = {
            "drift_score": float(drift),
            "historical_accuracy": float(hist_accuracy),
            "recent_accuracy": float(recent_accuracy),
            "drift_trend": self._classify_drift(drift),
            "threshold_exceeded": drift > self.drift_threshold,
        }
        
        self.metrics["drift_score"] = drift
        
        return drift_metrics
    
    def get_real_time_metrics(self) -> dict[str, Any]:
        """Get current performance metrics."""
        if self.metrics["total_predictions"] > 0:
            self.metrics["prediction_accuracy"] = (
                self.metrics["correct_predictions"] 
                / self.metrics["total_predictions"]
            )
        
        if self.confidence_buffer:
            self.metrics["avg_confidence"] = float(np.mean(self.confidence_buffer))
        
        if self.paper_trade_buffer and self.live_trade_buffer:
            self.metrics["paper_vs_live_diff"] = float(
                np.mean(np.array(self.paper_trade_buffer) 
                - np.array(self.live_trade_buffer))
            )
        
        self.metrics["last_updated"] = datetime.now().isoformat()
        
        return self.metrics.copy()
    
    def generate_performance_report(self) -> dict[str, Any]:
        """Generate comprehensive performance report."""
        predictions = list(self.prediction_buffer)
        
        report: dict[str, Any] = {
            "timestamp": datetime.now().isoformat(),
            "summary": {
                "total_predictions": self.metrics["total_predictions"],
                "correct_predictions": self.metrics["correct_predictions"],
                "accuracy": self.metrics["prediction_accuracy"],
                "avg_confidence": self.metrics["avg_confidence"],
                "drift_score": self.metrics["drift_score"],
            },
            "prediction_distribution": {
                "buy_signals": sum(1 for p in predictions if p["prediction"] == 1),
                "sell_signals": sum(1 for p in predictions if p["prediction"] == -1),
                "hold_signals": sum(1 for p in predictions if p["prediction"] == 0),
            },
            "drift_analysis": self.calculate_prediction_drift(),
            "recent_predictions": predictions[-10:] if predictions else [],
        }
        
        return report
    
    def save_metrics(self) -> Path:
        """Save digital twin metrics to file."""
        metrics_file = self.artifacts_dir / f"metrics_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        
        report = self.generate_performance_report()
        
        metrics_file.write_text(
            json.dumps(report, indent=2, default=str),
            encoding="utf-8",
        )
        
        logger.info(f"Digital Twin metrics saved: {metrics_file}")
        
        return metrics_file
    
    @staticmethod
    def _classify_divergence(divergence: float) -> str:
        """Classify paper vs live divergence severity."""
        if divergence < 0.05:
            return "minimal"
        elif divergence < 0.15:
            return "low"
        elif divergence < 0.30:
            return "moderate"
        else:
            return "severe"
    
    @staticmethod
    def _classify_drift(drift: float) -> str:
        """Classify model drift severity."""
        if drift < 0.02:
            return "stable"
        elif drift < 0.05:
            return "minor"
        elif drift < 0.10:
            return "moderate"
        else:
            return "severe"


class StressTestSimulator:
    """
    Simulate trading under various market stress scenarios.
    
    Tests model robustness against:
    - Market crashes
    - High volatility regimes
    - Black swan events
    - Sudden regime changes
    """
    
    def __init__(self, model: Any):
        self.model = model
        self.scenarios: dict[str, dict[str, Any]] = {}
    
    def add_scenario(
        self,
        name: str,
        data: pd.DataFrame,
        volatility_multiplier: float = 1.0,
        price_shock: float = 0.0,
    ) -> None:
        """
        Add a stress test scenario.
        
        Args:
            name: Scenario name
            data: Historical data
            volatility_multiplier: Multiply volatility by this factor
            price_shock: Apply price shock (positive/negative %)
        """
        shocked_data = data.copy()
        
        # Apply volatility multiplier
        if volatility_multiplier != 1.0:
            close_col = "close" if "close" in shocked_data.columns else shocked_data.columns[0]
            returns = shocked_data[close_col].pct_change()
            shocked_returns = returns * volatility_multiplier
            shocked_data[close_col] = data[close_col] * (1 + shocked_returns).cumprod()
        
        # Apply price shock
        if price_shock != 0.0:
            close_col = "close" if "close" in shocked_data.columns else shocked_data.columns[0]
            shocked_data[close_col] = shocked_data[close_col] * (1 + price_shock)
        
        self.scenarios[name] = {
            "name": name,
            "data": shocked_data,
            "volatility_multiplier": volatility_multiplier,
            "price_shock": price_shock,
        }
        
        logger.info(f"Stress scenario added: {name}")
    
    def run_scenarios(
        self,
        feature_engineer: Any,
    ) -> dict[str, Any]:
        """
        Run all stress scenarios and collect results.
        
        Returns:
            Scenario results and model performance under stress
        """
        results: dict[str, Any] = {}
        
        for scenario_name, scenario_data in self.scenarios.items():
            try:
                data = scenario_data["data"]
                features = feature_engineer.create_technical_features(data)
                
                if features.empty:
                    logger.warning(f"Empty features for scenario {scenario_name}")
                    continue
                
                predictions = self.model.predict(features)
                probabilities = self.model.predict_proba(features)[:, 1]
                avg_confidence = float(
                    np.mean(np.asarray(probabilities, dtype=float))
                )
                
                results[scenario_name] = {
                    "predictions": predictions.tolist(),
                    "probabilities": probabilities.tolist(),
                    "buy_signals": int(np.sum(predictions == 1)),
                    "sell_signals": int(np.sum(predictions == -1)),
                    "avg_confidence": avg_confidence,
                    "config": {
                        "volatility_multiplier": scenario_data["volatility_multiplier"],
                        "price_shock": scenario_data["price_shock"],
                    }
                }
            except Exception as e:
                logger.error(f"Error running scenario {scenario_name}: {e}")
                results[scenario_name] = {"error": str(e)}
        
        return results


class DriftDetector:
    """
    Detect and track model performance degradation over time.
    
    Identifies:
    - Prediction accuracy degradation
    - Feature distribution shifts
    - Confidence calibration issues
    - Regime change detection
    """
    
    def __init__(self, baseline_accuracy: float = 0.50, window_size: int = 100):
        self.baseline_accuracy = baseline_accuracy
        self.window_size = window_size
        self.accuracy_history: deque[int] = deque(maxlen=window_size)
        self.confidence_history: deque[float] = deque(maxlen=window_size)
    
    def update(self, prediction: int, actual: int, confidence: float) -> dict[str, Any]:
        """
        Update drift detector with new prediction.
        
        Returns:
            Drift analysis
        """
        correct = 1 if prediction == actual else 0
        
        self.accuracy_history.append(correct)
        self.confidence_history.append(confidence)
        
        return self.analyze_drift()
    
    def analyze_drift(self) -> dict[str, Any]:
        """Analyze current drift status."""
        if len(self.accuracy_history) < 20:
            return {
                "status": "insufficient_data",
                "drift_detected": False,
            }
        
        recent_accuracy = float(np.mean(list(self.accuracy_history)))
        accuracy_decline = self.baseline_accuracy - recent_accuracy
        
        # Calibration: compare confidence with actual accuracy
        avg_confidence = float(np.mean(list(self.confidence_history)))
        calibration_error = abs(avg_confidence - recent_accuracy)
        
        drift_detected = bool(
            accuracy_decline > 0.05 or calibration_error > 0.10
        )
        
        return {
            "status": "drift_detected" if drift_detected else "normal",
            "drift_detected": drift_detected,
            "recent_accuracy": float(recent_accuracy),
            "accuracy_decline": float(accuracy_decline),
            "avg_confidence": float(avg_confidence),
            "calibration_error": float(calibration_error),
            "recommendation": self._get_recommendation(
                drift_detected, accuracy_decline, calibration_error
            ),
        }
    
    @staticmethod
    def _get_recommendation(
        drift_detected: bool,
        accuracy_decline: float,
        calibration_error: float,
    ) -> str:
        """Generate recommendation based on drift analysis."""
        if not drift_detected:
            return "Continue normal operation"
        
        if accuracy_decline > 0.15:
            return "ALERT: Retrain model immediately"
        
        if accuracy_decline > 0.10:
            return "WARNING: Monitor closely, prepare retraining"
        
        if calibration_error > 0.20:
            return "Recalibrate confidence thresholds"
        
        return "Minor drift detected - continue monitoring"
