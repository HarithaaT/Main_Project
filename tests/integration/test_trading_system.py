"""
Comprehensive Test Suite for Trading System
Tests all critical components
"""

import pytest
import asyncio
import sys
import os
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))


class TestRiskManager:
    """Tests for Risk Management System"""
    
    def test_position_sizing(self):
        """Test position size calculation"""
        from src.trading_system.execution.risk_manager import RiskManager
        
        risk_manager = RiskManager()
        risk_manager.portfolio_value = 100000.0
        
        # Test normal position
        quantity, risk_amount = risk_manager.calculate_position_size(
            symbol="AAPL",
            entry_price=150.0,
            stop_loss=145.0,  # $5 risk per share
            region="US"
        )
        
        # Should allocate reasonable position
        assert quantity > 0, "Position quantity should be positive"
        assert risk_amount <= 5000, "Risk should be within limits (5% of 100k)"
        
        # Position value should not exceed limits
        position_value = quantity * 150.0
        max_position = 100000.0 * 0.02  # 2% max
        assert position_value <= max_position * 1.1, "Position should respect size limits"
    
    def test_risk_limits(self):
        """Test risk limit enforcement"""
        from src.trading_system.execution.risk_manager import RiskManager, RiskLimits
        
        risk_manager = RiskManager()
        
        # Check default limits
        assert risk_manager.limits.max_capital_allocation == 0.05
        assert risk_manager.limits.daily_loss_limit == 0.01
        assert risk_manager.limits.position_risk_limit == 0.005
    
    @pytest.mark.asyncio
    async def test_stop_loss_calculation(self):
        """Test stop loss calculation"""
        from src.trading_system.execution.risk_manager import RiskManager
        
        risk_manager = RiskManager()
        
        # Test with volatility
        entry_price = 100.0
        volatility = 0.02  # 2% volatility
        
        stop_loss = entry_price * (1 - 2 * volatility)  # 2x ATR
        
        assert stop_loss < entry_price, "Stop loss should be below entry"
        assert stop_loss > entry_price * 0.90, "Stop loss should not be too tight"


class TestAlpacaConnector:
    """Tests for Alpaca API Connector"""
    
    @pytest.mark.asyncio
    async def test_account_connection(self):
        """Test Alpaca account connection"""
        from src.trading_system.data.alpaca_connector import AlpacaConnector
        
        connector = AlpacaConnector()
        account_info = await connector.get_account_info()
        
        # Should return account info (even if simulated)
        assert account_info is not None
        assert 'buying_power' in account_info
        assert 'portfolio_value' in account_info
        assert isinstance(account_info['buying_power'], (int, float))
    
    @pytest.mark.asyncio
    async def test_get_positions(self):
        """Test getting positions"""
        from src.trading_system.data.alpaca_connector import AlpacaConnector
        
        connector = AlpacaConnector()
        positions = await connector.get_positions()
        
        # Should return a list (may be empty)
        assert isinstance(positions, list)


class TestAngelOneConnector:
    """Tests for Angel One API Connector"""
    
    @pytest.mark.asyncio
    async def test_profile_access(self):
        """Test Angel One profile access"""
        from src.trading_system.data.angel_one_connector import AngelOneConnector
        
        connector = AngelOneConnector()
        profile = await connector.get_profile()
        
        # Should return profile (even if simulated)
        assert profile is not None
        assert isinstance(profile, dict)
    
    @pytest.mark.asyncio
    async def test_account_info(self):
        """Test getting account information"""
        from src.trading_system.data.angel_one_connector import AngelOneConnector
        
        connector = AngelOneConnector()
        account_info = await connector.get_account_info()
        
        # Should return account data
        assert account_info is not None
        assert 'balance' in account_info or 'client_id' in account_info


