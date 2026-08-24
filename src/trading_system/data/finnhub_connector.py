"""
Finnhub Free Tier Connector
Real-time US market data - 60 API calls per minute
https://finnhub.io/
"""

import requests
import pandas as pd
from typing import Dict, Optional, Any
from datetime import datetime, timedelta
from loguru import logger


class FinnhubConnector:
    """
    Finnhub Free Tier API Connector
    
    Free tier includes:
    - 60 API calls per minute
    - Real-time stock quotes
    - OHLCV candles
    - Company fundamentals
    - News sentiment
    """
    
    def __init__(self, api_key: str):
        self.base_url = "https://finnhub.io/api/v1"
        self.api_key = api_key
        self.call_count = 0
        logger.info("✅ Finnhub connector initialized (60 calls/min)")
        
    def get_quote(self, symbol: str) -> Dict[str, Any]:
        """
        Get real-time quote
        
        Returns:
            {
                'symbol': 'AAPL',
                'price': 150.25,
                'high': 151.00,
                'low': 149.50,
                'open': 150.00,
                'previous_close': 149.75,
                'change': 0.50,
                'change_percent': 0.33,
                'timestamp': 1234567890
            }
        """
        try:
            url = f"{self.base_url}/quote"
            params = {
                'symbol': symbol,
                'token': self.api_key
            }
            
            response = requests.get(url, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()
            
            self.call_count += 1
            
            # Finnhub response: {c, h, l, o, pc, t}
            # c=current, h=high, l=low, o=open, pc=previous close, t=timestamp
            
            if 'c' not in data or data['c'] == 0:
                logger.warning(f"No quote data for {symbol}")
                return {}
            
            current_price = float(data['c'])
            previous_close = float(data['pc'])
            change = current_price - previous_close
            change_percent = (change / previous_close * 100) if previous_close > 0 else 0
            
            result = {
                'symbol': symbol,
                'price': current_price,
                'high': float(data['h']),
                'low': float(data['l']),
                'open': float(data['o']),
                'previous_close': previous_close,
                'change': change,
                'change_percent': change_percent,
                'timestamp': int(data['t']),
                'source': 'finnhub'
            }
            
            logger.info(f"✅ Finnhub quote for {symbol}: ${current_price:.2f}")
            return result
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Finnhub API error for {symbol}: {e}")
            return {}
        except Exception as e:
            logger.error(f"Error parsing Finnhub quote for {symbol}: {e}")
            return {}
    
    def get_candles(
        self, 
        symbol: str, 
        resolution: str = '1',
        days_back: int = 1
    ) -> pd.DataFrame:
        """
        Get OHLCV candles
        
        Args:
            symbol: Stock symbol
            resolution: 1, 5, 15, 30, 60 (minutes) or D, W, M
            days_back: Number of days to look back
            
        Returns:
            DataFrame with columns: datetime, open, high, low, close, volume
        """
        try:
            to_ts = int(datetime.now().timestamp())
            from_ts = int((datetime.now() - timedelta(days=days_back)).timestamp())
            
            url = f"{self.base_url}/stock/candle"
            params = {
                'symbol': symbol,
                'resolution': resolution,
                'from': from_ts,
                'to': to_ts,
                'token': self.api_key
            }
            
            response = requests.get(url, params=params, timeout=15)
            response.raise_for_status()
            data = response.json()
            
            self.call_count += 1
            
            if data.get('s') != 'ok':
                logger.warning(f"No candle data for {symbol}: {data.get('s')}")
                return pd.DataFrame()
            
            # Finnhub response: {c, h, l, o, t, v, s}
            df = pd.DataFrame({
                'timestamp': data['t'],
                'open': data['o'],
                'high': data['h'],
                'low': data['l'],
                'close': data['c'],
                'volume': data['v']
            })
            
            df['datetime'] = pd.to_datetime(df['timestamp'], unit='s')
            df = df[['datetime', 'open', 'high', 'low', 'close', 'volume']]
            df.set_index('datetime', inplace=True)
            
            logger.info(f"✅ Finnhub candles for {symbol}: {len(df)} bars")
            return df
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Finnhub candles API error for {symbol}: {e}")
            return pd.DataFrame()
        except Exception as e:
            logger.error(f"Error parsing Finnhub candles for {symbol}: {e}")
            return pd.DataFrame()
    
    def get_company_profile(self, symbol: str) -> Dict[str, Any]:
        """Get company profile and fundamentals"""
        try:
            url = f"{self.base_url}/stock/profile2"
            params = {
                'symbol': symbol,
                'token': self.api_key
            }
            
            response = requests.get(url, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()
            
            self.call_count += 1
            
            logger.info(f"✅ Finnhub profile for {symbol}")
            return data
            
        except Exception as e:
            logger.error(f"Error getting profile for {symbol}: {e}")
            return {}
    
    def get_news_sentiment(self, symbol: str) -> Dict[str, Any]:
        """
        Get news sentiment for symbol
        
        Returns sentiment scores and statistics
        """
        try:
            url = f"{self.base_url}/news-sentiment"
            params = {
                'symbol': symbol,
                'token': self.api_key
            }
            
            response = requests.get(url, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()
            
            self.call_count += 1
            
            if data:
                logger.info(f"✅ Finnhub sentiment for {symbol}: {data.get('sentiment', 'N/A')}")
            
            return data
            
        except Exception as e:
            logger.error(f"Error getting sentiment for {symbol}: {e}")
            return {}
    
    def get_call_count(self) -> int:
        """Get number of API calls made"""
        return self.call_count
    
    def reset_call_count(self):
        """Reset call counter"""
        self.call_count = 0
        logger.info("🔄 Finnhub call counter reset")


# Test function
async def test_finnhub():
    """Test Finnhub connector"""
    import os
    from dotenv import load_dotenv
    
    load_dotenv()
    api_key = os.getenv('FINNHUB_API_KEY')
    
    if not api_key:
        print("❌ FINNHUB_API_KEY not found in .env")
        return
    
    print(f"\n{'='*60}")
    print("Testing Finnhub Connector")
    print(f"{'='*60}\n")
    
    finnhub = FinnhubConnector(api_key)
    
    # Test quote
    print("1. Testing real-time quote for AAPL...")
    quote = finnhub.get_quote('AAPL')
    if quote:
        print(f"   ✅ Price: ${quote['price']:.2f}")
        print(f"   📊 Change: {quote['change_percent']:+.2f}%")
    
    # Test candles
    print("\n2. Testing intraday candles for AAPL...")
    candles = finnhub.get_candles('AAPL', resolution='5', days_back=1)
    if not candles.empty:
        print(f"   ✅ Got {len(candles)} 5-minute bars")
        print(f"   Latest close: ${candles['close'].iloc[-1]:.2f}")
    
    # Test profile
    print("\n3. Testing company profile for AAPL...")
    profile = finnhub.get_company_profile('AAPL')
    if profile:
        print(f"   ✅ Company: {profile.get('name', 'N/A')}")
        print(f"   Industry: {profile.get('finnhubIndustry', 'N/A')}")
    
    print(f"\n📊 Total API calls used: {finnhub.get_call_count()}/60 per minute")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    import asyncio
    asyncio.run(test_finnhub())
