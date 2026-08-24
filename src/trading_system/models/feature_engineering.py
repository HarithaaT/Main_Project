"""
Feature Engineering Module
Creates technical, sentiment, and cross-market features for ML models
"""
import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple, Any
try:
    import ta  # type: ignore
    TA_AVAILABLE = True
except ImportError as e:
    print(f"Technical analysis imports failed: {e}. Please install: pip install ta")
    TA_AVAILABLE = False
    class ta:
        class volume:
            @staticmethod
            def on_balance_volume(close, volume): return close * 0
        class volatility:
            @staticmethod
            def true_range(high, low, close): return high - low
            @staticmethod
            def average_true_range(high, low, close, window=14): return (high - low).rolling(window).mean()
            @staticmethod
            def bollinger_hband(close, window=20): return close.rolling(window).mean() + 2 * close.rolling(window).std()
            @staticmethod
            def bollinger_mavg(close, window=20): return close.rolling(window).mean()
            @staticmethod
            def bollinger_lband(close, window=20): return close.rolling(window).mean() - 2 * close.rolling(window).std()
        class momentum:
            @staticmethod
            def rsi(close, window=14): return 50  # Dummy value
            @staticmethod
            def stoch(high, low, close): return 50
            @staticmethod
            def stoch_signal(high, low, close): return 50
            @staticmethod
            def williams_r(high, low, close): return -50
            @staticmethod
            def roc(close, window=10): return close.pct_change(window) * 100
        class trend:
            @staticmethod
            def macd(close): return close * 0
            @staticmethod
            def macd_signal(close): return close * 0
            @staticmethod
            def macd_diff(close): return close * 0
            @staticmethod
            def cci(high, low, close): return 0
            @staticmethod
            def sma_indicator(close, window=20): return close.rolling(window).mean()
            @staticmethod
            def ema_indicator(close, window=20): return close.ewm(span=window).mean()
            @staticmethod
            def adx(high, low, close): return 25
            @staticmethod
            def adx_pos(high, low, close): return 25
            @staticmethod
            def adx_neg(high, low, close): return 25
            @staticmethod
            def psar_down(high, low, close): return low * 0.95
            @staticmethod
            def aroon_up(high, low): return 50
            @staticmethod
            def aroon_down(high, low): return 50
    
    class yf:
        @staticmethod
        def download(symbol, period="5d", interval="1d"):
            return pd.DataFrame()
            
from datetime import datetime, timedelta
from loguru import logger


