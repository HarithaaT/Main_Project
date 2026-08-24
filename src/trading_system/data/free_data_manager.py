"""
Free Real-Time Data Manager
Combines multiple free data sources for redundancy and completeness
Priority: Twelve Data → Finnhub → Alpaca (delayed fallback)
"""

import pandas as pd
from typing import Dict, Optional, Any
from datetime import datetime, timedelta
from loguru import logger

try:
    from data.twelve_data_connector import TwelveDataConnector
    from data.finnhub_connector import FinnhubConnector
    from data.alpaca_connector import AlpacaConnector
except ImportError:
    # Running as standalone script
    from twelve_data_connector import TwelveDataConnector
    from finnhub_connector import FinnhubConnector
    from alpaca_connector import AlpacaConnector


class FreeDataManager:
    """
    Manages multiple free data sources with intelligent fallback
    
    Data Sources:
    1. Twelve Data (Real-time quotes - 800 calls/day) - PRIMARY
    2. Finnhub (Real-time quotes - 60 calls/min) - BACKUP
    3. Alpaca (Historical data + delayed quotes) - FALLBACK
    
    Strategy:
    - Try Twelve Data first for real-time prices
    - Fall back to Finnhub if Twelve Data fails
    - Use Alpaca for historical OHLCV data
    - Automatic fallback if primary sources fail
    """
    
    def __init__(
        self, 
        finnhub_key: str, 
        twelve_data_key: Optional[str] = None,
        alpaca_connector: Optional[AlpacaConnector] = None
    ):
        """
        Initialize data manager
        
        Args:
            finnhub_key: Finnhub API key
            twelve_data_key: Optional Twelve Data API key
            alpaca_connector: Optional Alpaca connector instance
        """
        self.twelve_data = TwelveDataConnector(twelve_data_key) if twelve_data_key else None
        self.finnhub = FinnhubConnector(finnhub_key)
        self.alpaca = alpaca_connector or AlpacaConnector()
        
        self.call_stats = {
            'twelve_data_quotes': 0,
            'finnhub_quotes': 0,
            'alpaca_historical': 0,
            'fallback_used': 0
        }
        
        logger.info("🚀 Free Data Manager initialized")
        if self.twelve_data:
            logger.info("   📊 Primary: Twelve Data (800/day)")
        logger.info("   📊 Backup: Finnhub (60/min)")
        logger.info("   📈 Historical: Alpaca")

    async def get_realtime_quote(self, symbol: str) -> Dict[str, Any]:
        """
        Get real-time quote with fallback
        
        Priority:
        1. Twelve Data (real-time, 800/day)
        2. Finnhub (real-time, 60/min)
        3. Alpaca (15-min delayed, fallback)
        
        Returns:
            {
                'symbol': 'AAPL',
                'price': 270.37,
                'open': 271.00,
                'high': 272.50,
                'low': 269.80,
                'volume': 45678900,
                'change_percent': -0.38,
                'timestamp': 1234567890,
                'source': 'twelve_data'
            }
        """
        
        # Try Twelve Data first (real-time, primary)
        if self.twelve_data:
            try:
                quote = self.twelve_data.get_quote(symbol)
                if quote and quote.get('price'):
                    self.call_stats['twelve_data_quotes'] += 1
                    quote['source'] = 'twelve_data'
                    logger.info(f"✅ Real-time quote from Twelve Data: {symbol} = ${quote['price']:.2f}")
                    return quote
            except Exception as e:
                logger.warning(f"Twelve Data failed for {symbol}: {e}")
        
        # Try Finnhub (real-time, backup)
        try:
            quote = self.finnhub.get_quote(symbol)
            if quote and quote.get('price'):
                self.call_stats['finnhub_quotes'] += 1
                quote['source'] = 'finnhub'
                logger.info(f"✅ Real-time quote from Finnhub: {symbol} = ${quote['price']:.2f}")
                return quote
        except Exception as e:
            logger.warning(f"Finnhub failed for {symbol}: {e}")
        
        # Fallback to Alpaca (delayed but better than nothing)
        try:
            market_data = await self.alpaca.get_market_data(symbol)
            if market_data:
                self.call_stats['fallback_used'] += 1
                
                quote = {
                    'symbol': symbol,
                    'price': market_data.get('current_price', 0),
                    'bid': market_data.get('bid', 0),
                    'ask': market_data.get('ask', 0),
                    'volume': market_data.get('volume', 0),
                    'timestamp': int(market_data.get('timestamp', datetime.now()).timestamp()),
                    'source': 'alpaca_fallback',
                    'note': '15-min delayed'
                }
                
                logger.warning(f"⚠️ Using Alpaca fallback (delayed) for {symbol}: ${quote['price']:.2f}")
                return quote
        except Exception as e:
            logger.error(f"Alpaca fallback failed for {symbol}: {e}")
        
        logger.error(f"❌ Could not get quote for {symbol} from any source")
        return {}
    
    async def get_historical_data(
        self, 
        symbol: str, 
        days: int = 60,
        timeframe: str = '1Day'
    ) -> pd.DataFrame:
        """
        Get historical OHLCV data
        
        Uses Alpaca for historical data (better coverage than Finnhub free tier)
        
        Returns:
            DataFrame with columns: datetime, open, high, low, close, volume
        """
        try:
            # Use Alpaca for historical data
            data = await self.alpaca.get_historical_data(symbol, days=days, timeframe=timeframe)
            
            if data is not None and not data.empty:
                self.call_stats['alpaca_historical'] += 1
                logger.info(f"✅ Historical data from Alpaca: {symbol} ({len(data)} bars)")
                return data
            else:
                logger.warning(f"No historical data for {symbol} from Alpaca")
                return pd.DataFrame()
                
        except Exception as e:
            logger.error(f"Error getting historical data for {symbol}: {e}")
            return pd.DataFrame()
    
    async def get_intraday_data(
        self, 
        symbol: str, 
        interval: str = '1min',
        days_back: int = 1
    ) -> pd.DataFrame:
        """
        Get intraday bars for technical analysis
        
        Uses Alpaca for intraday data
        
        Returns:
            DataFrame with intraday OHLCV bars
        """
        try:
            # Alpaca provides intraday data
            # For detailed intraday, we'd use Alpaca's bar API
            # For now, return historical daily data as baseline
            data = await self.get_historical_data(symbol, days=days_back)
            
            if not data.empty:
                logger.info(f"✅ Intraday data for {symbol}: {len(data)} bars")
                return data
            
            logger.warning(f"No intraday data for {symbol}")
            return pd.DataFrame()
            
        except Exception as e:
            logger.error(f"Error getting intraday data for {symbol}: {e}")
            return pd.DataFrame()
    
    async def get_market_data_for_analysis(self, symbol: str, days: int = 60) -> Optional[pd.DataFrame]:
        """
        Get complete market data package for AI analysis
        
        Combines:
        - Current real-time price (Finnhub)
        - Historical OHLCV data (Alpaca)
        
        Returns:
            DataFrame ready for feature engineering and ML
        """
        try:
            # Get historical data
            historical = await self.get_historical_data(symbol, days=days)
            
            if historical.empty:
                logger.warning(f"No historical data for {symbol}")
                return None
            
            # Get current quote to append as latest bar
            quote = await self.get_realtime_quote(symbol)
            
            if quote and quote.get('price'):
                # Create current bar from real-time quote
                current_bar = pd.DataFrame({
                    'open': [quote.get('open', quote['price'])],
                    'high': [quote.get('high', quote['price'])],
                    'low': [quote.get('low', quote['price'])],
                    'close': [quote['price']],
                    'volume': [quote.get('volume', 0)]
                }, index=[datetime.now()])
                
                # Append current data to historical
                data = pd.concat([historical, current_bar])
                
                logger.info(f"✅ Complete market data for {symbol}: {len(data)} bars (including live)")
                return data
            
            # Return historical only if no real-time available
            logger.info(f"✅ Historical market data for {symbol}: {len(historical)} bars")
            return historical
            
        except Exception as e:
            logger.error(f"Error getting market data for {symbol}: {e}")
            return None
    
    def get_call_statistics(self) -> Dict[str, int]:
        """Get API call statistics"""
        return {
            **self.call_stats,
            'finnhub_remaining': 60 - self.finnhub.get_call_count(),
            'total_finnhub': self.finnhub.get_call_count()
        }
    
    def reset_statistics(self):
        """Reset call counters"""
        self.call_stats = {
            'twelve_data_quotes': 0,
            'finnhub_quotes': 0,
            'alpaca_historical': 0,
            'fallback_used': 0
        }
        self.finnhub.reset_call_count()
        if self.twelve_data:
            self.twelve_data.calls_made = 0
        logger.info("🔄 Data manager statistics reset")


