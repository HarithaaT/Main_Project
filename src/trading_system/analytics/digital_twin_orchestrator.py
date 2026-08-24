"""
Digital Twin Integration for Trading System
Seamlessly integrates monitoring, validation, and stress testing
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any, Optional

import pandas as pd
from loguru import logger

from .digital_twin import DigitalTwin, StressTestSimulator, DriftDetector


class DigitalTwinOrchestrator:
    """
    Main orchestrator for digital twin operations.
    Coordinates real-time monitoring, validation, and reporting.
    """
    
    def __init__(
        self,
        model: Any,
        feature_engineer: Any,
        window_size: int = 100,
        drift_threshold: float = 0.05,
    ):
        self.model = model
        self.feature_engineer = feature_engineer
        
        # Initialize components
        self.twin = DigitalTwin(
            window_size=window_size,
            drift_threshold=drift_threshold,
        )
        self.drift_detector = DriftDetector(
            baseline_accuracy=0.50,
            window_size=window_size,
        )
        self.stress_simulator = StressTestSimulator(model)
        
        # Monitoring state
        self.is_monitoring = False
        self.monitoring_task: Optional[asyncio.Task[Any]] = None
        
        logger.info("Digital Twin Orchestrator initialized")
    
    async def start_monitoring(self, check_interval: int = 60) -> None:
        """
        Start continuous real-time monitoring.
        
        Args:
            check_interval: Seconds between checks
        """
        self.is_monitoring = True
        logger.info(f"Digital Twin monitoring started (interval: {check_interval}s)")
        
        while self.is_monitoring:
            try:
                await asyncio.sleep(check_interval)
                
                # Check for drift
                if len(self.twin.prediction_buffer) > 0:
                    drift_analysis = self.twin.calculate_prediction_drift()
                    
                    if drift_analysis.get("threshold_exceeded"):
                        logger.warning(
                            f"Model drift detected! Drift score: "
                            f"{drift_analysis['drift_score']:.4f}"
                        )
                
                # Save metrics
                self.twin.save_metrics()
                
            except Exception as e:
                logger.error(f"Error in digital twin monitoring: {e}")
    
    def stop_monitoring(self) -> None:
        """Stop real-time monitoring."""
        self.is_monitoring = False
        logger.info("Digital Twin monitoring stopped")
    
    def record_live_prediction(
        self,
        symbol: str,
        prediction: int,
        confidence: float,
        actual: Optional[int] = None,
    ) -> dict[str, Any]:
        """
        Record a live market prediction.
        
        Args:
            symbol: Trading symbol
            prediction: Model prediction
            confidence: Confidence score
            actual: Actual outcome (if known)
            
        Returns:
            Analysis results
        """
        # Record in digital twin
        self.twin.record_prediction(symbol, prediction, confidence, actual)
        
        # Update drift detector if actual is available
        drift_analysis = {}
        if actual is not None:
            drift_analysis = self.drift_detector.update(
                prediction, actual, confidence
            )
        
        return {
            "recorded": True,
            "symbol": symbol,
            "timestamp": datetime.now().isoformat(),
            "drift_status": drift_analysis,
        }
    
    def compare_trading_strategies(
        self,
        paper_pnl: float,
        live_pnl: float,
        symbol: str,
    ) -> dict[str, Any]:
        """
        Compare paper vs live trading performance.
        
        Args:
            paper_pnl: Paper trading profit/loss
            live_pnl: Live trading profit/loss
            symbol: Trading symbol
            
        Returns:
            Comparison analysis
        """
        comparison = self.twin.compare_paper_vs_live(paper_pnl, live_pnl, symbol)
        
        if comparison["divergence_pct"] > 20:
            logger.warning(
                f"High divergence between paper and live trading for {symbol}: "
                f"{comparison['divergence_pct']:.2f}%"
            )
        
        return comparison
    
    def setup_stress_tests(
        self,
        historical_data: pd.DataFrame,
    ) -> None:
        """
        Set up common stress test scenarios.
        
        Args:
            historical_data: Historical price data
        """
        scenarios = {
            "base_case": {
                "volatility_multiplier": 1.0,
                "price_shock": 0.0,
            },
            "increased_volatility": {
                "volatility_multiplier": 1.5,
                "price_shock": 0.0,
            },
            "high_volatility": {
                "volatility_multiplier": 2.0,
                "price_shock": 0.0,
            },
            "market_crash": {
                "volatility_multiplier": 2.0,
                "price_shock": -0.20,
            },
            "black_swan": {
                "volatility_multiplier": 3.0,
                "price_shock": -0.30,
            },
            "flash_crash": {
                "volatility_multiplier": 3.0,
                "price_shock": -0.10,
            },
            "rapid_recovery": {
                "volatility_multiplier": 1.5,
                "price_shock": 0.15,
            },
        }
        
        for scenario_name, config in scenarios.items():
            self.stress_simulator.add_scenario(
                name=scenario_name,
                data=historical_data,
                volatility_multiplier=config["volatility_multiplier"],
                price_shock=config["price_shock"],
            )
        
        logger.info(f"Set up {len(scenarios)} stress test scenarios")
    
    def run_stress_tests(self) -> dict[str, Any]:
        """
        Run all configured stress tests.
        
        Returns:
            Stress test results
        """
        logger.info("Running stress tests...")
        
        results = self.stress_simulator.run_scenarios(self.feature_engineer)
        
        logger.info(f"Completed stress tests on {len(results)} scenarios")
        
        return results
    
    def get_health_report(self) -> dict[str, Any]:
        """
        Get comprehensive system health report.
        
        Returns:
            Health metrics and status
        """
        real_time = self.twin.get_real_time_metrics()
        drift = self.twin.calculate_prediction_drift()
        drift_detector_analysis = self.drift_detector.analyze_drift()
        
        return {
            "timestamp": datetime.now().isoformat(),
            "system_status": self._determine_status(
                real_time,
                drift,
                drift_detector_analysis,
            ),
            "real_time_metrics": real_time,
            "drift_analysis": drift,
            "drift_detector_analysis": drift_detector_analysis,
            "recommendations": self._generate_recommendations(
                real_time,
                drift,
                drift_detector_analysis,
            ),
        }
    
    @staticmethod
    def _determine_status(
        real_time: dict[str, Any],
        drift: dict[str, Any],
        drift_detector_analysis: dict[str, Any],
    ) -> str:
        """Determine overall system status."""
        if drift.get("threshold_exceeded") or drift_detector_analysis.get(
            "drift_detected"
        ):
            return "⚠️  WARNING - Drift Detected"
        
        if real_time.get("prediction_accuracy", 0) < 0.45:
            return "🔴 CRITICAL - Low Accuracy"
        
        if real_time.get("prediction_accuracy", 0) < 0.50:
            return "🟡 CAUTION - Below Baseline"
        
        return "🟢 HEALTHY - Normal Operation"
    
    @staticmethod
    def _generate_recommendations(
        real_time: dict[str, Any],
        drift: dict[str, Any],
        drift_detector_analysis: dict[str, Any],
    ) -> list[str]:
        """Generate actionable recommendations."""
        recommendations: list[str] = []
        
        if drift.get("threshold_exceeded"):
            recommendations.append("Model retraining recommended due to drift")
        
        if drift_detector_analysis.get("drift_detected"):
            recommendations.append(
                drift_detector_analysis.get("recommendation", "")
            )
        
        if real_time.get("paper_vs_live_diff", 0) > 0.15:
            recommendations.append(
                "Investigate divergence between paper and live trading"
            )
        
        if real_time.get("prediction_accuracy", 0) < 0.50:
            recommendations.append("Consider parameter tuning or model refinement")
        
        if not recommendations:
            recommendations.append("Continue normal operation - system healthy")
        
        return recommendations
