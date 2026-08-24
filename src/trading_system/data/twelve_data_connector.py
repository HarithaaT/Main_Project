"""
Twelve Data API Connector
Free tier: 800 API calls per day, real-time data
Documentation: https://twelvedata.com/docs
"""

import requests
import pandas as pd
from typing import Dict, Optional, Any
from datetime import datetime, timedelta
from loguru import logger


class TwelveDataConnector:
    """
    Connector for Twelve Data API (Free tier)
    
    Free Tier Limits:
    - 800 API credits per day
    - Real-time data for US stocks
    - 8 requests per minute
    
    Features:
    - Real-time quotes
    - Time series (OHLCV)
    - Technical indicators
    """
    
    def __init__(self, api_key: str):
        """
        Initialize Twelve Data connector
        
        Args:
            api_key: Twelve Data API key
        """
        self.api_key = api_key
        self.base_url = "https://api.twelvedata.com"
        self.calls_made = 0
        self.daily_limit = 800
        
        logger.info("🌐 Twelve Data connector initialized")
        logger.info(f"   📊 Daily limit: {self.daily_limit} calls")
    
    def get_quote(self, symbol: str) -> Optional[Dict[str, Any]]:
        """
        Get real-time quote for a symbol
        
        Args:
            symbol: Stock symbol (e.g., 'AAPL')
            
        Returns:
            Dict with quote data or None if failed
            {
                'symbol': 'AAPL',
                'price': 150.25,
                'open': 149.50,
                'high': 151.00,
                'low': 149.25,
                'volume': 50000000,
                'change': 0.75,
                'percent_change': 0.50,
                'timestamp': '2024-01-01 16:00:00'
            }
        """
        try:
            endpoint = f"{self.base_url}/quote"
            params = {
                'symbol': symbol,
                'apikey': self.api_key
            }
            
            response = requests.get(endpoint, params=params, timeout=10)
            response.raise_for_status()
            
            data = response.json()
            
            # Check for API errors
            if 'code' in data and data['code'] != 200:
                logger.warning(f"Twelve Data API error: {data.get('message', 'Unknown error')}")
                return None
            
            self.calls_made += 1
            
            # Parse response
            quote = {
                'symbol': data.get('symbol', symbol),
                'price': float(data.get('close', 0)),
                'open': float(data.get('open', 0)),
                'high': float(data.get('high', 0)),
                'low': float(data.get('low', 0)),
                'volume': int(data.get('volume', 0)),
                'change': float(data.get('change', 0)),
                'percent_change': float(data.get('percent_change', 0)),
                'timestamp': data.get('datetime', datetime.now().isoformat()),
                'exchange': data.get('exchange', 'UNKNOWN'),
                'currency': data.get('currency', 'USD')
            }
            
            logger.debug(f"✅ Twelve Data quote for {symbol}: ${quote['price']:.2f}")
            return quote
            
        except requests.exceptions.RequestException as e:
            logger.warning(f"Twelve Data request failed for {symbol}: {e}")
            return None
        except (ValueError, KeyError) as e:
            logger.warning(f"Failed to parse Twelve Data response for {symbol}: {e}")
            return None
    
    def get_time_series(
        self, 
        symbol: str, 
        interval: str = '1day',
        outputsize: int = 100
    ) -> Optional[pd.DataFrame]:
        """
        Get time series (OHLCV) data
        
        Args:
            symbol: Stock symbol
            interval: Time interval (1min, 5min, 15min, 30min, 1h, 1day, 1week, 1month)
            outputsize: Number of data points (max 5000)
            
        Returns:
            DataFrame with OHLCV data or None if failed
        """
        try:
            endpoint = f"{self.base_url}/time_series"
            params = {
                'symbol': symbol,
                'interval': interval,
                'outputsize': outputsize,
                'apikey': self.api_key
            }
            
            response = requests.get(endpoint, params=params, timeout=15)
            response.raise_for_status()
            
            data = response.json()
            
            # Check for API errors
            if 'code' in data and data['code'] != 200:
                logger.warning(f"Twelve Data API error: {data.get('message', 'Unknown error')}")
                return None
            
            self.calls_made += 1
            
            # Parse time series
            values = data.get('values', [])
            if not values:
                logger.warning(f"No time series data returned for {symbol}")
                return None
            
            # Convert to DataFrame
            df = pd.DataFrame(values)
            
            # Convert column types
            df['datetime'] = pd.to_datetime(df['datetime'])
            for col in ['open', 'high', 'low', 'close']:
                df[col] = pd.to_numeric(df[col], errors='coerce')
            df['volume'] = pd.to_numeric(df['volume'], errors='coerce').fillna(0).astype(int)
            
            # Rename and reorder columns
            df = df.rename(columns={'datetime': 'timestamp'})
            df = df[['timestamp', 'open', 'high', 'low', 'close', 'volume']]
            df = df.sort_values('timestamp').reset_index(drop=True)
            
            logger.debug(f"✅ Twelve Data time series for {symbol}: {len(df)} bars")
            return df
            
        except requests.exceptions.RequestException as e:
            logger.warning(f"Twelve Data request failed for {symbol}: {e}")
            return None
        except (ValueError, KeyError) as e:
            logger.warning(f"Failed to parse Twelve Data time series for {symbol}: {e}")
            return None
    
    def get_call_statistics(self) -> Dict[str, Any]:
        """Get API call statistics"""
        return {
            'calls_made': self.calls_made,
            'daily_limit': self.daily_limit,
            'remaining': self.daily_limit - self.calls_made,
            'usage_percent': (self.calls_made / self.daily_limit) * 100
        }