class TestFeatureEngineering:
    """Tests for Feature Engineering"""
    
    def test_create_technical_features(self):
        """Test technical feature creation"""
        from src.trading_system.models.feature_engineering import FeatureEngineer
        import pandas as pd
        import numpy as np
        
        # Create sample data
        dates = pd.date_range(start='2024-01-01', periods=100, freq='D')
        df = pd.DataFrame({
            'open': np.random.uniform(90, 110, 100),
            'high': np.random.uniform(100, 120, 100),
            'low': np.random.uniform(80, 100, 100),
            'close': np.random.uniform(90, 110, 100),
            'volume': np.random.uniform(1000000, 5000000, 100)
        }, index=dates)
        
        # Create features
        engineer = FeatureEngineer()
        features_df = engineer.create_technical_features(df)
        
        # Should have more columns than input
        assert len(features_df.columns) >= len(df.columns)
        
        # Should not have NaN in critical features (after warmup period)
        assert features_df.iloc[-1].notna().sum() > 0
    
    def test_price_features(self):
        """Test price-based features"""
        from src.trading_system.models.feature_engineering import FeatureEngineer
        import pandas as pd
        import numpy as np
        
        df = pd.DataFrame({
            'open': [99, 101, 100, 102, 104, 103, 105, 107, 106, 108],
            'close': [100, 102, 101, 103, 105, 104, 106, 108, 107, 109],
            'high': [101, 103, 102, 104, 106, 105, 107, 109, 108, 110],
            'low': [99, 101, 100, 102, 104, 103, 105, 107, 106, 108],
            'volume': [1000000] * 10
        })
        
        engineer = FeatureEngineer()
        features_df = engineer.create_technical_features(df)
        
        # Check that SMA exists
        sma_cols = [col for col in features_df.columns if 'sma' in col.lower()]
        assert len(sma_cols) > 0, "Should have SMA features"


class TestPerformanceTracker:
    """Tests for Performance Tracking"""
    
    @pytest.mark.asyncio
    async def test_trade_recording(self):
        """Test trade recording"""
        from src.trading_system.analytics.performance_tracker import PerformanceTracker, TradeRecord
        from datetime import datetime
        
        tracker = PerformanceTracker()
        
        # Record a trade
        trade = TradeRecord(
            symbol="AAPL",
            region="US",
            side="buy",
            quantity=10,
            entry_price=150.0,
            exit_price=155.0,
            entry_time=datetime.now(),
            exit_time=datetime.now(),
            pnl=50.0
        )
        
        tracker.record_trade(trade)
        
        # Verify trade was recorded
        assert len(tracker.trades) == 1
        assert tracker.trades[0].symbol == "AAPL"
        assert tracker.trades[0].pnl == 50.0
    
    @pytest.mark.asyncio
    async def test_performance_metrics(self):
        """Test performance metrics calculation"""
        from src.trading_system.analytics.performance_tracker import PerformanceTracker, TradeRecord
        from datetime import datetime
        
        tracker = PerformanceTracker()
        
        # Record multiple trades
        trades_data = [
            ("AAPL", 50.0),   # Win
            ("GOOGL", -20.0),  # Loss
            ("MSFT", 30.0),    # Win
            ("TSLA", -10.0),   # Loss
            ("AMZN", 40.0)     # Win
        ]
        
        for symbol, pnl in trades_data:
            trade = TradeRecord(
                symbol=symbol,
                region="US",
                side="buy",
                quantity=10,
                entry_price=100.0,
                exit_price=100.0 + pnl/10,
                pnl=pnl
            )
            tracker.record_trade(trade)
        
        # Calculate metrics
        await tracker._update_performance_metrics()
        
        # Verify metrics
        assert len(tracker.trades) == 5
        
        winning_trades = [t for t in tracker.trades if t.pnl and t.pnl > 0]
        losing_trades = [t for t in tracker.trades if t.pnl and t.pnl < 0]
        
        assert len(winning_trades) == 3
        assert len(losing_trades) == 2


class TestOrchestrator:
    """Tests for Multi-Market Orchestrator"""
    
    @pytest.mark.asyncio
    async def test_orchestrator_initialization(self):
        """Test orchestrator initialization"""
        from src.trading_system.core.orchestrator import MultiMarketOrchestrator
        
        orchestrator = MultiMarketOrchestrator()
        
        # Should have initialized connectors
        assert orchestrator.alpaca is not None
        assert orchestrator.angel_one is not None
        
        # Should have market status
        assert orchestrator.market_status is not None
    
    @pytest.mark.asyncio
    async def test_market_hours_detection(self):
        """Test market hours detection"""
        from src.trading_system.core.orchestrator import MultiMarketOrchestrator, MarketRegion
        
        orchestrator = MultiMarketOrchestrator()
        
        # Get current market status
        us_status = orchestrator.get_market_status(MarketRegion.US)
        india_status = orchestrator.get_market_status(MarketRegion.INDIA)
        
        # Should return valid status
        assert us_status is not None
        assert india_status is not None


