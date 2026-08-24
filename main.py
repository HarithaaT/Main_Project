"""
Main Trading System Entry Point
Orchestrates all components of the intelligent trading system
"""
import asyncio
import json
import signal
import sys
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from loguru import logger

# Add current directory to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.trading_system.core.config import (
    get_config,
    get_credential_readiness,
    validate_live_trading_requirements,
)
from src.trading_system.core.orchestrator import MultiMarketOrchestrator, MarketRegion
from src.trading_system.execution.risk_manager import RiskManager
from src.trading_system.models.feature_engineering import FeatureEngineer
from src.trading_system.models.runtime_predictor import RuntimeModelPredictor
from src.trading_system.analytics.paper_trade_logger import PaperTradeLogger
from src.trading_system.analytics.performance_tracker import TradeRecord
from src.trading_system.analytics.performance_tracker import PerformanceTracker
from src.trading_system.analytics.digital_twin_orchestrator import DigitalTwinOrchestrator
from src.trading_system.notifications.notification_manager import NotificationManager
from src.trading_system.utils.security import redact_text

class IntelligentTradingSystem:
    """Main trading system coordinator"""
    
    def __init__(self):
        self.config = get_config()
        self.orchestrator = MultiMarketOrchestrator()
        self.risk_manager = RiskManager()
        self.feature_engineer = FeatureEngineer()
        self.model_predictor = RuntimeModelPredictor(
            artifacts_dir=self.config.ml_model_artifacts_dir,
            explicit_model_path=self.config.ml_model_file,
            confidence_threshold=self.config.ml_signal_confidence_threshold,
        )
        self.paper_trade_logger = PaperTradeLogger(self.config.paper_trade_audit_dir)
        self.performance_tracker = PerformanceTracker()
        self.digital_twin = DigitalTwinOrchestrator(
            model=self.model_predictor,
            feature_engineer=self.feature_engineer,
            window_size=100,
            drift_threshold=0.05,
        )
        self.notification_manager = NotificationManager()
        self._digital_twin_task: Optional[asyncio.Task[Any]] = None
        self._last_digital_twin_alert_status: Optional[str] = None
        self._pending_predictions: dict[str, dict[str, Any]] = {}
        self._position_metadata: dict[str, dict[str, Any]] = {}
        self._pending_predictions_path = Path(self.config.paper_trade_audit_dir) / "pending_predictions.json"
        self._runtime_mode_path = Path("data/runtime_mode.json")
        self._runtime_mode: str = "live" if self.config.live_trading_enabled else "paper"
        self._last_runtime_mode_log: Optional[str] = None
        
        self._running = False
        self._setup_logging()
        self._load_pending_predictions()
        
    def _setup_logging(self):
        """Configure logging"""
        log_format = "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>"

        if self.config.log_redaction_enabled:
            logger.configure(
                patcher=lambda record: record.update(message=redact_text(record["message"]))
            )
        
        logger.remove()  # Remove default handler
        logger.add(
            sys.stdout,
            format=log_format,
            level=self.config.log_level,
            colorize=True
        )
        
        # File logging
        if self.config.file_logging_enabled:
            logger.add(
                "logs/trading_system_{time:YYYY-MM-DD}.log",
                format=log_format,
                level="INFO",
                rotation="1 day",
                retention=f"{self.config.log_retention_days} days",
                compression="zip"
            )
        
        logger.info("Logging configured")

    def _log_credential_readiness(self):
        """Log set/missing credential status without exposing any values."""
        readiness = get_credential_readiness()
        logger.info("Credential readiness summary (set/missing only):")
        for key in sorted(readiness.keys()):
            logger.info(f"  {key}: {'SET' if readiness[key] else 'MISSING'}")

    def _log_model_status(self):
        """Log whether runtime inference is using a trained model or fallback logic."""
        if not self.config.ml_models_enabled:
            logger.info("Runtime ML inference disabled by configuration. Using fallback strategy.")
            return

        if self.model_predictor.is_ready():
            logger.info(
                f"Runtime ML inference enabled with {self.model_predictor.model_name} "
                f"({self.model_predictor.model_path})."
            )
            return

        logger.warning(
            "Runtime ML inference unavailable. Falling back to heuristic signal generation. "
            f"Reason: {self.model_predictor.load_error or 'model not loaded'}"
        )

    def _audit_event(self, event_type: str, payload: dict[str, object]) -> None:
        """Persist paper-trade audit events when enabled."""
        if not self.config.paper_trade_audit_enabled:
            return
        self.paper_trade_logger.log_event(event_type, payload)
    
    async def start(self):
        """Start the trading system"""
        try:
            logger.info("=" * 80)

            self._log_credential_readiness()
            validate_live_trading_requirements()
            self._log_model_status()
            logger.info(
                f"Live trading execution: {'ENABLED' if self.config.live_trading_enabled else 'DISABLED'}"
            )
            logger.info("INTELLIGENT CROSS-MARKET TRADING SYSTEM")
            logger.info("AI-Driven Learning System for Indian and US Markets")
            logger.info("=" * 80)
            
            # Setup signal handlers for graceful shutdown
            signal.signal(signal.SIGINT, self._signal_handler)
            signal.signal(signal.SIGTERM, self._signal_handler)
            
            # Start components
            logger.info("Starting system components...")
            
            # Start orchestrator
            await self.orchestrator.start()
            
            # Start risk manager
            await self.risk_manager.start_monitoring()
            
            # Start performance tracking
            await self.performance_tracker.start()

            # Start digital twin background monitoring
            self._digital_twin_task = asyncio.create_task(
                self.digital_twin.start_monitoring(check_interval=60)
            )
            
            self._running = True
            
            # System status check
            await self._system_health_check()
            
            # Start main trading loop
            logger.info("System startup complete. Beginning trading operations...")
            await self._main_trading_loop()
            
        except Exception as e:
            logger.error(f"Error starting trading system: {e}")
            await self.stop()
    
    async def stop(self):
        """Stop the trading system"""
        if not self._running:
            return
        
        logger.info("Shutting down trading system...")
        self._running = False
        
        try:
            # Stop components in reverse order
            self.digital_twin.stop_monitoring()
            if self._digital_twin_task is not None:
                self._digital_twin_task.cancel()
                try:
                    await self._digital_twin_task
                except asyncio.CancelledError:
                    pass
                self._digital_twin_task = None

            self._save_pending_predictions()

            await self.performance_tracker.stop()
            await self.risk_manager.stop_monitoring()
            await self.orchestrator.stop()
            
            logger.info("Trading system shutdown complete")
            
        except Exception as e:
            logger.error(f"Error during shutdown: {e}")
    
    def _signal_handler(self, signum, frame):
        """Handle shutdown signals"""
        logger.info(f"Received signal {signum}, initiating graceful shutdown...")
        asyncio.create_task(self.stop())
    
    async def _system_health_check(self):
        """Perform system health check"""
        logger.info("Performing system health check...")
        
        # US market connection
        us_connected = self.orchestrator.is_connected(MarketRegion.US)
        logger.info(f"US Market (Alpaca) Connection: {'OK' if us_connected else 'FAILED'}")
        
        # Indian market connection
        india_connected = self.orchestrator.is_connected(MarketRegion.INDIA)
        logger.info(f"Indian Market (Angel One) Connection: {'OK' if india_connected else 'FAILED'}")
        
        # Get account information
        if us_connected:
            us_account = await self.orchestrator.get_account_info(MarketRegion.US)
            logger.info(f"US Account Value: ${us_account.get('portfolio_value', 0):,.2f}")
        
        if india_connected:
            india_account = await self.orchestrator.get_account_info(MarketRegion.INDIA)
            logger.info(f"Indian Account Connected: {bool(india_account)}")
        
        # Check market status
        us_status = self.orchestrator.get_market_status(MarketRegion.US)
        india_status = self.orchestrator.get_market_status(MarketRegion.INDIA)
        
        logger.info(f"US Market Status: {us_status.value}")
        logger.info(f"Indian Market Status: {india_status.value}")
        
        # Risk manager status
        risk_summary = self.risk_manager.get_risk_summary()
        logger.info(f"Portfolio Value: ${risk_summary['current_status']['portfolio_value']:,.2f}")
        logger.info(f"Active Positions: {risk_summary['current_status']['position_count']}")
        
        logger.info("System health check complete")
    
    async def _main_trading_loop(self):
        """Main trading loop"""
        logger.info("Starting main trading loop...")
        
        while self._running:
            try:
                self._refresh_runtime_mode()

                # Market monitoring and signal generation
                await self._process_market_signals()
                
                # Risk monitoring
                await self._monitor_risk_metrics()

                # Digital twin monitoring and alerts
                await self._monitor_digital_twin_health()
                
                # Performance tracking
                await self._update_performance_metrics()
                
                # Cross-market opportunity detection
                await self._scan_cross_market_opportunities()
                
                # Sleep between iterations
                await asyncio.sleep(60)  # 1-minute intervals
                
            except Exception as e:
                logger.error(f"Error in main trading loop: {e}")
                await asyncio.sleep(60)

    def _refresh_runtime_mode(self) -> None:
        """Refresh runtime execution mode from shared dashboard file when present."""
        mode = self._runtime_mode
        try:
            if self._runtime_mode_path.exists():
                payload = json.loads(self._runtime_mode_path.read_text(encoding="utf-8"))
                if isinstance(payload, dict):
                    candidate = str(payload.get("mode", mode)).strip().lower()
                    if candidate in {"practice", "paper", "live"}:
                        mode = candidate
        except Exception as exc:
            logger.warning(f"Unable to read runtime mode file: {exc}")

        self._runtime_mode = mode
        if self._last_runtime_mode_log != mode:
            logger.info(f"Runtime execution mode set to: {mode.upper()}")
            self._last_runtime_mode_log = mode
    
    async def _process_market_signals(self):
        """Process market signals and generate trading decisions"""
        try:
            # Check if any markets are open
            us_open = self.orchestrator.is_market_open(MarketRegion.US)
            india_open = self.orchestrator.is_market_open(MarketRegion.INDIA)
            
            if not (us_open or india_open):
                return  # No markets open
            
            # Get watchlist symbols
            watchlist = self._get_watchlist()
            
            for symbol_info in watchlist:
                symbol = symbol_info['symbol']
                region = symbol_info['region']
                
                # Skip if market not open
                if region == MarketRegion.US and not us_open:
                    continue
                if region == MarketRegion.INDIA and not india_open:
                    continue
                
                # Generate signals for symbol
                await self._analyze_symbol(symbol, region)
                
        except Exception as e:
            logger.error(f"Error processing market signals: {e}")
    
    async def _analyze_symbol(self, symbol: str, region):
        """Analyze a specific symbol and generate trading signals"""
        try:
            # Get recent price data
            historical_data = await self.orchestrator.get_historical_data(
                region, [symbol], timeframe="1Day", days_back=100
            )
            
            if historical_data is None or historical_data.empty:
                return
            
            # Create features
            features = self.feature_engineer.create_technical_features(historical_data)
            
            latest_features = features.iloc[-1]
            current_price = float(latest_features.get("close", 0.0) or 0.0)
            if current_price <= 0:
                return

            self._resolve_pending_prediction(symbol, current_price)

            signal, confidence, signal_source = self._generate_signal(latest_features)

            self._pending_predictions[symbol] = {
                "prediction": int(signal),
                "confidence": float(confidence),
                "price": current_price,
                "timestamp": datetime.now().isoformat(),
            }
            self._save_pending_predictions()

            self._audit_event(
                "signal_generated",
                {
                    "symbol": symbol,
                    "region": region.value,
                    "signal": signal,
                    "confidence": round(float(confidence), 6),
                    "signal_source": signal_source,
                    "current_price": current_price,
                    "market_open": True,
                },
            )

            if signal != 0:  # Non-zero signal means trade
                await self._execute_signal(symbol, region, signal, latest_features, confidence, signal_source)
            else:
                self._audit_event(
                    "signal_skipped",
                    {
                        "symbol": symbol,
                        "region": region.value,
                        "reason": "no_trade_signal",
                        "signal_source": signal_source,
                        "confidence": round(float(confidence), 6),
                    },
                )
                
        except Exception as e:
            logger.error(f"Error analyzing {symbol}: {e}")
            self._audit_event(
                "signal_error",
                {
                    "symbol": symbol,
                    "region": getattr(region, "value", str(region)),
                    "error": str(e),
                },
            )

    def _resolve_pending_prediction(self, symbol: str, current_price: float) -> None:
        """Resolve previous symbol prediction using newly observed price movement."""
        pending = self._pending_predictions.pop(symbol, None)
        if pending is None:
            return

        previous_price = float(pending.get("price", 0.0) or 0.0)
        if previous_price <= 0:
            return

        actual = self._classify_actual_movement(previous_price, current_price)
        self.digital_twin.record_live_prediction(
            symbol=symbol,
            prediction=int(pending.get("prediction", 0) or 0),
            confidence=float(pending.get("confidence", 0.5) or 0.5),
            actual=actual,
        )
        self._save_pending_predictions()

    @staticmethod
    def _classify_actual_movement(previous_price: float, current_price: float) -> int:
        """Classify price movement into -1, 0, 1 labels for supervised drift checks."""
        if previous_price <= 0:
            return 0

        move_pct = (current_price - previous_price) / previous_price
        if move_pct > 0.001:
            return 1
        if move_pct < -0.001:
            return -1
        return 0

    async def _monitor_digital_twin_health(
        self,
        current_time: Optional[datetime] = None,
    ) -> None:
        """Evaluate digital twin health and send deduplicated alerts."""
        now = current_time or datetime.now()
        if now.minute % 5 != 0:
            return

        health = self.digital_twin.get_health_report()
        status = str(health.get("system_status", "UNKNOWN"))
        logger.info(f"Digital Twin Status: {status}")

        is_warning = "WARNING" in status
        is_critical = "CRITICAL" in status
        should_alert = is_warning or is_critical

        if should_alert and status != self._last_digital_twin_alert_status:
            recommendations = health.get("recommendations", [])
            recommendation_lines = "\n".join(
                f"- {rec}" for rec in recommendations if rec
            )
            message = (
                f"Status: {status}\n"
                f"Time: {now.isoformat()}\n\n"
                "Recommendations:\n"
                f"{recommendation_lines or '- No recommendations provided'}"
            )
            priority = "critical" if is_critical else "high"
            sent = self.notification_manager.send_alert_notification(
                alert_type="Digital Twin Health",
                message=message,
                priority=priority,
            )
            if sent:
                logger.warning("Digital Twin alert notification sent")
            else:
                logger.warning("Digital Twin alert notification failed to send")

        self._last_digital_twin_alert_status = status

    def _generate_signal(self, features) -> tuple[int, float, str]:
        """Generate a trading signal using ML first, then fall back to heuristics."""
        try:
            if self.config.ml_models_enabled:
                prediction = self.model_predictor.predict(features)
                if prediction is not None:
                    return prediction.signal, prediction.confidence, prediction.model_name

            fallback_signal = self._generate_simple_signal(features)
            fallback_confidence = 0.55 if fallback_signal != 0 else 0.50
            return fallback_signal, fallback_confidence, "heuristic"

        except Exception as e:
            logger.error(f"Error generating runtime signal: {e}")
            return 0, 0.50, "error"
    
    def _generate_simple_signal(self, features) -> int:
        """Generate simple fallback trading signal."""
        try:
            # Simple moving average crossover strategy
            if 'sma_20' in features and 'sma_50' in features:
                if features['sma_20'] > features['sma_50'] * 1.02:  # 2% above
                    return 1  # Buy signal
                elif features['sma_20'] < features['sma_50'] * 0.98:  # 2% below
                    return -1  # Sell signal
            
            # RSI-based signals
            if 'rsi_14' in features:
                if features['rsi_14'] < 30:  # Oversold
                    return 1
                elif features['rsi_14'] > 70:  # Overbought
                    return -1
            
            return 0  # No signal
            
        except Exception as e:
            logger.error(f"Error generating signal: {e}")
            return 0
    
    async def _execute_signal(
        self,
        symbol: str,
        region,
        signal: int,
        features,
        confidence: float,
        signal_source: str,
    ):
        """Execute trading signal"""
        try:
            current_price = features.get('close', 0)
            if current_price <= 0:
                self._audit_event(
                    "order_skipped",
                    {
                        "symbol": symbol,
                        "region": region.value,
                        "reason": "invalid_current_price",
                        "signal": signal,
                        "signal_source": signal_source,
                    },
                )
                return
            
            # Calculate position size
            stop_loss = current_price * (0.95 if signal > 0 else 1.05)
            quantity, risk_amount = self.risk_manager.calculate_position_size(
                symbol, current_price, stop_loss, region
            )
            
            if quantity <= 0:
                self._audit_event(
                    "order_skipped",
                    {
                        "symbol": symbol,
                        "region": region.value,
                        "reason": "non_positive_quantity",
                        "signal": signal,
                        "signal_source": signal_source,
                        "confidence": round(float(confidence), 6),
                    },
                )
                return
            
            # Validate order
            side = "buy" if signal > 0 else "sell"
            is_valid, reason = await self.risk_manager.validate_order(
                symbol, quantity, side, current_price, region
            )
            
            if not is_valid:
                logger.warning(f"Order validation failed for {symbol}: {reason}")
                self._audit_event(
                    "order_skipped",
                    {
                        "symbol": symbol,
                        "region": region.value,
                        "reason": "risk_validation_failed",
                        "validation_message": reason,
                        "signal": signal,
                        "signal_source": signal_source,
                        "confidence": round(float(confidence), 6),
                        "quantity": round(float(quantity), 6),
                    },
                )
                return

            runtime_mode = str(self._runtime_mode or "paper").lower()
            if runtime_mode == "practice":
                logger.info(
                    f"Practice mode active. Skipping execution for {symbol} "
                    f"({side.upper()} {quantity}) from {signal_source}."
                )
                self._audit_event(
                    "order_skipped",
                    {
                        "symbol": symbol,
                        "region": region.value,
                        "reason": "practice_mode",
                        "side": side,
                        "signal": signal,
                        "signal_source": signal_source,
                        "confidence": round(float(confidence), 6),
                        "quantity": round(float(quantity), 6),
                        "current_price": round(float(current_price), 6),
                    },
                )
                return

            if runtime_mode == "live" and not self.config.live_trading_enabled:
                logger.info(
                    f"Live trading disabled. Skipping order for {symbol} "
                    f"({side.upper()} {quantity}) from {signal_source} with confidence {confidence:.2f}."
                )
                self._audit_event(
                    "order_skipped",
                    {
                        "symbol": symbol,
                        "region": region.value,
                        "reason": "live_trading_disabled",
                        "side": side,
                        "signal": signal,
                        "signal_source": signal_source,
                        "confidence": round(float(confidence), 6),
                        "quantity": round(float(quantity), 6),
                        "current_price": round(float(current_price), 6),
                    },
                )
                return

            execution_path = "broker_live" if runtime_mode == "live" else "broker_paper"
            
            # Place order
            order_id = await self.orchestrator.place_order(
                region, symbol, quantity, side, "market"
            )
            
            if order_id:
                logger.info(
                    f"Order placed: {order_id} - {side.upper()} {quantity} {symbol} "
                    f"via {signal_source} with confidence {confidence:.2f}"
                )
                self._audit_event(
                    "order_placed",
                    {
                        "symbol": symbol,
                        "region": region.value,
                        "order_id": order_id,
                        "side": side,
                        "signal": signal,
                        "signal_source": signal_source,
                        "confidence": round(float(confidence), 6),
                        "quantity": round(float(quantity), 6),
                        "current_price": round(float(current_price), 6),
                        "risk_amount": round(float(risk_amount), 6),
                        "execution_path": execution_path,
                        "runtime_mode": runtime_mode,
                    },
                )
                
                # Add to risk manager (simplified)
                from src.trading_system.execution.risk_manager import Position
                position = Position(
                    symbol=symbol,
                    region=region,
                    quantity=quantity if signal > 0 else -quantity,
                    entry_price=current_price,
                    current_price=current_price,
                    unrealized_pnl=0,
                    stop_loss=stop_loss,
                    risk_amount=risk_amount
                )
                self.risk_manager.add_position(position)
                self._position_metadata[symbol] = {
                    "entry_time": datetime.now().isoformat(),
                    "region": region.value,
                    "side": side,
                    "confidence": float(confidence),
                    "signal_source": signal_source,
                    "paper_entry_price": float(current_price),
                    "paper_quantity": float(quantity if signal > 0 else -quantity),
                }
            else:
                self._audit_event(
                    "order_skipped",
                    {
                        "symbol": symbol,
                        "region": region.value,
                        "reason": "broker_returned_no_order_id",
                        "side": side,
                        "signal": signal,
                        "signal_source": signal_source,
                        "confidence": round(float(confidence), 6),
                        "quantity": round(float(quantity), 6),
                        "execution_path": execution_path,
                        "runtime_mode": runtime_mode,
                    },
                )
                
        except Exception as e:
            logger.error(f"Error executing signal for {symbol}: {e}")
            self._audit_event(
                "order_error",
                {
                    "symbol": symbol,
                    "region": getattr(region, "value", str(region)),
                    "signal": signal,
                    "signal_source": signal_source,
                    "error": str(e),
                },
            )
    
    def _get_watchlist(self):
        """Get trading watchlist"""
        # Default watchlist
        return [
            {'symbol': 'AAPL', 'region': MarketRegion.US},
            {'symbol': 'MSFT', 'region': MarketRegion.US},
            {'symbol': 'GOOGL', 'region': MarketRegion.US},
            {'symbol': 'TSLA', 'region': MarketRegion.US},
            {'symbol': 'SPY', 'region': MarketRegion.US},
            # Add Indian symbols when Angel One is configured
            # {'symbol': 'TCS', 'region': MarketRegion.INDIA},
            # {'symbol': 'RELIANCE', 'region': MarketRegion.INDIA},
        ]
    
    async def _monitor_risk_metrics(self):
        """Monitor risk metrics"""
        try:
            self._reconcile_closed_positions()
            risk_summary = self.risk_manager.get_risk_summary()
            
            # Log critical metrics every 5 minutes
            current_time = datetime.now()
            if current_time.minute % 5 == 0:
                logger.info(f"Risk Summary - Positions: {risk_summary['current_status']['position_count']}, "
                          f"Daily P&L: ${risk_summary['current_status']['daily_pnl']:.2f}")
                
        except Exception as e:
            logger.error(f"Error monitoring risk metrics: {e}")

    def _reconcile_closed_positions(self) -> None:
        """Persist realized trades into analytics and compare paper vs live outcomes."""
        closed_positions = self.risk_manager.drain_closed_positions()
        for closed_position in closed_positions:
            metadata = self._position_metadata.pop(closed_position.symbol, {})
            entry_time_raw = metadata.get("entry_time")
            entry_time = (
                datetime.fromisoformat(str(entry_time_raw))
                if entry_time_raw
                else closed_position.entry_time
            )
            trade = TradeRecord(
                symbol=closed_position.symbol,
                region=getattr(closed_position.region, "value", str(closed_position.region)),
                side=str(metadata.get("side", "buy" if closed_position.quantity > 0 else "sell")),
                quantity=abs(float(closed_position.quantity)),
                entry_price=float(closed_position.entry_price),
                exit_price=float(closed_position.current_price),
                entry_time=entry_time,
                exit_time=datetime.now(),
                pnl=float(closed_position.realized_pnl),
                confidence=float(metadata.get("confidence", 0.5) or 0.5),
                strategy=str(metadata.get("signal_source", "default")),
            )
            self.performance_tracker.record_trade(trade)

            paper_pnl = self._estimate_paper_pnl(closed_position, metadata)
            comparison = self.digital_twin.compare_trading_strategies(
                paper_pnl=paper_pnl,
                live_pnl=float(closed_position.realized_pnl),
                symbol=closed_position.symbol,
            )
            self._audit_event(
                "position_closed",
                {
                    "symbol": closed_position.symbol,
                    "region": getattr(closed_position.region, "value", str(closed_position.region)),
                    "realized_pnl": round(float(closed_position.realized_pnl), 6),
                    "paper_pnl": round(float(paper_pnl), 6),
                    "divergence_pct": round(float(comparison.get("divergence_pct", 0.0)), 6),
                },
            )

    @staticmethod
    def _estimate_paper_pnl(position: Any, metadata: dict[str, Any]) -> float:
        """Estimate paper-trade P&L using idealized entry and exit values."""
        paper_entry_price = float(metadata.get("paper_entry_price", position.entry_price) or position.entry_price)
        paper_quantity = float(metadata.get("paper_quantity", position.quantity) or position.quantity)
        return float((position.current_price - paper_entry_price) * paper_quantity)

    def _load_pending_predictions(self) -> None:
        """Load persisted pending prediction state from disk if available."""
        try:
            if not self._pending_predictions_path.exists():
                return
            raw_data = json.loads(self._pending_predictions_path.read_text(encoding="utf-8"))
            if isinstance(raw_data, dict):
                self._pending_predictions = {
                    str(symbol): payload
                    for symbol, payload in raw_data.items()
                    if isinstance(payload, dict)
                }
        except Exception as exc:
            logger.warning(f"Unable to load pending prediction state: {exc}")

    def _save_pending_predictions(self) -> None:
        """Persist pending prediction state so restart does not lose supervision context."""
        try:
            self._pending_predictions_path.parent.mkdir(parents=True, exist_ok=True)
            self._pending_predictions_path.write_text(
                json.dumps(self._pending_predictions, indent=2),
                encoding="utf-8",
            )
        except Exception as exc:
            logger.warning(f"Unable to save pending prediction state: {exc}")
    
    async def _update_performance_metrics(self):
        """Update performance tracking"""
        try:
            # Update performance metrics
            await self.performance_tracker.update_metrics()
            
        except Exception as e:
            logger.error(f"Error updating performance metrics: {e}")
    
    async def _scan_cross_market_opportunities(self):
        """Scan for cross-market trading opportunities"""
        try:
            opportunities = self.orchestrator.get_cross_market_opportunities()
            
            # Log any identified opportunities
            for opp_type, opportunities_list in opportunities.items():
                if opportunities_list:
                    logger.info(f"Cross-market opportunity detected: {opp_type}")
                    
        except Exception as e:
            logger.error(f"Error scanning cross-market opportunities: {e}")
    
    async def setup_angel_one(self, api_key: str, client_id: str, password: str, totp_secret: str):
        """Setup Angel One credentials"""
        try:
            success = await self.orchestrator.setup_angel_one_credentials(
                api_key, client_id, password, totp_secret
            )
            
            if success:
                logger.info("Angel One credentials configured successfully")
                await self._system_health_check()  # Re-run health check
            else:
                logger.error("Failed to configure Angel One credentials")
                
            return success
            
        except Exception as e:
            logger.error(f"Error setting up Angel One: {e}")
            return False


async def main():
    """Main entry point"""
    try:
        # Create and start trading system
        trading_system = IntelligentTradingSystem()
        
        # Display startup banner
        print("\n" + "=" * 80)
        print("INTELLIGENT CROSS-MARKET TRADING SYSTEM")
        print("AI-Driven Learning System for Indian and US Markets")
        print("=" * 80)
        print(f"Environment: {trading_system.config.environment}")
        print(f"Alpaca API: {'Configured' if trading_system.config.alpaca_api_key else 'Not Configured'}")
        print(f"Angel One API: {'Configured' if trading_system.config.angel_one_api_key else 'Not Configured'}")
        print("=" * 80 + "\n")
        
        # Start the system
        await trading_system.start()
        
    except KeyboardInterrupt:
        logger.info("System interrupted by user")
    except Exception as e:
        logger.error(f"System error: {e}")
    finally:
        logger.info("System shutdown complete")


if __name__ == "__main__":
    # Run the system
    asyncio.run(main())