# Test function
def test_twelve_data():
    """Test Twelve Data connector"""
    import os
    from dotenv import load_dotenv
    
    load_dotenv()
    api_key = os.getenv('TWELVE_DATA_API_KEY')
    
    if not api_key:
        print("❌ TWELVE_DATA_API_KEY not found in environment")
        return
    
    connector = TwelveDataConnector(api_key)
    
    print("\n" + "="*60)
    print("Testing Twelve Data Connector")
    print("="*60)
    
    # Test quote
    print("\n1. Testing real-time quote for AAPL...")
    quote = connector.get_quote('AAPL')
    if quote:
        print(f"✅ Quote retrieved successfully!")
        print(f"   Symbol: {quote['symbol']}")
        print(f"   Price: ${quote['price']:.2f}")
        print(f"   Open: ${quote['open']:.2f}")
        print(f"   High: ${quote['high']:.2f}")
        print(f"   Low: ${quote['low']:.2f}")
        print(f"   Volume: {quote['volume']:,}")
        print(f"   Change: {quote['change']:+.2f} ({quote['percent_change']:+.2f}%)")
        print(f"   Timestamp: {quote['timestamp']}")
    else:
        print("❌ Failed to get quote")
    
    # Test time series
    print("\n2. Testing time series for AAPL (last 30 days)...")
    df = connector.get_time_series('AAPL', interval='1day', outputsize=30)
    if df is not None and not df.empty:
        print(f"✅ Time series retrieved successfully!")
        print(f"   Data points: {len(df)}")
        print(f"   Date range: {df['timestamp'].min()} to {df['timestamp'].max()}")
        print(f"\n   Latest 5 bars:")
        print(df.tail(5).to_string(index=False))
    else:
        print("❌ Failed to get time series")
    
    # Show statistics
    print("\n3. API Call Statistics:")
    stats = connector.get_call_statistics()
    print(f"   Calls made: {stats['calls_made']}")
    print(f"   Daily limit: {stats['daily_limit']}")
    print(f"   Remaining: {stats['remaining']}")
    print(f"   Usage: {stats['usage_percent']:.1f}%")
    
    print("\n" + "="*60)
    print("Test Complete!")
    print("="*60 + "\n")


if __name__ == "__main__":
    test_twelve_data()