# Test function
async def test_data_manager():
    """Test the data manager"""
    import os
    from dotenv import load_dotenv
    
    load_dotenv()
    finnhub_key = os.getenv('FINNHUB_API_KEY')
    twelve_data_key = os.getenv('TWELVE_DATA_API_KEY')
    
    if not finnhub_key:
        print("❌ FINNHUB_API_KEY not found in .env")
        return
    
    print(f"\n{'='*70}")
    print("Testing Free Real-Time Data Manager (3-Source)")
    print(f"{'='*70}\n")
    
    manager = FreeDataManager(finnhub_key, twelve_data_key)
    
    # Test 1: Real-time quote
    print("1. Testing real-time quote for AAPL...")
    quote = await manager.get_realtime_quote('AAPL')
    if quote:
        print(f"   ✅ Current price: ${quote['price']:.2f}")
        print(f"   📊 Source: {quote.get('source', 'unknown')}")
        print(f"   🕐 Timestamp: {quote.get('timestamp', 'N/A')}")
    
    # Test 2: Historical data
    print("\n2. Testing historical data for AAPL (30 days)...")
    historical = await manager.get_historical_data('AAPL', days=30)
    if not historical.empty:
        print(f"   ✅ Got {len(historical)} days of data")
        print(f"   📅 From: {historical.index[0]}")
        print(f"   📅 To: {historical.index[-1]}")
        print(f"   💰 Latest close: ${historical['close'].iloc[-1]:.2f}")
    
    # Test 3: Complete analysis package
    print("\n3. Testing complete market data package for AAPL...")
    data = await manager.get_market_data_for_analysis('AAPL', days=30)
    if data is not None:
        print(f"   ✅ Complete dataset: {len(data)} bars")
        print(f"   💰 Current/Latest price: ${data['close'].iloc[-1]:.2f}")
        print(f"   📊 Ready for ML analysis")
    
    # Test 4: Statistics
    print("\n4. API Call Statistics:")
    stats = manager.get_call_statistics()
    if manager.twelve_data:
        print(f"   Twelve Data quotes: {stats.get('twelve_data_quotes', 0)}")
    print(f"   Finnhub quotes: {stats['finnhub_quotes']}")
    print(f"   Alpaca historical: {stats['alpaca_historical']}")
    print(f"   Fallbacks used: {stats['fallback_used']}")
    print(f"   Finnhub remaining: {stats['finnhub_remaining']}/60 per minute")
    
    print(f"\n{'='*70}\n")


if __name__ == "__main__":
    import asyncio
    import sys
    sys.path.insert(0, '..')
    asyncio.run(test_data_manager())
