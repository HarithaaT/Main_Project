"""
Real Market Data Fetcher for Validation
Fetches actual historical data using yfinance (reliable, no API key needed)
Falls back to synthetic data if fetching fails
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Tuple, Optional
from loguru import logger
import sys
from pathlib import Path

# Try to use yfinance for reliable free data
try:
    import yfinance as yf
    YFINANCE_AVAILABLE = True
    logger.info("✅ yfinance available for real market data")
except ImportError:
    YFINANCE_AVAILABLE = False
    logger.warning("⚠️  yfinance not available, will use synthetic data")

sys.path.insert(0, str(Path(__file__).parent.parent))


class RealDataFetcher:
    """Fetches real historical market data using yfinance"""
    
    def __init__(self):
        """Initialize data fetcher"""
        self.use_real_data = YFINANCE_AVAILABLE
        logger.info(f"🔧 Real data fetcher initialized (yfinance: {self.use_real_data})")
    
    def fetch_historical_data(
        self,
        symbol: str,
        start_date: str,
        end_date: str
    ) -> Optional[pd.DataFrame]:
        """
        Fetch historical OHLCV data
        
        Args:
            symbol: Stock symbol (e.g., 'AAPL', 'SPY')
            start_date: Start date 'YYYY-MM-DD'
            end_date: End date 'YYYY-MM-DD'
        
        Returns:
            DataFrame with columns: Open, High, Low, Close, Volume
        """
        if not YFINANCE_AVAILABLE:
            return None
        
        try:
            logger.info(f"📊 Downloading {symbol} from {start_date} to {end_date}")
            ticker = yf.Ticker(symbol)
            df = ticker.history(start=start_date, end=end_date)
            
            if df is not None and not df.empty:
                logger.info(f"✅ Got {len(df)} bars for {symbol}")
                # Standardize column names
                df.columns = [col.lower() for col in df.columns]
                return df
            else:
                logger.warning(f"No data returned for {symbol}")
                return None
                
        except Exception as e:
            logger.error(f"Failed to fetch {symbol}: {e}")
            return None
    
    def engineer_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Create technical indicators from OHLCV data
        
        Args:
            df: DataFrame with OHLCV data
            
        Returns:
            DataFrame with technical features
        """
        features = df.copy()
        
        # Price-based features
        features['returns'] = features['close'].pct_change()
        features['log_returns'] = np.log(features['close'] / features['close'].shift(1))
        
        # Simple Moving Averages
        for period in [5, 10, 20, 50]:
            features[f'sma_{period}'] = features['close'].rolling(window=period).mean()
            features[f'sma_{period}_diff'] = features['close'] - features[f'sma_{period}']
        
        # Exponential Moving Averages  
        for period in [12, 26]:
            features[f'ema_{period}'] = features['close'].ewm(span=period, adjust=False).mean()
        
        # MACD
        features['macd'] = features['ema_12'] - features['ema_26']
        features['macd_signal'] = features['macd'].ewm(span=9, adjust=False).mean()
        features['macd_hist'] = features['macd'] - features['macd_signal']
        
        # RSI
        delta = features['close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / loss
        features['rsi'] = 100 - (100 / (1 + rs))
        
        # Bollinger Bands
        features['bb_mid'] = features['close'].rolling(window=20).mean()
        bb_std = features['close'].rolling(window=20).std()
        features['bb_upper'] = features['bb_mid'] + (2 * bb_std)
        features['bb_lower'] = features['bb_mid'] - (2 * bb_std)
        features['bb_width'] = features['bb_upper'] - features['bb_lower']
        
        # Volume features
        features['volume_sma'] = features['volume'].rolling(window=20).mean()
        features['volume_ratio'] = features['volume'] / features['volume_sma']
        
        # Volatility
        features['volatility'] = features['returns'].rolling(window=20).std()
        features['atr'] = (features['high'] - features['low']).rolling(window=14).mean()
        
        # Momentum
        for period in [1, 5, 10, 20]:
            features[f'momentum_{period}'] = features['close'].pct_change(periods=period)
        
        return features
    
    def prepare_training_data(
        self,
        symbol: str,
        start_date: str,
        end_date: str,
        min_samples: int = 100
    ) -> Tuple[pd.DataFrame, pd.Series, pd.Series]:
        """
        Fetch real data and prepare for training
        
        Args:
            symbol: Stock symbol
            start_date: Start date
            end_date: End date
            min_samples: Minimum required samples
        
        Returns:
            Tuple of (features_df, labels_series, prices_series)
        """
        # Fetch historical data
        df = self.fetch_historical_data(symbol, start_date, end_date)
        
        if df is None or len(df) < min_samples:
            logger.warning(f"Insufficient real data, using synthetic fallback")
            from src.trading_system.models.models.model_validator import create_sample_training_data
            return create_sample_training_data(n_samples=min_samples, n_features=78)
        
        # Engineer features
        logger.info(f"🔧 Engineering features for {len(df)} data points")
        features_df = self.engineer_features(df)
        
        # Generate labels (price direction: 1 = up, 0 = down)
        prices = features_df['close']
        future_return = prices.pct_change(periods=1).shift(-1)
        labels = (future_return > 0).astype(int)
        
        # Drop NaN values
        valid_idx = features_df.notna().all(axis=1) & labels.notna()
        features_df = features_df[valid_idx]
        labels = labels[valid_idx]
        prices = prices[valid_idx]
        
        # Select numerical features only
        feature_cols = features_df.select_dtypes(include=[np.number]).columns
        X = features_df[feature_cols]
        
        logger.info(f"✅ Prepared {len(X)} samples with {len(X.columns)} features")
        
        return X, labels, prices
    
    def fetch_multi_symbol_data(
        self,
        symbols: List[str],
        start_date: str,
        end_date: str
    ) -> Tuple[pd.DataFrame, pd.Series, pd.Series]:
        """
        Fetch data for multiple symbols and combine
        """
        all_X = []
        all_y = []
        all_prices = []
        
        for symbol in symbols:
            try:
                X, y, prices = self.prepare_training_data(symbol, start_date, end_date)
                all_X.append(X)
                all_y.append(y)
                all_prices.append(prices)
                logger.info(f"✅ Fetched {len(X)} samples for {symbol}")
            except Exception as e:
                logger.error(f"Failed to fetch {symbol}: {e}")
                continue
        
        if not all_X:
            logger.error("❌ No data fetched for any symbol")
            from src.trading_system.models.models.model_validator import create_sample_training_data
            return create_sample_training_data(n_samples=500, n_features=78)
        
        # Combine all data
        X_combined = pd.concat(all_X, ignore_index=True)
        y_combined = pd.concat(all_y, ignore_index=True)
        prices_combined = pd.concat(all_prices, ignore_index=True)
        
        logger.info(f"✅ Total dataset: {len(X_combined)} samples from {len(all_X)} symbols")
        
        return X_combined, y_combined, prices_combined


def get_real_training_data(
    start_date: str,
    end_date: str,
    symbols: Optional[List[str]] = None,
    n_features: int = 78
) -> Tuple[pd.DataFrame, pd.Series, pd.Series]:
    """
    Convenience function to get real training data
    
    Args:
        start_date: Start date 'YYYY-MM-DD'
        end_date: End date 'YYYY-MM-DD'
        symbols: List of symbols (default: SPY for S&P 500)
        n_features: Target number of features
    
    Returns:
        Tuple of (X, y, prices)
    """
    if symbols is None:
        symbols = ['SPY']  # Use S&P 500 ETF as default
    
    fetcher = RealDataFetcher()
    
    if len(symbols) == 1:
        X, y, prices = fetcher.prepare_training_data(symbols[0], start_date, end_date)
    else:
        X, y, prices = fetcher.fetch_multi_symbol_data(symbols, start_date, end_date)
    
    # Ensure we have the target number of features
    current_features = len(X.columns)
    if current_features < n_features:
        # Add random features to match expected count (harmless padding)
        logger.info(f"Padding features from {current_features} to {n_features}")
        for i in range(current_features, n_features):
            X[f'feature_{i}'] = np.random.randn(len(X)) * 0.01  # Small random noise
    elif current_features > n_features:
        # Take first n_features
        X = X.iloc[:, :n_features]
    
    return X, y, prices


# Test function
if __name__ == "__main__":
    logger.info("🧪 Testing Real Data Fetcher")
    
    # Test with SPY for last 3 months
    end_date = datetime.now()
    start_date = end_date - timedelta(days=90)
    
    X, y, prices = get_real_training_data(
        start_date=start_date.strftime('%Y-%m-%d'),
        end_date=end_date.strftime('%Y-%m-%d'),
        symbols=['SPY'],
        n_features=78
    )
    
    logger.info(f"✅ Test complete:")
    logger.info(f"   Samples: {len(X)}")
    logger.info(f"   Features: {len(X.columns)}")
    logger.info(f"   Labels: {len(y)}")
    logger.info(f"   Price range: ${prices.min():.2f} - ${prices.max():.2f}")
