"""
Digital Twin Integration Example
Copy these patterns into your trading system
"""

from __future__ import annotations

import asyncio
from typing import Any

# Import digital twin components
from src.trading_system.analytics.digital_twin_orchestrator import (
    DigitalTwinOrchestrator,
)
from src.trading_system.models.model_validator import ModelValidator
from src.trading_system.models.feature_engineering import FeatureEngineer

# Import your ensemble model (loaded from saved models)
import joblib
from pathlib import Path


class TradingSystemWithDigitalTwin:
    """
    Example trading system integration with Digital Twin monitoring.
    This shows how to incorporate digital twin into your main trading loop.
    """

    def __init__(
        self,
        model_path: str | Path,
        artifacts_dir: str = "artifacts/digital_twin",
    ):
        """Initialize trading system with digital twin."""
        
        # Load ensemble model (or individual models)
        self.model = joblib.load(model_path)
        
        # Initialize components
        self.feature_engineer = FeatureEngineer()
        
        # Initialize Digital Twin Orchestrator
        self.digital_twin = DigitalTwinOrchestrator(
            model=self.model,
            feature_engineer=self.feature_engineer,
            window_size=100,
            drift_threshold=0.05,
        )
        
        # Load historical data for stress testing
        self.historical_data = None
    
    async def initialize_digital_twin(
        self,
        historical_data: Any,
    ) -> None:
        """
        Initialize digital twin with historical data.
        
        Args:
            historical_data: Historical OHLCV data for stress testing
        """
        self.historical_data = historical_data
        
        # Setup stress test scenarios
        self.digital_twin.setup_stress_tests(historical_data)
        
        # Start monitoring
        await self.digital_twin.start_monitoring(check_interval=60)
    
    async def execute_trade_with_monitoring(
        self,
        symbol: str,
        price: float,
        features: Any,
    ) -> dict[str, Any]:
        """
        Execute trade with digital twin monitoring.
        
        This is your main trading loop integrated with digital twin.
        
        Args:
            symbol: Trading symbol
            price: Current price
            features: Engineered features
            
        Returns:
            Trade execution result with digital twin analysis
        """
        
        # 1. Generate prediction from ensemble model
        prediction = self.model.predict([features])[0]
        confidence = self.model.predict_proba([features])[0, 1]
        
        # 2. Record prediction in digital twin
        prediction_result = self.digital_twin.record_live_prediction(
            symbol=symbol,
            prediction=prediction,
            confidence=confidence,
        )
        
        # 3. Check system health before trading
        health = self.digital_twin.get_health_report()
        
        # 4. Decision logic based on system health
        if "CRITICAL" in health["system_status"]:
            print(f"⚠️  CRITICAL system status detected!")
            print("Recommendations:")
            for rec in health["recommendations"]:
                print(f"  • {rec}")
            
            # Pause trading if system is critical
            return {
                "executed": False,
                "reason": "System health critical",
                "health": health["system_status"],
            }
        
        # 5. Execute trade if prediction is strong
        trade_result = None
        paper_pnl = 0.0
        live_pnl = 0.0
        
        if prediction == 1 and confidence > 0.65:  # Buy signal
            print(f"[BUY]  {symbol} @ {price} (conf: {confidence:.2%})")
            
            # Execute paper trade
            paper_pnl = await self.execute_paper_trade(symbol, "BUY", price)
            
            # Execute live trade
            live_pnl = await self.execute_live_trade(symbol, "BUY", price)
            
            trade_result = {
                "symbol": symbol,
                "action": "BUY",
                "price": price,
                "confidence": confidence,
                "paper_pnl": paper_pnl,
                "live_pnl": live_pnl,
            }
        
        elif prediction == -1 and confidence > 0.65:  # Sell signal
            print(f"[SELL] {symbol} @ {price} (conf: {confidence:.2%})")
            
            # Execute paper trade
            paper_pnl = await self.execute_paper_trade(symbol, "SELL", price)
            
            # Execute live trade
            live_pnl = await self.execute_live_trade(symbol, "SELL", price)
            
            trade_result = {
                "symbol": symbol,
                "action": "SELL",
                "price": price,
                "confidence": confidence,
                "paper_pnl": paper_pnl,
                "live_pnl": live_pnl,
            }
        
        else:
            print(f"[HOLD] {symbol} @ {price} (pred: {prediction}, conf: {confidence:.2%})")
        
        # 6. Compare paper vs live performance
        if trade_result:
            comparison = self.digital_twin.compare_trading_strategies(
                paper_pnl=paper_pnl,
                live_pnl=live_pnl,
                symbol=symbol,
            )
            
            # Alert if divergence is too high
            if comparison["divergence_pct"] > 20:
                print(
                    f"⚠️  High divergence for {symbol}: "
                    f"{comparison['divergence_pct']:.1f}%"
                )
        
        # 7. Return execution result
        return {
            "executed": trade_result is not None,
            "trade": trade_result,
            "prediction_check": prediction_result,
            "health": health["system_status"],
        }
    
    async def run_health_check(self) -> None:
        """
        Perform periodic health check and logging.
        Run this every hour or on-demand.
        """
        print("\n" + "=" * 80)
        print("DIGITAL TWIN HEALTH CHECK")
        print("=" * 80 + "\n")
        
        # Get health report
        health = self.digital_twin.get_health_report()
        
        # Display status
        print(f"Status: {health['system_status']}")
        
        # Display metrics
        print("\nReal-time Metrics:")
        for key, value in health["real_time_metrics"].items():
            if isinstance(value, float):
                print(f"  {key:25} : {value:,.4f}")
            else:
                print(f"  {key:25} : {value}")
        
        # Display drift analysis
        print("\nDrift Analysis:")
        for key, value in health["drift_analysis"].items():
            print(f"  {key:25} : {value}")
        
        # Display recommendations
        print("\nRecommendations:")
        for rec in health["recommendations"]:
            print(f"  ✓ {rec}")
        
        # Save metrics to file
        self.digital_twin.twin.save_metrics()
        
        print("\n" + "=" * 80 + "\n")
    
    async def run_stress_tests(self) -> None:
        """
        Run stress tests on your models.
        Run this weekly or when making model changes.
        """
        print("\n" + "=" * 80)
        print("STRESS TEST SIMULATION")
        print("=" * 80 + "\n")
        
        if self.historical_data is None:
            print("❌ Historical data not loaded. Cannot run stress tests.")
            return
        
        # Run all scenarios
        results = self.digital_twin.run_stress_tests()
        
        # Display results
        print("Scenario Results:")
        print("-" * 80)
        print(f"{'Scenario':<20} {'Buy Signals':>12} {'Avg Conf':>12} {'Status':<10}")
        print("-" * 80)
        
        for scenario_name, result in results.items():
            if "error" in result:
                status = f"❌ {result['error'][:20]}"
            else:
                status = "✅ OK"
            
            print(
                f"{scenario_name:<20} {result.get('buy_signals', 'N/A'):>12} "
                f"{result.get('avg_confidence', 0):.4f}{'>12'} {status:<10}"
            )
        
        print("\n" + "=" * 80 + "\n")
    
    # Mock methods - replace with your actual implementations
    
    async def execute_paper_trade(
        self,
        symbol: str,
        action: str,
        price: float,
    ) -> float:
        """Mock paper trading execution."""
        import random
        pnl = random.uniform(-100, 500)
        print(f"  📄 Paper trade executed: {symbol} {action} @ {price} (PnL: ${pnl:.2f})")
        return pnl
    
    async def execute_live_trade(
        self,
        symbol: str,
        action: str,
        price: float,
    ) -> float:
        """Mock live trading execution."""
        import random
        pnl = random.uniform(-100, 500)
        print(f"  💰 Live trade executed: {symbol} {action} @ {price} (PnL: ${pnl:.2f})")
        return pnl


