"""
Test Angel One TOTP Authentication
Verifies automatic TOTP generation and authentication
"""
import asyncio
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from dotenv import load_dotenv
import os
from loguru import logger

# Load environment variables
load_dotenv()


async def test_totp_generation():
    """Test TOTP generation from secret"""
    print("=" * 70)
    print("TEST 1: TOTP Generation")
    print("=" * 70)
    
    try:
        import pyotp
        
        totp_secret = os.getenv('ANGEL_ONE_TOTP_SECRET')
        if not totp_secret:
            print("❌ ANGEL_ONE_TOTP_SECRET not found in .env")
            return False
        
        print(f"✅ TOTP Secret loaded: {totp_secret[:8]}...")
        
        # Generate TOTP
        totp_generator = pyotp.TOTP(totp_secret)
        totp_code = totp_generator.now()
        
        print(f"✅ TOTP Code generated: {totp_code}")
        print(f"   This code is valid for 30 seconds")
        print(f"   New code generates automatically every 30 seconds")
        print()
        
        return True
        
    except ImportError:
        print("❌ pyotp not installed")
        print("   Install with: pip install pyotp")
        return False
    except Exception as e:
        print(f"❌ Error generating TOTP: {e}")
        return False


async def test_angel_one_credentials():
    """Test if all Angel One credentials are configured"""
    print("=" * 70)
    print("TEST 2: Credentials Check")
    print("=" * 70)
    
    credentials = {
        'ANGEL_ONE_API_KEY': os.getenv('ANGEL_ONE_API_KEY'),
        'ANGEL_ONE_CLIENT_ID': os.getenv('ANGEL_ONE_CLIENT_ID'),
        'ANGEL_ONE_PASSWORD': os.getenv('ANGEL_ONE_PASSWORD'),
        'ANGEL_ONE_TOTP_SECRET': os.getenv('ANGEL_ONE_TOTP_SECRET'),
    }
    
    all_configured = True
    for key, value in credentials.items():
        if value:
            if key == 'ANGEL_ONE_PASSWORD':
                print(f"✅ {key}: {'*' * len(value)}")
            elif key == 'ANGEL_ONE_TOTP_SECRET':
                print(f"✅ {key}: {value[:8]}...")
            else:
                print(f"✅ {key}: {value}")
        else:
            print(f"❌ {key}: NOT CONFIGURED")
            all_configured = False
    
    print()
    return all_configured


async def test_angel_one_connection():
    """Test Angel One authentication and connection"""
    print("=" * 70)
    print("TEST 3: Angel One Authentication")
    print("=" * 70)
    
    try:
        from data.angel_one_connector import AngelOneConnector
        
        print("Initializing Angel One connector...")
        connector = AngelOneConnector()
        
        print(f"Simulation Mode: {connector.simulation_mode}")
        
        if connector.simulation_mode:
            print("⚠️  Running in SIMULATION MODE")
            print("   Reasons could be:")
            print("   - Credentials not configured")
            print("   - Authentication failed")
            print("   - SmartAPI library not available")
            print()
            
            # Try to get profile (will be simulated)
            profile = await connector.get_profile()
            print(f"Simulated Profile: {profile}")
            return False
        else:
            print("✅ Running in LIVE MODE")
            print(f"   Session Token: {connector.session_token[:20] if connector.session_token else 'None'}...")
            print()
            
            # Try to get real profile
            print("Fetching profile data...")
            profile = await connector.get_profile()
            
            if 'error' not in profile:
                print("✅ Profile retrieved successfully!")
                print(f"   Name: {profile.get('name', 'N/A')}")
                print(f"   Client Code: {profile.get('clientcode', 'N/A')}")
                print(f"   Mobile: {profile.get('mobile', 'N/A')}")
                print()
                
                # Try to get account info
                print("Fetching account information...")
                account = await connector.get_account_info()
                print(f"Account Info: {account}")
                print()
                
                return True
            else:
                print(f"❌ Error getting profile: {profile.get('error')}")
                return False
        
    except Exception as e:
        print(f"❌ Error testing connection: {e}")
        import traceback
        traceback.print_exc()
        return False


async def main():
    """Run all tests"""
    print("\n")
    print("🔐 ANGEL ONE TOTP AUTHENTICATION TEST")
    print("=" * 70)
    print()
    
    # Test 1: TOTP Generation
    totp_ok = await test_totp_generation()
    
    # Test 2: Credentials
    creds_ok = await test_angel_one_credentials()
    
    # Test 3: Connection
    if totp_ok and creds_ok:
        conn_ok = await test_angel_one_connection()
    else:
        print("=" * 70)
        print("❌ Skipping connection test - prerequisites not met")
        print("=" * 70)
        conn_ok = False
    
    # Summary
    print()
    print("=" * 70)
    print("TEST SUMMARY")
    print("=" * 70)
    print(f"TOTP Generation:    {'✅ PASS' if totp_ok else '❌ FAIL'}")
    print(f"Credentials Check:  {'✅ PASS' if creds_ok else '❌ FAIL'}")
    print(f"Authentication:     {'✅ PASS' if conn_ok else '❌ FAIL or SIMULATION'}")
    print()
    
    if all([totp_ok, creds_ok, conn_ok]):
        print("🎉 ALL TESTS PASSED - Angel One is LIVE and ready!")
        print("   You can now trade on Indian markets (NSE/BSE)")
    elif all([totp_ok, creds_ok]):
        print("⚠️  TOTP working but authentication failed")
        print("   Possible reasons:")
        print("   1. Incorrect credentials (Client ID / Password)")
        print("   2. Angel One account not activated for API trading")
        print("   3. Network/API issues")
        print()
        print("   💡 System will run in SIMULATION mode for Indian markets")
    else:
        print("❌ Configuration incomplete")
        print("   Please configure Angel One credentials in .env file")
    
    print("=" * 70)
    print()


if __name__ == "__main__":
    asyncio.run(main())
