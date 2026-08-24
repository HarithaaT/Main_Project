"""Compatibility AI trader module used by legacy tests and orchestrator."""

from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import pandas as pd
from loguru import logger

from src.trading_system.data.alpaca_connector import AlpacaConnector
from src.trading_system.sentiment.sentiment_analyzer import SentimentAnalyzer


@dataclass
class _QuoteStats:
    alpaca_quotes: int = 0
    fallback_used: int = 0


class _CompatibilityDataManager:
    """Lightweight data manager exposing the legacy API expected by tests."""

    def __init__(self, alpaca_connector: Optional[AlpacaConnector] = None):
        self.alpaca = alpaca_connector or AlpacaConnector()
        self._stats = _QuoteStats()

    async def get_realtime_quote(self, symbol: str) -> Dict[str, Any]:
        market_data = await self.alpaca.get_market_data(symbol)
        if not market_data:
            self._stats.fallback_used += 1
            return {}

        self._stats.alpaca_quotes += 1
        return {
            "symbol": symbol,
            "price": float(market_data.get("current_price", 0.0) or 0.0),
            "open": float(market_data.get("current_price", 0.0) or 0.0),
            "high": float(market_data.get("current_price", 0.0) or 0.0),
            "low": float(market_data.get("current_price", 0.0) or 0.0),
            "volume": int(market_data.get("volume", 0) or 0),
            "timestamp": market_data.get("timestamp"),
            "source": "alpaca",
        }

    async def get_market_data_for_analysis(self, symbol: str, days: int = 60) -> Optional[pd.DataFrame]:
        historical = await self.alpaca.get_historical_data(symbol, days=days)
        if historical is None or historical.empty:
            return None

        quote = await self.get_realtime_quote(symbol)
        if quote and quote.get("price"):
            current_bar = pd.DataFrame(
                {
                    "open": [quote.get("open", quote["price"])],
                    "high": [quote.get("high", quote["price"])],
                    "low": [quote.get("low", quote["price"])],
                    "close": [quote["price"]],
                    "volume": [quote.get("volume", 0)],
                },
                index=[pd.Timestamp.now()],
            )
            return pd.concat([historical, current_bar])

        return historical

    def get_call_statistics(self) -> Dict[str, int]:
        return {
            "twelve_data_quotes": 0,
            "finnhub_quotes": 0,
            "alpaca_historical": 0,
            "fallback_used": self._stats.fallback_used,
            "alpaca_quotes": self._stats.alpaca_quotes,
        }


class EnhancedAITrader:
    """Backwards-compatible trader facade for legacy test modules."""

    def __init__(
        self,
        use_sentiment: bool = True,
        use_lstm: bool = False,
        sentiment_weight: float = 0.25,
        technical_weight: float = 0.75,
    ):
        self.use_sentiment = bool(use_sentiment)
        self.use_lstm = bool(use_lstm)
        self.sentiment_weight = float(sentiment_weight)
        self.technical_weight = float(technical_weight)

        if self.sentiment_weight + self.technical_weight <= 0:
            self.sentiment_weight = 0.25
            self.technical_weight = 0.75

        total = self.sentiment_weight + self.technical_weight
        self.sentiment_weight /= total
        self.technical_weight /= total

        self.alpaca_connector = AlpacaConnector()
        self.data_manager = _CompatibilityDataManager(self.alpaca_connector)

        self.sentiment_analyzer = SentimentAnalyzer(
            news_api_key=os.getenv("NEWS_API_KEY"),
            include_rss=False,
        )

    async def analyze_opportunity(
        self,
        symbol: str,
        market: str = "US",
        lookback_days: int = 60,
    ) -> Dict[str, Any]:
        market_data = await self.data_manager.get_market_data_for_analysis(symbol, days=lookback_days)
        if market_data is None or market_data.empty:
            return {
                "symbol": symbol,
                "market": market,
                "signal": "HOLD",
                "confidence": 0.0,
                "final_score": 0.0,
                "scores": {"technical": 0.0},
                "reasons": ["No market data available"],
                "data_points": 0,
            }

        technical_score = self._compute_technical_score(market_data)
        scores: Dict[str, float] = {"technical": technical_score}
        reasons: List[str] = []

        if technical_score > 0.1:
            reasons.append("Price momentum is positive")
        elif technical_score < -0.1:
            reasons.append("Price momentum is negative")
        else:
            reasons.append("Price momentum is neutral")

        sentiment_score = 0.0
        sentiment_confidence = 0.0
        if self.use_sentiment:
            sentiment_payload = await self.sentiment_analyzer.get_news_sentiment(symbol)
            sentiment_score = float(sentiment_payload.get("sentiment_score", 0.0) or 0.0)
            sentiment_confidence = float(sentiment_payload.get("confidence", 0.0) or 0.0)
            scores["sentiment"] = sentiment_score
            reasons.append(
                f"Sentiment is {sentiment_payload.get('sentiment_label', 'Neutral')} ({sentiment_score:.3f})"
            )

        final_score = (self.technical_weight * technical_score) + (self.sentiment_weight * sentiment_score)
        confidence = min(0.99, max(0.0, abs(final_score) * 1.5 + (sentiment_confidence * 0.2)))

        if final_score >= 0.15:
            signal = "BUY"
        elif final_score <= -0.15:
            signal = "SELL"
        else:
            signal = "HOLD"

        return {
            "symbol": symbol,
            "market": market,
            "signal": signal,
            "confidence": confidence,
            "final_score": final_score,
            "technical_score": technical_score,
            "sentiment_score": sentiment_score,
            "scores": scores,
            "reasons": reasons,
            "data_points": int(len(market_data)),
        }

    async def run(self, symbols: Optional[List[str]] = None, interval_seconds: int = 60) -> None:
        """Background loop used by orchestrator when legacy module is available."""
        symbols = symbols or ["AAPL", "MSFT", "GOOGL"]
        logger.info(f"EnhancedAITrader loop started for {len(symbols)} symbols")

        while True:
            try:
                for symbol in symbols:
                    result = await self.analyze_opportunity(symbol)
                    logger.info(
                        f"[{symbol}] signal={result.get('signal')} confidence={result.get('confidence', 0.0):.2f}"
                    )
                await asyncio.sleep(max(5, int(interval_seconds)))
            except asyncio.CancelledError:
                logger.info("EnhancedAITrader loop cancelled")
                raise
            except Exception as exc:
                logger.warning(f"EnhancedAITrader loop error: {exc}")
                await asyncio.sleep(max(5, int(interval_seconds)))

    @staticmethod
    def _compute_technical_score(data: pd.DataFrame) -> float:
        if data.empty or "close" not in data.columns:
            return 0.0

        close = pd.to_numeric(data["close"], errors="coerce").dropna()
        if close.empty:
            return 0.0

        short_window = min(10, len(close))
        long_window = min(30, len(close))

        short_ma = float(close.tail(short_window).mean())
        long_ma = float(close.tail(long_window).mean())
        last_price = float(close.iloc[-1])

        if long_ma == 0:
            return 0.0

        trend_component = (short_ma - long_ma) / long_ma
        price_component = (last_price - long_ma) / long_ma

        score = (0.6 * trend_component) + (0.4 * price_component)
        return max(-1.0, min(1.0, score))
