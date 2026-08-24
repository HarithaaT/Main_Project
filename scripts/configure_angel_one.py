"""
Angel One Configuration Script
Sets up Angel One API with provided credentials
"""
import sys
import os
from pathlib import Path
from dotenv import load_dotenv

# Add current directory to Python path
sys.path.insert(0, str(Path(__file__).parent))

def main():
    """Main configuration function"""
    print("=" * 60)
    print("ANGEL ONE API CONFIGURATION")
    print("=" * 60)
    
    # Load environment variables
    load_dotenv()
    
    print("🔧 Checking Angel One API credentials...")
    api_key = os.getenv('ANGEL_ONE_API_KEY')
    client_id = os.getenv('ANGEL_ONE_CLIENT_ID')
    password = os.getenv('ANGEL_ONE_PASSWORD')
    totp_secret = os.getenv('ANGEL_ONE_TOTP_SECRET')
    
    print(f"API Key: {api_key}")
    print(f"Client ID: {client_id}")
    print(f"Password: {'*' * len(password) if password and password != 'your_password_here' else 'Not set'}")
    print(f"TOTP Secret: {totp_secret[:8]}..." if totp_secret and len(totp_secret) > 8 else totp_secret)
    print()
    
    # Check credential status
    credentials_complete = all([
        api_key and api_key != "your_api_key_here",
        client_id and client_id != "your_client_id_here", 
        password and password != "your_password_here",
        totp_secret and totp_secret != "your_totp_secret_here"
    ])
    
    if not credentials_complete:
        print("⚠️ INCOMPLETE CREDENTIALS DETECTED")
        print()
        print("Angel One API requires the following credentials:")
        print(f"1. {'✅' if api_key and api_key != 'your_api_key_here' else '❌'} API Key: {'PROVIDED' if api_key and api_key != 'your_api_key_here' else 'MISSING'}")
        print(f"2. {'✅' if client_id and client_id != 'your_client_id_here' else '❌'} Client ID: {'PROVIDED' if client_id and client_id != 'your_client_id_here' else 'MISSING'}")
        print(f"3. {'✅' if password and password != 'your_password_here' else '❌'} Password: {'PROVIDED' if password and password != 'your_password_here' else 'MISSING'}")
        print(f"4. {'✅' if totp_secret and totp_secret != 'your_totp_secret_here' else '❌'} TOTP Secret: {'PROVIDED' if totp_secret and totp_secret != 'your_totp_secret_here' else 'MISSING'}")
        print()
        print("📋 To complete Angel One setup, you need to provide:")
        if not client_id or client_id == "your_client_id_here":
            print("   • Client ID (your Angel One trading account number/client code)")
        if not password or password == "your_password_here":
            print("   • Login Password (your Angel One account password)")
        print()
        print("💡 Once you have these credentials, please provide them and I'll update the configuration!")
        print("=" * 60)
        return 1
    
    print("🧪 Testing Angel One connection...")
    try:
        # Only test if we have complete credentials
        from data.angel_one_connector import AngelOneConnector
        import asyncio
        
        connector = AngelOneConnector()
        
        # Test connection
        async def test_connection():
            profile = await connector.get_profile()
            return profile
        
        profile = asyncio.run(test_connection())
        
        if profile and 'error' not in profile:
            print("✅ Angel One connection successful!")
            print(f"Profile data: {profile}")
            success = True
        else:
            print(f"❌ Angel One connection failed: {profile}")
            success = False
            
    except Exception as e:
        print(f"❌ Angel One connection test failed: {e}")
        success = False
    
    print("=" * 60)
    if credentials_complete and success:
        print("✅ ANGEL ONE CONFIGURATION COMPLETED SUCCESSFULLY")
        print("\nYour system now supports:")
        print("🇺🇸 US Markets (Alpaca) - Fully configured")
        print("🇮🇳 Indian Markets (Angel One) - Fully configured")
    elif credentials_complete:
        print("⚠️ ANGEL ONE CONFIGURATION COMPLETED WITH CONNECTION ISSUES")
        print("Credentials are set but connection test failed")
    else:
        print("⚠️ ANGEL ONE CONFIGURATION INCOMPLETE")
        print("Waiting for Client ID and Password...")
    print("=" * 60)
    
    return 0 if (credentials_complete and success) else 1

if __name__ == "__main__":
    sys.exit(main())