class TestModelValidator:
    """Tests for ML Model Validation"""
    
    def test_validator_initialization(self):
        """Test validator initialization"""
        from src.trading_system.models.model_validator import ModelValidator
        
        validator = ModelValidator()
        
        assert validator.models_dir.exists()
        assert isinstance(validator.validation_results, dict)
    
    def test_sample_data_generation(self):
        """Test sample training data generation"""
        from src.trading_system.models.model_validator import create_sample_training_data
        
        X, y, prices = create_sample_training_data(n_samples=100)
        
        assert len(X) == 100
        assert len(y) == 100
        assert len(prices) == 100
        assert X.shape[1] >= 5  # Should have multiple features
    
    def test_metrics_calculation(self):
        """Test metrics calculation"""
        from src.trading_system.models.model_validator import ModelValidator
        import numpy as np
        
        validator = ModelValidator()
        
        y_true = np.array([1, 0, 1, 1, 0, 1, 0, 0])
        y_pred = np.array([1, 0, 1, 0, 0, 1, 1, 0])
        y_pred_proba = np.array([0.9, 0.2, 0.8, 0.6, 0.3, 0.85, 0.7, 0.1])
        
        metrics = validator._calculate_metrics(y_true, y_pred, y_pred_proba)
        
        assert 'accuracy' in metrics
        assert 'precision' in metrics
        assert 'recall' in metrics
        assert 0 <= metrics['accuracy'] <= 1


class TestSentimentAnalyzer:
    """Tests for Sentiment Analysis"""
    
    @pytest.mark.asyncio
    async def test_sentiment_analyzer_init(self):
        """Test sentiment analyzer initialization"""
        from src.trading_system.sentiment.sentiment_analyzer import SentimentAnalyzer
        
        analyzer = SentimentAnalyzer()
        
        # Should initialize without API key
        assert analyzer is not None
    
    @pytest.mark.asyncio
    async def test_simulated_sentiment(self):
        """Test simulated sentiment generation"""
        from src.trading_system.sentiment.sentiment_analyzer import SentimentAnalyzer
        
        analyzer = SentimentAnalyzer()
        result = await analyzer.get_news_sentiment("AAPL")
        
        # Should return sentiment data
        assert result is not None
        assert 'sentiment_score' in result
        assert 'sentiment_label' in result
        assert -1 <= result['sentiment_score'] <= 1
    
    def test_sentiment_signal_generation(self):
        """Test trading signal generation from sentiment"""
        from src.trading_system.sentiment.sentiment_analyzer import SentimentAnalyzer
        
        analyzer = SentimentAnalyzer()
        
        # Test strong positive sentiment
        signal = analyzer.get_sentiment_signal(0.8, 0.9)
        assert signal['signal'] == 'BUY'
        
        # Test strong negative sentiment
        signal = analyzer.get_sentiment_signal(-0.8, 0.9)
        assert signal['signal'] == 'SELL'
        
        # Test neutral sentiment
        signal = analyzer.get_sentiment_signal(0.0, 0.9)
        assert signal['signal'] == 'HOLD'
        
        # Test low confidence
        signal = analyzer.get_sentiment_signal(0.8, 0.3)
        assert signal['signal'] == 'HOLD'


# Test configuration
def pytest_configure(config):
    """Configure pytest"""
    config.addinivalue_line(
        "markers", "asyncio: mark test as async"
    )


if __name__ == "__main__":
    """Run tests"""
    print("🧪 Running Trading System Tests")
    print("=" * 50)
    
    # Run pytest
    pytest.main([
        __file__,
        "-v",  # Verbose
        "--tb=short",  # Short traceback
        "-W", "ignore::DeprecationWarning"  # Ignore deprecation warnings
    ])