class FeatureEngineer:
    """Feature engineering for trading signals"""
    
    def __init__(self):
        self.feature_cache = {}
        self.lookback_periods = [5, 10, 20, 50, 200]
        
    def create_technical_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Create comprehensive technical indicators"""
        try:
            features_df = df.copy()
            
            # Price-based features
            features_df = self._add_price_features(features_df)
            
            # Volume features
            features_df = self._add_volume_features(features_df)
            
            # Volatility features
            features_df = self._add_volatility_features(features_df)
            
            # Momentum features
            features_df = self._add_momentum_features(features_df)
            
            # Trend features
            features_df = self._add_trend_features(features_df)
            
            # Support/Resistance features
            features_df = self._add_support_resistance_features(features_df)
            
            # Pattern recognition features
            features_df = self._add_pattern_features(features_df)
            
            logger.info(f"Created {len(features_df.columns) - len(df.columns)} technical features")
            return features_df
            
        except Exception as e:
            logger.error(f"Error creating technical features: {e}")
            return df
    
    def _add_price_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add price-based features"""
        # Returns
        for period in self.lookback_periods:
            df[f'return_{period}d'] = df['close'].pct_change(period)
            df[f'log_return_{period}d'] = np.log(df['close'] / df['close'].shift(period))
        
        # Price relative to moving averages
        for period in [10, 20, 50, 200]:
            ma = df['close'].rolling(period).mean()
            df[f'close_to_ma{period}'] = df['close'] / ma - 1
        
        # High/Low ratios
        df['hl_ratio'] = df['high'] / df['low']
        df['close_to_high'] = df['close'] / df['high']
        df['close_to_low'] = df['close'] / df['low']
        
        # Gaps
        df['gap'] = (df['open'] - df['close'].shift(1)) / df['close'].shift(1)
        df['gap_filled'] = (df['close'] >= df['open']).astype(int)
        
        return df
    
    def _add_volume_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add volume-based features"""
        # Volume moving averages
        for period in [10, 20, 50]:
            df[f'volume_ma{period}'] = df['volume'].rolling(period).mean()
            df[f'volume_ratio_{period}'] = df['volume'] / df[f'volume_ma{period}']
        
        # Price-volume features
        df['price_volume'] = df['close'] * df['volume']
        df['vwap'] = (df['price_volume'].rolling(20).sum() / df['volume'].rolling(20).sum())
        df['close_to_vwap'] = df['close'] / df['vwap'] - 1
        
        # Volume trend
        df['volume_trend'] = df['volume'].rolling(5).mean() / df['volume'].rolling(20).mean()
        
        # On-Balance Volume
        df['obv'] = ta.volume.on_balance_volume(df['close'], df['volume'])
        df['obv_ma'] = df['obv'].rolling(20).mean()
        
        return df
    
    def _add_volatility_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add volatility features"""
        try:
            # True Range calculation (manual if ta library fails)
            high_low = df['high'] - df['low']
            high_close = (df['high'] - df['close'].shift(1)).abs()
            low_close = (df['low'] - df['close'].shift(1)).abs()
            df['tr'] = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
            
            # ATR calculation
            for period in [14, 20, 50]:
                df[f'atr_{period}'] = df['tr'].rolling(period).mean()
        except:
            # Fallback ATR calculation
            df['tr'] = df['high'] - df['low']
            for period in [14, 20, 50]:
                df[f'atr_{period}'] = df['tr'].rolling(period).mean()
        
        # Historical volatility
        for period in [10, 20, 50]:
            returns = df['close'].pct_change()
            df[f'volatility_{period}d'] = returns.rolling(period).std() * np.sqrt(252)
        
        # Bollinger Bands (manual calculation)
        for period in [20, 50]:
            bb_mid = df['close'].rolling(period).mean()
            bb_std = df['close'].rolling(period).std()
            bb_high = bb_mid + 2 * bb_std
            bb_low = bb_mid - 2 * bb_std
            
            df[f'bb_position_{period}'] = (df['close'] - bb_low) / (bb_high - bb_low)
            df[f'bb_width_{period}'] = (bb_high - bb_low) / bb_mid
        
        # Keltner Channels
        df['kc_high'] = df['close'].rolling(20).mean() + 2 * df['atr_20']
        df['kc_low'] = df['close'].rolling(20).mean() - 2 * df['atr_20']
        df['kc_position'] = (df['close'] - df['kc_low']) / (df['kc_high'] - df['kc_low'])
        
        return df
    
    def _add_momentum_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add momentum indicators"""
        # RSI (manual calculation)
        for period in [14, 21, 50]:
            delta = df['close'].diff()
            gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()  # type: ignore
            loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()  # type: ignore
            rs = gain / loss
            df[f'rsi_{period}'] = 100 - (100 / (1 + rs))
        
        # Stochastic Oscillator (manual calculation)
        for period in [14, 21]:
            lowest_low = df['low'].rolling(window=period).min()
            highest_high = df['high'].rolling(window=period).max()
            df[f'stoch_k_{period}'] = 100 * (df['close'] - lowest_low) / (highest_high - lowest_low)
            df[f'stoch_d_{period}'] = df[f'stoch_k_{period}'].rolling(3).mean()
        
        # MACD (manual calculation)
        ema_12 = df['close'].ewm(span=12).mean()
        ema_26 = df['close'].ewm(span=26).mean()
        
        # Store EMAs in DataFrame
        df['ema_12'] = ema_12
        df['ema_26'] = ema_26
        
        # Calculate MACD indicators
        df['macd'] = ema_12 - ema_26
        df['macd_signal'] = df['macd'].ewm(span=9).mean()
        df['macd_histogram'] = df['macd'] - df['macd_signal']
        
        # Williams %R
        for period in [14, 21]:
            highest_high = df['high'].rolling(window=period).max()
            lowest_low = df['low'].rolling(window=period).min()
            df[f'williams_r_{period}'] = -100 * (highest_high - df['close']) / (highest_high - lowest_low)
        
        # Commodity Channel Index (CCI)
        for period in [14, 20]:
            typical_price = (df['high'] + df['low'] + df['close']) / 3
            sma_tp = typical_price.rolling(period).mean()
            # Replace deprecated mad() with manual calculation of mean absolute deviation
            mad = typical_price.rolling(period).apply(lambda x: np.mean(np.abs(x - np.mean(x))))
            df[f'cci_{period}'] = (typical_price - sma_tp) / (0.015 * mad)
        
        # Rate of Change (ROC)
        for period in [10, 20, 50]:
            df[f'roc_{period}'] = ((df['close'] - df['close'].shift(period)) / df['close'].shift(period)) * 100
        
        # Money Flow Index (MFI)
        for period in [14, 21]:
            typical_price = (df['high'] + df['low'] + df['close']) / 3
            raw_money_flow = typical_price * df['volume']
            
            positive_flow = raw_money_flow.where(typical_price > typical_price.shift(1), 0).rolling(period).sum()
            negative_flow = raw_money_flow.where(typical_price < typical_price.shift(1), 0).rolling(period).sum()
            
            money_ratio = positive_flow / negative_flow
            df[f'mfi_{period}'] = 100 - (100 / (1 + money_ratio))
        
        # Ultimate Oscillator
        prev_close = df['close'].shift(1)
        bp = df['close'] - pd.concat([df['low'], prev_close], axis=1).min(axis=1)
        tr = pd.concat([df['high'], prev_close], axis=1).max(axis=1) - pd.concat([df['low'], prev_close], axis=1).min(axis=1)
        
        avg7 = bp.rolling(7).sum() / tr.rolling(7).sum()
        avg14 = bp.rolling(14).sum() / tr.rolling(14).sum()
        avg28 = bp.rolling(28).sum() / tr.rolling(28).sum()
        
        df['ultimate_oscillator'] = 100 * (4 * avg7 + 2 * avg14 + avg28) / 7
        
        return df
    
    def _add_trend_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add trend indicators"""
        # Moving averages (including common EMA periods)
        for period in [5, 10, 12, 20, 26, 50, 100, 200]:
            df[f'sma_{period}'] = df['close'].rolling(period).mean()
            # Manual EMA calculation
            df[f'ema_{period}'] = df['close'].ewm(span=period).mean()
        
        # Moving average crossovers
        df['sma_cross_50_200'] = (df['sma_50'] > df['sma_200']).astype(int)
        df['ema_cross_12_26'] = (df['ema_12'] > df['ema_26']).astype(int)
        
        # Simple trend indicators (replacing complex TA library calls)
        df['price_above_sma20'] = (df['close'] > df['sma_20']).astype(int)
        df['price_above_ema20'] = (df['close'] > df['ema_20']).astype(int)
        
        return df
    
    def _add_support_resistance_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add support and resistance levels"""
        # Defragment dataframe before heavy column inserts to reduce pandas PerformanceWarning noise.
        df = df.copy()

        # Pivot points
        df['pivot'] = (df['high'] + df['low'] + df['close']) / 3
        df['r1'] = 2 * df['pivot'] - df['low']
        df['s1'] = 2 * df['pivot'] - df['high']
        df['r2'] = df['pivot'] + (df['high'] - df['low'])
        df['s2'] = df['pivot'] - (df['high'] - df['low'])
        
        # Distance to pivot levels
        df['close_to_pivot'] = df['close'] / df['pivot'] - 1
        df['close_to_r1'] = df['close'] / df['r1'] - 1
        df['close_to_s1'] = df['close'] / df['s1'] - 1
        
        # Recent highs/lows
        for period in [10, 20, 50]:
            df[f'high_{period}d'] = df['high'].rolling(period).max()
            df[f'low_{period}d'] = df['low'].rolling(period).min()
            df[f'close_to_high_{period}d'] = df['close'] / df[f'high_{period}d'] - 1
            df[f'close_to_low_{period}d'] = df['close'] / df[f'low_{period}d'] - 1
        
        return df
    
    def _add_pattern_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add candlestick pattern features"""
        # Defragment dataframe before heavy column inserts to reduce pandas PerformanceWarning noise.
        df = df.copy()

        # Doji patterns
        body_size = abs(df['close'] - df['open'])
        candle_range = df['high'] - df['low']
        df['doji'] = (body_size / candle_range < 0.1).astype(int)
        
        # Hammer patterns
        lower_shadow = df['low'].where(df['close'] > df['open'], df['open']) - df['low']
        upper_shadow = df['high'] - df['high'].where(df['close'] > df['open'], df['close'])
        df['hammer'] = ((lower_shadow > 2 * body_size) & (upper_shadow < body_size)).astype(int)
        
        # Shooting star
        df['shooting_star'] = ((upper_shadow > 2 * body_size) & (lower_shadow < body_size)).astype(int)
        
        # Engulfing patterns
        df['bullish_engulfing'] = ((df['close'] > df['open']) & 
                                  (df['close'].shift(1) < df['open'].shift(1)) &
                                  (df['close'] > df['open'].shift(1)) &
                                  (df['open'] < df['close'].shift(1))).astype(int)
        
        df['bearish_engulfing'] = ((df['close'] < df['open']) & 
                                  (df['close'].shift(1) > df['open'].shift(1)) &
                                  (df['close'] < df['open'].shift(1)) &
                                  (df['open'] > df['close'].shift(1))).astype(int)
        
        return df
    
    def create_cross_market_features(self, us_data: pd.DataFrame, india_data: pd.DataFrame) -> pd.DataFrame:
        """Create cross-market correlation features"""
        try:
            features = pd.DataFrame()
            
            # Align data by date
            us_data_daily = us_data.groupby(pd.Grouper(freq='D')).last()
            india_data_daily = india_data.groupby(pd.Grouper(freq='D')).last()
            
            # Merge on common dates
            combined = pd.merge(us_data_daily, india_data_daily, left_index=True, right_index=True, 
                              suffixes=('_us', '_india'), how='inner')
            
            if combined.empty:
                return features
            
            # Cross-market correlations
            for period in [5, 10, 20]:
                us_returns = combined['close_us'].pct_change()
                india_returns = combined['close_india'].pct_change()
                
                correlation = us_returns.rolling(period).corr(india_returns)
                features[f'cross_correlation_{period}d'] = correlation
            
            # Relative performance
            us_normalized = combined['close_us'] / combined['close_us'].iloc[0]
            india_normalized = combined['close_india'] / combined['close_india'].iloc[0]
            features['relative_performance'] = us_normalized - india_normalized
            
            # Lead-lag relationships
            for lag in [1, 2, 3]:
                features[f'us_lead_india_{lag}d'] = combined['close_us'].shift(lag).corr(combined['close_india'])
                features[f'india_lead_us_{lag}d'] = combined['close_india'].shift(lag).corr(combined['close_us'])
            
            # Volatility spillover
            us_vol = combined['close_us'].pct_change().rolling(20).std()
            india_vol = combined['close_india'].pct_change().rolling(20).std()
            features['volatility_ratio'] = us_vol / india_vol
            
            logger.info(f"Created {len(features.columns)} cross-market features")
            return features
            
        except Exception as e:
            logger.error(f"Error creating cross-market features: {e}")
            return pd.DataFrame()
    
    def create_sentiment_features(self, news_data: Optional[List[Dict]] = None, 
                                social_data: Optional[List[Dict]] = None) -> Dict[str, float]:
        """Create sentiment-based features"""
        try:
            sentiment_features = {}
            
            # News sentiment
            if news_data:
                news_scores = [item.get('sentiment_score', 0) for item in news_data]
                sentiment_features.update({
                    'news_sentiment_avg': np.mean(news_scores) if news_scores else 0,
                    'news_sentiment_std': np.std(news_scores) if len(news_scores) > 1 else 0,
                    'news_count': len(news_data),
                    'news_sentiment_trend': self._calculate_sentiment_trend(news_scores)
                })
            
            # Social media sentiment
            if social_data:
                social_scores = [item.get('sentiment_score', 0) for item in social_data]
                sentiment_features.update({
                    'social_sentiment_avg': np.mean(social_scores) if social_scores else 0,
                    'social_sentiment_std': np.std(social_scores) if len(social_scores) > 1 else 0,
                    'social_mentions': len(social_data),
                    'social_sentiment_trend': self._calculate_sentiment_trend(social_scores)
                })
            
            # Fear & Greed Index (placeholder)
            sentiment_features['fear_greed_index'] = 50  # Neutral
            
            # VIX-related features (placeholders - use Alpaca for real VIX data)
            sentiment_features['vix_level'] = 20  # Default value
            sentiment_features['vix_change'] = 0
            
            return sentiment_features
            
        except Exception as e:
            logger.error(f"Error creating sentiment features: {e}")
            return {}
    
    def _calculate_sentiment_trend(self, scores: List[float]) -> float:
        """Calculate sentiment trend over time"""
        if len(scores) < 2:
            return 0
        
        # Simple linear trend
        x = np.arange(len(scores))
        trend = np.polyfit(x, scores, 1)[0]
        return trend
    
    def create_economic_features(self, symbol: str) -> Dict[str, float]:
        """Create macroeconomic features"""
        try:
            features = {}
            
            # Interest rates (placeholder)
            features['fed_rate'] = 5.0  # Current Fed rate
            features['rbi_rate'] = 6.5  # Current RBI rate
            features['rate_differential'] = features['rbi_rate'] - features['fed_rate']
            
            # Currency features (placeholders - use Alpaca/forex API for real data)
            features['usd_inr_rate'] = 83.0  # Default USD/INR rate
            features['usd_inr_change'] = 0
            
            # Market indices (placeholders - use Alpaca for SPY, Angel One for Nifty)
            features['spy_return'] = 0
            features['nifty_return'] = 0
            
            return features
            
        except Exception as e:
            logger.error(f"Error creating economic features: {e}")
            return {}
    
    def create_time_features(self, timestamp: datetime) -> Dict[str, int]:
        """Create time-based features"""
        features = {
            'hour': timestamp.hour,
            'day_of_week': timestamp.weekday(),
            'day_of_month': timestamp.day,
            'month': timestamp.month,
            'quarter': (timestamp.month - 1) // 3 + 1,
            'is_month_end': 1 if timestamp.day >= 25 else 0,
            'is_quarter_end': 1 if timestamp.month in [3, 6, 9, 12] and timestamp.day >= 25 else 0,
            'is_year_end': 1 if timestamp.month == 12 and timestamp.day >= 25 else 0
        }
        
        # Market session features
        features['is_us_premarket'] = 1 if 9 <= timestamp.hour < 14 else 0  # 4-9:30 AM EST in IST
        features['is_us_regular'] = 1 if 19 <= timestamp.hour or timestamp.hour < 1 else 0  # 9:30 AM - 4 PM EST in IST
        features['is_india_regular'] = 1 if 9 <= timestamp.hour < 16 else 0  # 9:15 AM - 3:30 PM IST
        
        return features
    
    def combine_all_features(self, 
                           price_data: pd.DataFrame, 
                           cross_market_data: Optional[pd.DataFrame] = None,
                           news_data: Optional[List[Dict]] = None,
                           social_data: Optional[List[Dict]] = None,
                           symbol: str = "AAPL") -> pd.DataFrame:
        """Combine all feature types into a single DataFrame"""
        try:
            # Start with technical features
            features_df = self.create_technical_features(price_data)
            
            # Add cross-market features if available
            if cross_market_data is not None and not cross_market_data.empty:
                cross_features = self.create_cross_market_features(price_data, cross_market_data)
                if not cross_features.empty:
                    features_df = pd.concat([features_df, cross_features], axis=1)
            
            # Add sentiment features
            sentiment_features = self.create_sentiment_features(news_data, social_data)
            for feature, value in sentiment_features.items():
                features_df[feature] = value
            
            # Add economic features
            economic_features = self.create_economic_features(symbol)
            for feature, value in economic_features.items():
                features_df[feature] = value
            
            # Add time features
            if not features_df.empty:
                time_features_list = []
                for timestamp in features_df.index:
                    time_features = self.create_time_features(timestamp)
                    time_features_list.append(time_features)
                
                time_df = pd.DataFrame(time_features_list, index=features_df.index)
                features_df = pd.concat([features_df, time_df], axis=1)
            
            # Remove NaN values
            # Use ffill() method instead of deprecated fillna method parameter
            features_df = features_df.ffill().fillna(0)
            
            logger.info(f"Combined feature set created with {len(features_df.columns)} features")
            return features_df
            
        except Exception as e:
            logger.error(f"Error combining features: {e}")
            return price_data
    
    async def generate_features(self, price_data: pd.DataFrame, symbol: str = "DEFAULT") -> pd.DataFrame:
        """
        Main method to generate all features for ML models
        This is the method called by the AI trading engine
        """
        try:
            logger.info(f"Generating features for {symbol}")
            
            if price_data.empty:
                logger.warning("Empty price data provided")
                return pd.DataFrame()
            
            # Start with technical features
            features_df = self.create_technical_features(price_data)
            
            # Add economic features
            economic_features = self.create_economic_features(symbol)
            for feature, value in economic_features.items():
                features_df[feature] = value
            
            # Add time features
            if not features_df.empty:
                time_features_list = []
                for timestamp in features_df.index:
                    time_features = self.create_time_features(timestamp)
                    time_features_list.append(time_features)
                
                time_df = pd.DataFrame(time_features_list, index=features_df.index)
                features_df = pd.concat([features_df, time_df], axis=1)
            
            # Clean data
            features_df = features_df.ffill().fillna(0)
            
            # Remove infinite values
            features_df = features_df.replace([np.inf, -np.inf], 0)
            
            logger.info(f"Generated {len(features_df.columns)} features for {symbol}")
            return features_df
            
        except Exception as e:
            logger.error(f"Error generating features for {symbol}: {e}")
            return price_data