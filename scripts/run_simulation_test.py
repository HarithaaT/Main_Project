"""
Run simulation trading on multiple symbols to evaluate model accuracy in real conditions.
This forces signal generation regardless of market status for testing.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Any

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.trading_system.core.config import get_config
from src.trading_system.core.orchestrator import MultiMarketOrchestrator, MarketRegion
from src.trading_system.models.feature_engineering import FeatureEngineer
from src.trading_system.models.runtime_predictor import RuntimeModelPredictor
from src.trading_system.analytics.paper_trade_logger import PaperTradeLogger

from loguru import logger as loguru_logger


async def run_symbol_analysis(
    symbol: str,
    region: MarketRegion,
    orchestrator: MultiMarketOrchestrator,
    feature_engineer: FeatureEngineer,
    model_predictor: RuntimeModelPredictor,
    paper_logger: PaperTradeLogger,
) -> dict[str, Any]:
    """Analyze a single symbol and generate trading signal."""
    result: dict[str, Any] = {
        "symbol": symbol,
        "region": region.value,
        "success": False,
        "signal": None,
        "confidence": None,
        "source": None,
    }

    try:
        # Fetch historical data
        historical_data = await orchestrator.get_historical_data(
            region, [symbol], timeframe="1Day", days_back=100
        )

        if historical_data is None or historical_data.empty:
            result["error"] = "No historical data"
            return result

        # Create features
        features = feature_engineer.create_technical_features(historical_data)

        if features.empty:
            result["error"] = "Feature engineering failed"
            return result

        latest_features = features.iloc[-1]

        # Generate signal using ML model
        try:
            if model_predictor.model is not None:
                prediction = model_predictor.predict(latest_features)
                if prediction is not None:
                    signal = prediction.signal
                    confidence = float(prediction.confidence)
                    source = prediction.model_name
                else:
                    signal = 0
                    confidence = 0.5
                    source = "model_failed"
            else:
                signal = 0
                confidence = 0.5
                source = "no_model"
        except Exception as e:
            loguru_logger.error(f"Error in model prediction: {e}")
            signal = 0
            confidence = 0.5
            source = "error"

        current_price = float(latest_features.get("close", 0.0) or 0.0)

        # Log audit event
        paper_logger.log_event(
            "signal_generated",
            {
                "symbol": symbol,
                "region": region.value,
                "signal": signal,
                "confidence": round(confidence, 6),
                "signal_source": source,
                "current_price": round(current_price, 4),
                "market_open": False,  # Forced simulation
            },
        )

        result.update(
            {
                "success": True,
                "signal": signal,
                "confidence": round(confidence, 6),
                "source": source,
                "price": current_price,
            }
        )

        return result

    except Exception as e:
        result["error"] = str(e)
        loguru_logger.error(f"Error analyzing {symbol}: {e}")
        return result


async def main() -> None:
    config = get_config()
    orchestrator = MultiMarketOrchestrator()
    feature_engineer = FeatureEngineer()
    model_predictor = RuntimeModelPredictor(
        artifacts_dir=config.ml_model_artifacts_dir,
        explicit_model_path=config.ml_model_file,
    )
    paper_logger = PaperTradeLogger(config.paper_trade_audit_dir)

    # Start orchestrator
    await orchestrator.start()

    # Test symbols across both markets
    watchlist: list[dict[str, Any]] = [
        {"symbol": "AAPL", "region": MarketRegion.US},
        {"symbol": "MSFT", "region": MarketRegion.US},
        {"symbol": "GOOGL", "region": MarketRegion.US},
        {"symbol": "TSLA", "region": MarketRegion.US},
        {"symbol": "SPY", "region": MarketRegion.US},
        {"symbol": "TCS", "region": MarketRegion.INDIA},
        {"symbol": "RELIANCE", "region": MarketRegion.INDIA},
    ]

    print("=" * 80)
    print("SIMULATION TRADING TEST - REAL MODEL INFERENCE")
    print("=" * 80)
    print(f"Model loaded: {model_predictor.model_name if model_predictor.model else 'NONE'}")
    print(f"Confidence threshold: {model_predictor.confidence_threshold}")
    print()

    results: list[dict[str, Any]] = []
    buy_signals = 0
    sell_signals = 0
    neutral_signals = 0
    confidences: list[float] = []

    for watchlist_item in watchlist:
        symbol: str = watchlist_item["symbol"]
        region: MarketRegion = watchlist_item["region"]

        print(f"Analyzing {symbol} ({region.value})...", end=" ", flush=True)

        result = await run_symbol_analysis(
            symbol, region, orchestrator, feature_engineer, model_predictor, paper_logger
        )

        if result["success"]:
            signal = result["signal"]
            confidence = result["confidence"]
            source = result["source"]

            if signal == 1:
                buy_signals += 1
                signal_text = "BUY "
            elif signal == -1:
                sell_signals += 1
                signal_text = "SELL"
            else:
                neutral_signals += 1
                signal_text = "HOLD"

            confidences.append(confidence)
            print(f"{signal_text} @ {confidence:.4f} ({source})")
            results.append(result)
        else:
            print(f"FAILED - {result.get('error', 'unknown error')}")

    await orchestrator.stop()

    print()
    print("=" * 80)
    print("SIMULATION RESULTS")
    print("=" * 80)
    print(f"Total symbols analyzed: {len(results)}")
    print(f"Buy signals: {buy_signals}")
    print(f"Sell signals: {sell_signals}")
    print(f"Hold signals: {neutral_signals}")

    if confidences:
        avg_confidence: float = sum(confidences) / len(confidences)
        max_confidence: float = max(confidences)
        min_confidence: float = min(confidences)
        print(f"\nConfidence statistics:")
        print(f"  Average: {avg_confidence:.4f}")
        print(f"  Max: {max_confidence:.4f}")
        print(f"  Min: {min_confidence:.4f}")

    action_signals = buy_signals + sell_signals
    action_rate = (action_signals / len(results)) * 100 if results else 0
    print(f"\nAction rate: {action_rate:.1f}% ({action_signals}/{len(results)} symbols)")
    print("=" * 80)
    print()


if __name__ == "__main__":
    asyncio.run(main())
