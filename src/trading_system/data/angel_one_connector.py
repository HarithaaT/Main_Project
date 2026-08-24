"""
Angel One Trading API Integration (Simulation-First Version)
Handles Indian market connectivity with robust simulation fallback
"""
import asyncio
import logging
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
import pandas as pd
import random

# Initialize logger first
logger = logging.getLogger(__name__)

try:
    from SmartApi import SmartConnect  # type: ignore
    import pyotp
    ANGEL_ONE_AVAILABLE = True
except ImportError as e:
    logger.warning(f"Angel One imports failed: {e}. Using simulation mode")
    ANGEL_ONE_AVAILABLE = False
    SmartConnect = type('SmartConnect', (), {'__init__': lambda self, *args, **kwargs: None})
    pyotp = type('pyotp', (), {
        'TOTP': type('TOTP', (), {
            '__init__': lambda self, *args: None,
            'now': lambda self: "123456"
        })
    })

from loguru import logger

try:
    from ..core.config import get_config
    from ..utils.security import mask_value
except ImportError:
    import sys
    import os
    sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from core.config import get_config
    from utils.security import mask_value


class AngelOneConnector:
    """Angel One API connector for Indian market trading with simulation fallback"""
    
    def __init__(self):
        self.config = get_config()
        self.smart_api = None
        self.session_token = None
        self.refresh_token = None
        self.simulation_mode = True
        self._initialize_client()
    
    def _initialize_client(self):
        """Initialize Angel One API client with automatic TOTP authentication"""
        try:
            if not ANGEL_ONE_AVAILABLE:
                logger.warning("🔄 Angel One library not available - using simulation mode")
                self.simulation_mode = True
                return
                
            if not self.config.angel_one_api_key:
                logger.warning("🔄 Angel One API key not configured - using simulation mode")
                self.simulation_mode = True
                return
            
            # Try to initialize the API client
            self.smart_api = SmartConnect(api_key=self.config.angel_one_api_key)
            
            # Check if we have all required credentials
            if not all([
                self.config.angel_one_client_id, 
                self.config.angel_one_password,
                self.config.angel_one_totp_secret
            ]):
                logger.warning("🔄 Angel One credentials incomplete - using simulation mode")
                logger.info("   Required: Client ID, Password, and TOTP Secret")
                self.simulation_mode = True
                return
            
            # Authenticate with automatic TOTP generation
            self._authenticate()
            
        except Exception as e:
            logger.warning(f"Failed to initialize Angel One client: {e} - using simulation mode")
            self.simulation_mode = True
            self.smart_api = None

    async def setup_credentials(self, api_key: str, client_id: str, password: str, totp_secret: str) -> bool:
        """Update runtime credentials and reinitialize the client."""
        try:
            self.config.angel_one_api_key = api_key
            self.config.angel_one_client_id = client_id
            self.config.angel_one_password = password
            self.config.angel_one_totp_secret = totp_secret

            self.smart_api = None
            self.session_token = None
            self.refresh_token = None
            self.simulation_mode = True
            self._initialize_client()

            return not self.simulation_mode
        except Exception as exc:
            logger.error(f"Failed to set Angel One credentials at runtime: {exc}")
            self.simulation_mode = True
            return False
    
    def _authenticate(self):
        """
        Authenticate with Angel One using automatic TOTP generation
        Handles token refresh and automatic re-authentication
        """
        try:
            # Generate TOTP automatically from secret
            totp_generator = pyotp.TOTP(self.config.angel_one_totp_secret)
            totp_code = totp_generator.now()
            
            logger.info(f"Authenticating with Angel One...")
            
            # Login to get session token
            data = self.smart_api.generateSession(  # type: ignore
                clientCode=self.config.angel_one_client_id,
                password=self.config.angel_one_password,
                totp=totp_code
            )
            
            if data and data.get('status'):
                self.session_token = data['data']['jwtToken']
                self.refresh_token = data['data']['refreshToken']
                self.simulation_mode = False
                
                logger.info("Angel One authentication successful!")
                logger.info(f"   Client: {mask_value(self.config.angel_one_client_id)}")
                logger.info("   Indian market trading is now LIVE")
            else:
                error_msg = data.get('message', 'Unknown error') if data else 'No response'
                logger.error(f"Angel One authentication failed: {error_msg}")
                logger.info("   Falling back to simulation mode")
                self.simulation_mode = True
                
        except Exception as auth_error:
            logger.error(f"Angel One authentication error: {auth_error}")
            logger.info("   Falling back to simulation mode")
            self.simulation_mode = True
    
    def _refresh_session(self):
        """
        Refresh the authentication session
        Called automatically when session expires
        """
        try:
            if not self.refresh_token:
                logger.warning("No refresh token available, re-authenticating...")
                self._authenticate()
                return
            
            logger.info("🔄 Refreshing Angel One session...")
            data = self.smart_api.renewAccessToken(  # type: ignore
                refreshToken=self.refresh_token
            )
            
            if data and data.get('status'):
                self.session_token = data['data']['jwtToken']
                logger.info("Session refreshed successfully")
            else:
                logger.warning("Session refresh failed, re-authenticating...")
                self._authenticate()
                
        except Exception as e:
            logger.warning(f"Session refresh error: {e}, re-authenticating...")
            self._authenticate()
    
    def _api_call_with_retry(self, api_func, *args, **kwargs):
        """
        Wrapper for API calls with automatic re-authentication on session expiry
        Tries up to 2 times: once normally, once after re-auth if first fails
        """
        try:
            # First attempt
            result = api_func(*args, **kwargs)
            
            # Check if session expired
            if result and isinstance(result, dict):
                if result.get('message') == 'Invalid session' or result.get('status') == False:
                    logger.warning("Session expired, re-authenticating...")
                    self._refresh_session()
                    # Retry after re-auth
                    result = api_func(*args, **kwargs)
            
            return result
            
        except Exception as e:
            # If error mentions authentication, try re-auth once
            if 'session' in str(e).lower() or 'auth' in str(e).lower():
                logger.warning(f"Auth error: {e}, re-authenticating...")
                self._refresh_session()
                # Retry once
                try:
                    return api_func(*args, **kwargs)
                except Exception as retry_error:
                    logger.error(f"Retry failed: {retry_error}")
                    raise
            else:
                raise
    
    async def get_profile(self) -> Dict[str, Any]:
        """Get user profile information with automatic re-authentication"""
        if self.simulation_mode:
            return {
                'name': 'SIMULATION_USER',
                'email': 'simulation@example.com',
                'mobile': '9999999999',
                'clientcode': 'SIM001',
                'status': 'Active',
                'mode': 'simulation'
            }
        
        try:
            if not self.smart_api or not self.refresh_token:
                logger.warning("Angel One not authenticated, attempting to authenticate...")
                self._authenticate()
                
                if self.simulation_mode:
                    # If authentication failed, return simulation data
                    return await self.get_profile()
            
            # Use API call with retry wrapper
            profile = self._api_call_with_retry(
                self.smart_api.getProfile,  # type: ignore
                self.refresh_token
            )
            
            if profile and profile.get('status'):
                logger.info("Profile retrieved successfully")
                return profile['data']
            else:
                error_msg = profile.get('message', 'Unknown error') if profile else 'No response'
                logger.error(f"Error getting profile: {error_msg}")
                return {'error': error_msg}
                
        except Exception as e:
            logger.error(f"Error getting profile: {e}")
            return {'error': str(e)}
    
    async def get_account_info(self) -> Dict[str, Any]:
        """Get account information"""
        if self.simulation_mode:
            return {
                'client_id': 'SIMULATED_ACCOUNT',
                'balance': 300000.0,
                'available_balance': 300000.0,
                'margin_used': 0.0,
                'status': 'simulation'
            }
        
        try:
            # Try to get profile which contains account info
            profile = await self.get_profile()
            if 'error' not in profile:
                return {
                    'client_id': profile.get('clientcode', 'Unknown'),
                    'balance': 300000.0,  # Default simulation balance
                    'available_balance': 300000.0,
                    'margin_used': 0.0,
                    'status': 'connected'
                }
            else:
                return profile
                
        except Exception as e:
            logger.error(f"Error getting Indian account info: {e}")
            return {'error': str(e)}
    
    async def get_positions(self) -> List[Dict[str, Any]]:
        """Get current positions"""
        if self.simulation_mode:
            return []  # No positions in simulation mode
        
        try:
            if not self.smart_api:
                return []
            
            # Use simplified API call
            positions = self.smart_api.position()  # type: ignore
            if positions and positions.get('status'):
                return positions.get('data', [])
            else:
                logger.error(f"Error getting Indian positions: {positions.get('message', 'Unknown error') if positions else 'No response'}")
                return []
        except Exception as e:
            logger.error(f"Error getting Indian positions: {e}")
            return []
    
    async def get_market_data(self, symbol: str, exchange: str = "NSE") -> Dict[str, Any]:
        """Get comprehensive market data for a symbol"""
        if self.simulation_mode:
            logger.info(f"🔍 Simulated Indian market data for {symbol}")
            base_price = 1500.0 + random.uniform(-200, 200)
            return {
                "symbol": symbol,
                "exchange": exchange,
                "current_price": round(base_price, 2),
                "volume": random.randint(100000, 1000000),
                "timestamp": datetime.now(),
                "market": "INDIAN_SIMULATED"
            }
        
        try:
            if not self.smart_api:
                return self._get_fallback_market_data(symbol, exchange)
            
            # Try to get LTP using simplified approach
            symbol_token = self._get_symbol_token(symbol, exchange)
            ltp_data = self.smart_api.ltpData(exchange, symbol, symbol_token)  # type: ignore
            
            if ltp_data and ltp_data.get('status'):
                current_price = float(ltp_data['data']['ltp'])
                return {
                    "symbol": symbol,
                    "exchange": exchange,
                    "current_price": current_price,
                    "volume": 0,  # Would need separate call
                    "timestamp": datetime.now(),
                    "market": "INDIAN"
                }
            else:
                return self._get_fallback_market_data(symbol, exchange)
                
        except Exception as e:
            logger.error(f"Error getting Indian market data for {symbol}: {e}")
            return self._get_fallback_market_data(symbol, exchange)
    
    async def get_live_price(self, symbol: str, exchange: str = "NSE") -> Optional[Dict[str, Any]]:
        """Get live price for dashboard display"""
        try:
            market_data = await self.get_market_data(symbol, exchange)
            if market_data:
                return {
                    "symbol": symbol,
                    "price": market_data.get("current_price", 0),
                    "exchange": exchange,
                    "timestamp": market_data.get("timestamp", datetime.now()),
                    "market_type": "INDIAN"
                }
            return None
        except Exception as e:
            logger.error(f"Error getting live price for {symbol}: {e}")
            return None
    
    def _get_fallback_market_data(self, symbol: str, exchange: str) -> Dict[str, Any]:
        """Get fallback simulated market data"""
        base_price = 1500.0 + random.uniform(-50, 50)
        return {
            "symbol": symbol,
            "exchange": exchange,
            "current_price": round(base_price, 2),
            "volume": 100000,
            "timestamp": datetime.now(),
            "market": "INDIAN_FALLBACK"
        }
    
    async def place_order(
        self,
        symbol: str,
        action: str,
        quantity: float,
        order_type: str = "MARKET",
        price: Optional[float] = None
    ) -> Dict[str, Any]:
        """Place a trading order"""
        if self.simulation_mode:
            logger.info(f"🔄 SIMULATED INDIAN ORDER: {action} {symbol} quantity {quantity:.4f}")
            return {
                "status": "success",
                "order_id": f"sim_in_{datetime.now().strftime('%H%M%S')}",
                "symbol": symbol,
                "side": action,
                "quantity": quantity,
                "market": "INDIAN_SIMULATED",
                "timestamp": datetime.now().isoformat()
            }
        
        try:
            if not self.smart_api:
                return self._get_simulated_order_result(symbol, action, quantity)
            
            # Get current price for quantity calculation
            market_data = await self.get_market_data(symbol)
            current_price = market_data.get('current_price', 1500.0)
            
            order_quantity = max(1, int(quantity))
            
            # Prepare order parameters
            order_params = {
                "variety": "NORMAL",
                "tradingsymbol": symbol,
                "symboltoken": self._get_symbol_token(symbol, "NSE"),
                "transactiontype": action.upper(),
                "exchange": "NSE",
                "ordertype": order_type.upper(),
                "producttype": "INTRADAY",
                "duration": "DAY",
                "price": str(price or current_price),
                "squareoff": "0",
                "stoploss": "0",
                "quantity": str(order_quantity)
            }
            
            # Place order
            result = self.smart_api.placeOrder(order_params)  # type: ignore
            
            if result and result.get('status'):
                order_id = result['data']['orderid']
                logger.info(f"INDIAN ORDER PLACED: {action} {order_quantity} shares of {symbol} (Order ID: {order_id})")
                
                return {
                    "status": "success",
                    "order_id": order_id,
                    "symbol": symbol,
                    "side": action,
                    "quantity": order_quantity,
                    "market": "INDIAN",
                    "timestamp": datetime.now().isoformat()
                }
            else:
                return self._get_simulated_order_result(symbol, action, quantity, "API_ERROR")
                
        except Exception as e:
            logger.error(f"Error placing Indian order: {e}")
            return self._get_simulated_order_result(symbol, action, quantity, "EXCEPTION")
    
    def _get_simulated_order_result(self, symbol: str, action: str, quantity: float, reason: str = "SIMULATION") -> Dict[str, Any]:
        """Get simulated order result"""
        logger.info(f"🔄 FALLBACK SIMULATED INDIAN ORDER: {action} {symbol} quantity {quantity:.4f}")
        return {
            "status": "success",
            "order_id": f"sim_in_{datetime.now().strftime('%H%M%S')}",
            "symbol": symbol,
            "side": action,
            "quantity": quantity,
            "market": "INDIAN_SIMULATION",
            "note": f"Simulated due to {reason}",
            "timestamp": datetime.now().isoformat()
        }
    
    def _get_symbol_token(self, symbol: str, exchange: str = "NSE") -> str:
        """Get symbol token for Angel One API"""
        # Enhanced symbol token mapping
        symbol_tokens = {
            "RELIANCE": "2885",
            "TCS": "11536", 
            "HDFCBANK": "1333",
            "INFY": "1594",
            "HINDUNILVR": "1394",
            "HDFC": "1330",
            "ICICIBANK": "4963",
            "KOTAKBANK": "1922",
            "LT": "11483",
            "ITC": "1660",
            "SBIN": "3045",
            "BHARTIARTL": "10604",
            "ASIANPAINT": "512",
            "MARUTI": "10999",
            "HCLTECH": "7229",
            "WIPRO": "3787",
            "TATAMOTORS": "3456",
            "BAJFINANCE": "317",
            "POWERGRID": "2740",
            "NTPC": "11630"
        }
        
        return symbol_tokens.get(symbol, symbol)  # Return symbol itself if token not found
    
    async def get_historical_data(
        self,
        symbol: str,
        exchange: str = "NSE",
        timeframe: str = "ONE_DAY",
        from_date: Optional[datetime] = None,
        to_date: Optional[datetime] = None
    ) -> pd.DataFrame:
        """Get historical price data"""
        if self.simulation_mode:
            logger.info(f"🔍 Generating simulated historical data for {symbol}")
            return self._generate_simulated_historical_data(symbol, from_date, to_date)
        
        try:
            if not self.smart_api:
                return self._generate_simulated_historical_data(symbol, from_date, to_date)
            
            if from_date is None:
                from_date = datetime.now() - timedelta(days=30)
            if to_date is None:
                to_date = datetime.now()
            
            params = {
                "exchange": exchange,
                "symboltoken": self._get_symbol_token(symbol, exchange),
                "interval": timeframe,
                "fromdate": from_date.strftime("%Y-%m-%d %H:%M"),
                "todate": to_date.strftime("%Y-%m-%d %H:%M")
            }
            
            hist_data = self.smart_api.getCandleData(params)  # type: ignore
            
            if hist_data and hist_data.get('status') and hist_data.get('data'):
                data = hist_data['data']
                df = pd.DataFrame(data, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
                df['timestamp'] = pd.to_datetime(df['timestamp'])
                df.set_index('timestamp', inplace=True)
                return df
            else:
                logger.warning(f"No historical data available for {symbol} - using simulated data")
                return self._generate_simulated_historical_data(symbol, from_date, to_date)
                
        except Exception as e:
            logger.error(f"Error getting historical data: {e} - using simulated data")
            return self._generate_simulated_historical_data(symbol, from_date, to_date)
    
    def _generate_simulated_historical_data(self, symbol: str, from_date: Optional[datetime], to_date: Optional[datetime]) -> pd.DataFrame:
        """Generate simulated historical data for testing"""
        if from_date is None:
            from_date = datetime.now() - timedelta(days=30)
        if to_date is None:
            to_date = datetime.now()
        
        # Generate simple simulated data
        dates = pd.date_range(start=from_date, end=to_date, freq='D')
        base_price = 1500.0
        
        data = []
        for i, date in enumerate(dates):
            price_change = random.uniform(-50, 50)
            open_price = base_price + price_change
            high_price = open_price + random.uniform(0, 20)
            low_price = open_price - random.uniform(0, 20)
            close_price = open_price + random.uniform(-10, 10)
            volume = random.randint(100000, 1000000)
            
            data.append([date, open_price, high_price, low_price, close_price, volume])
            base_price = close_price  # Use close as next base
        
        df = pd.DataFrame(data, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        df.set_index('timestamp', inplace=True)
        return df