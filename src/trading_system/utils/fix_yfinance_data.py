"""
Quick Fix Script for yfinance Data Connectivity Issues
Tries multiple approaches to fetch market data
"""

import yfinance as yf
import pandas as pd
from datetime import datetime, timedelta

print("\n" + "="*80)
print("🔧 yfinance Data Connectivity Test & Fix")
print("="*80 + "\n")

# Test symbols
test_symbols = ["AAPL", "MSFT", "GOOGL", "TSLA", "SPY"]

def test_basic_download():
    """Test basic yfinance download"""
    print("📊 Test 1: Basic Download")
    print("-" * 40)
    
    for symbol in test_symbols:
        try:
            ticker = yf.Ticker(symbol)
            data = ticker.history(period="5d")
            
            if len(data) > 0:
                print(f"✅ {symbol}: Got {len(data)} rows")
                print(f"   Latest: {data.index[-1].strftime('%Y-%m-%d')} Close=${data['Close'].iloc[-1]:.2f}")
                return symbol, data  # Return first successful symbol
            else:
                print(f"⚠️ {symbol}: No data returned")
        except Exception as e:
            print(f"❌ {symbol}: Error - {str(e)}")
    
    return None, None

def test_alternative_periods():
    """Test different time periods"""
    print("\n📊 Test 2: Alternative Time Periods")
    print("-" * 40)
    
    periods = ["1d", "2d", "5d", "1mo"]
    symbol = "AAPL"
    
    for period in periods:
        try:
            ticker = yf.Ticker(symbol)
            data = ticker.history(period=period)
            
            if len(data) > 0:
                print(f"✅ {symbol} ({period}): Got {len(data)} rows")
                return data
            else:
                print(f"⚠️ {symbol} ({period}): No data")
        except Exception as e:
            print(f"❌ {symbol} ({period}): {str(e)}")
    
    return None

def test_date_range():
    """Test with explicit date range"""
    print("\n📊 Test 3: Explicit Date Range")
    print("-" * 40)
    
    end_date = datetime.now()
    start_date = end_date - timedelta(days=7)
    
    symbol = "AAPL"
    try:
        ticker = yf.Ticker(symbol)
        data = ticker.history(start=start_date, end=end_date)
        
        if len(data) > 0:
            print(f"✅ {symbol}: Got {len(data)} rows")
            print(f"   Date range: {data.index[0].strftime('%Y-%m-%d')} to {data.index[-1].strftime('%Y-%m-%d')}")
            return data
        else:
            print(f"⚠️ {symbol}: No data in date range")
    except Exception as e:
        print(f"❌ {symbol}: {str(e)}")
    
    return None

def test_download_method():
    """Test yf.download() instead of Ticker"""
    print("\n📊 Test 4: yf.download() Method")
    print("-" * 40)
    
    symbol = "AAPL"
    try:
        data = yf.download(symbol, period="5d", progress=False)
        
        if len(data) > 0:
            print(f"✅ {symbol}: Got {len(data)} rows")
            print(f"   Latest: {data.index[-1].strftime('%Y-%m-%d')}")
            return data
        else:
            print(f"⚠️ {symbol}: No data")
    except Exception as e:
        print(f"❌ {symbol}: {str(e)}")
    
    return None

def check_network():
    """Check if network/API is accessible"""
    print("\n📊 Test 5: Network Connectivity")
    print("-" * 40)
    
    import socket
    
    hosts = [
        ("query1.finance.yahoo.com", 80),
        ("query2.finance.yahoo.com", 80),
        ("google.com", 80)
    ]
    
    for host, port in hosts:
        try:
            socket.create_connection((host, port), timeout=5)
            print(f"✅ {host}: Reachable")
        except Exception as e:
            print(f"❌ {host}: Not reachable - {str(e)}")

def main():
    """Run all tests"""
    
    # Test 1: Basic download
    symbol, data = test_basic_download()
    
    # Test 2: Alternative periods
    if data is None:
        data = test_alternative_periods()
    
    # Test 3: Date range
    if data is None:
        data = test_date_range()
    
    # Test 4: Download method
    if data is None:
        data = test_download_method()
    
    # Test 5: Network check
    check_network()
    
    # Summary
    print("\n" + "="*80)
    print("📊 Summary")
    print("="*80)
    
    if data is not None:
        print(f"✅ SUCCESS: yfinance is working!")
        print(f"   Got {len(data)} rows of data")
        print(f"   Columns: {', '.join(data.columns.tolist())}")
        print("\n💡 Recommendation: yfinance connectivity is OK")
        print("   Issue may be temporary or symbol-specific")
    else:
        print("❌ FAILURE: Cannot fetch data from yfinance")
        print("\n🔧 Possible Solutions:")
        print("   1. Network Issue: Check firewall/proxy settings")
        print("   2. API Rate Limit: Wait 5-10 minutes and retry")
        print("   3. Yahoo Finance Down: Try alternative data source")
        print("\n📦 Alternative Data Sources:")
        print("   - Alpaca (free): pip install alpaca-py")
        print("   - Alpha Vantage (free): pip install alpha-vantage")
        print("   - Polygon.io (free tier): pip install polygon-api-client")
        print("   - IEX Cloud (free): pip install pyEX")
    
    print("\n" + "="*80 + "\n")

if __name__ == "__main__":
    main()