# ============================================================================
# USAGE EXAMPLES
# ============================================================================

async def example_1_simple_monitoring():
    """Example 1: Simple monitoring setup."""
    
    print("\n📌 Example 1: Simple Monitoring Setup\n")
    
    # Initialize system (load from last training run)
    model_path = "artifacts/models/20260316_082507/ensemble_model.joblib"
    system = TradingSystemWithDigitalTwin(model_path)
    
    # Initialize with historical data
    import pandas as pd
    historical_data = pd.DataFrame({
        "close": [100 + i for i in range(252)],
        "volume": [1000000] * 252,
    })
    
    await system.initialize_digital_twin(historical_data)
    
    print("✅ System initialized with digital twin monitoring")
    print("   Ready for trading with real-time validation")


async def example_2_trading_loop():
    """Example 2: Integrate into trading loop."""
    
    print("\n📌 Example 2: Trading Loop Integration\n")
    
    model_path = "artifacts/models/20260316_082507/ensemble_model.joblib"
    system = TradingSystemWithDigitalTwin(model_path)
    
    # Mock feature data
    import numpy as np
    features = np.random.randn(10)
    
    # Execute trade with monitoring
    result = await system.execute_trade_with_monitoring(
        symbol="AAPL",
        price=150.00,
        features=features,
    )
    
    print(f"Trade result: {result['executed']}")
    if result.get("trade"):
        print(f"  Action: {result['trade']['action']}")
        print(f"  Confidence: {result['trade']['confidence']:.2%}")


async def example_3_health_monitoring():
    """Example 3: Periodic health checks."""
    
    print("\n📌 Example 3: Health Monitoring\n")
    
    model_path = "artifacts/models/20260316_082507/ensemble_model.joblib"
    system = TradingSystemWithDigitalTwin(model_path)
    
    # Run health check
    await system.run_health_check()


async def main():
    """Run all examples."""
    
    print("\n" + "=" * 80)
    print("DIGITAL TWIN INTEGRATION EXAMPLES")
    print("=" * 80)
    
    # Note: These are demonstration examples
    # Comment/uncomment to run specific examples
    
    try:
        # Uncomment to run:
        # await example_1_simple_monitoring()
        # await example_2_trading_loop()
        # await example_3_health_monitoring()
        
        print("\n✅ All examples completed successfully!")
        
    except Exception as e:
        print(f"\n❌ Error running examples: {e}")


if __name__ == "__main__":
    asyncio.run(main())
