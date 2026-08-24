"""
Real Position Manager
Synchronizes positions with actual broker accounts and provides unified position tracking
"""
import asyncio
import logging
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, timedelta
import json
from dataclasses import dataclass, asdict
from pathlib import Path

# Configure logging
logger = logging.getLogger(__name__)

@dataclass
class Position:
    """Unified position data structure"""
    symbol: str
    exchange: str
    region: str  # 'indian' or 'us'
    quantity: float
    entry_price: float
    current_price: float
    market_value: float
    cost_basis: float
    unrealized_pnl: float
    unrealized_pnl_percent: float
    realized_pnl: float = 0.0
    side: str = "long"  # 'long' or 'short'
    last_updated: str = ""
    broker_data: Optional[Dict[str, Any]] = None
    
    def __post_init__(self):
        if self.last_updated == "":
            self.last_updated = datetime.now().isoformat()
        if self.broker_data is None:
            self.broker_data = {}

@dataclass 
class PortfolioSummary:
    """Unified portfolio summary"""
    total_value: float
    total_cost_basis: float
    total_unrealized_pnl: float
    total_realized_pnl: float
    total_pnl: float
    total_pnl_percent: float
    buying_power: float
    day_pnl: float
    positions_count: int
    indian_positions: int
    us_positions: int
    last_updated: str
    
class RealPositionManager:
    """Manages real positions from both Angel One and Alpaca brokers"""
    
    def __init__(self, alpaca_connector=None, angel_one_connector=None):
        """Initialize with broker connectors"""
        self.alpaca_connector = alpaca_connector
        self.angel_one_connector = angel_one_connector
        
        # Position cache
        self.positions_cache: Dict[str, Position] = {}
        self.portfolio_cache: Optional[PortfolioSummary] = None
        self.last_sync_time: Optional[datetime] = None
        self.sync_interval = timedelta(minutes=1)  # Sync every minute
        
        # Data persistence
        self.cache_file = Path("data/positions_cache.json")
        self.cache_file.parent.mkdir(exist_ok=True)
        
        # Load cached positions
        self._load_cached_positions()
    
    async def sync_all_positions(self, force_refresh: bool = False) -> bool:
        """Sync positions from both brokers"""
        try:
            # Check if we need to sync
            if (not force_refresh and self.last_sync_time and 
                datetime.now() - self.last_sync_time < self.sync_interval):
                logger.debug("Using cached positions (within sync interval)")
                return True
            
            logger.info("🔄 Synchronizing positions with brokers...")
            
            # Sync Indian positions (Angel One)
            indian_success = await self._sync_indian_positions()
            
            # Sync US positions (Alpaca)
            us_success = await self._sync_us_positions()
            
            if indian_success or us_success:
                self.last_sync_time = datetime.now()
                await self._update_portfolio_summary()
                self._save_cached_positions()
                logger.info(f"✅ Position sync completed - {len(self.positions_cache)} positions")
                return True
            else:
                logger.warning("⚠️ Failed to sync positions from both brokers")
                return False
                
        except Exception as e:
            logger.error(f"Error syncing positions: {e}")
            return False
    
    async def _sync_indian_positions(self) -> bool:
        """Sync positions from Angel One"""
        try:
            if not self.angel_one_connector:
                logger.warning("Angel One connector not available")
                return False
            
            raw_positions = await self.angel_one_connector.get_positions()
            
            if not raw_positions:
                logger.info("No Indian positions found")
                return True
            
            for raw_pos in raw_positions:
                try:
                    # Parse Angel One position data
                    symbol = raw_pos.get('tradingsymbol', '')
                    if not symbol:
                        continue
                    
                    quantity = float(raw_pos.get('netqty', 0))
                    if quantity == 0:
                        continue  # Skip zero positions
                    
                    # Create unified position
                    position = Position(
                        symbol=symbol,
                        exchange=raw_pos.get('exchange', 'NSE'),
                        region='indian',
                        quantity=abs(quantity),
                        entry_price=float(raw_pos.get('avgprice', 0)),
                        current_price=float(raw_pos.get('ltp', 0)),
                        market_value=float(raw_pos.get('netvalue', 0)),
                        cost_basis=float(raw_pos.get('totalbuyvalue', 0)),
                        unrealized_pnl=float(raw_pos.get('pnl', 0)),
                        unrealized_pnl_percent=float(raw_pos.get('pnlpercent', 0)),
                        side='long' if quantity > 0 else 'short',
                        broker_data=raw_pos
                    )
                    
                    position_key = f"indian_{symbol}"
                    self.positions_cache[position_key] = position
                    
                except Exception as e:
                    logger.error(f"Error parsing Indian position {raw_pos}: {e}")
                    continue
            
            logger.info(f"✅ Synced {len([p for p in self.positions_cache.values() if p.region == 'indian'])} Indian positions")
            return True
            
        except Exception as e:
            logger.error(f"Error syncing Indian positions: {e}")
            return False
    
    async def _sync_us_positions(self) -> bool:
        """Sync positions from Alpaca"""
        try:
            if not self.alpaca_connector:
                logger.warning("Alpaca connector not available")
                return False
            
            raw_positions = await self.alpaca_connector.get_positions()
            
            if not raw_positions:
                logger.info("No US positions found")
                return True
            
            for raw_pos in raw_positions:
                try:
                    symbol = raw_pos.get('symbol', '')
                    if not symbol:
                        continue
                    
                    quantity = float(raw_pos.get('qty', 0))
                    if quantity == 0:
                        continue
                    
                    # Create unified position
                    position = Position(
                        symbol=symbol,
                        exchange='NASDAQ',  # Default for US
                        region='us',
                        quantity=abs(quantity),
                        entry_price=float(raw_pos.get('cost_basis', 0)) / abs(quantity) if quantity != 0 else 0,
                        current_price=float(raw_pos.get('market_value', 0)) / abs(quantity) if quantity != 0 else 0,
                        market_value=float(raw_pos.get('market_value', 0)),
                        cost_basis=float(raw_pos.get('cost_basis', 0)),
                        unrealized_pnl=float(raw_pos.get('unrealized_pl', 0)),
                        unrealized_pnl_percent=float(raw_pos.get('unrealized_plpc', 0)) * 100,
                        side='long' if quantity > 0 else 'short',
                        broker_data=raw_pos
                    )
                    
                    position_key = f"us_{symbol}"
                    self.positions_cache[position_key] = position
                    
                except Exception as e:
                    logger.error(f"Error parsing US position {raw_pos}: {e}")
                    continue
            
            logger.info(f"✅ Synced {len([p for p in self.positions_cache.values() if p.region == 'us'])} US positions")
            return True
            
        except Exception as e:
            logger.error(f"Error syncing US positions: {e}")
            return False
    
    async def _update_portfolio_summary(self):
        """Update portfolio summary from current positions"""
        try:
            total_value = 0.0
            total_cost_basis = 0.0
            total_unrealized_pnl = 0.0
            total_realized_pnl = 0.0
            
            indian_count = 0
            us_count = 0
            
            for position in self.positions_cache.values():
                total_value += position.market_value
                total_cost_basis += position.cost_basis
                total_unrealized_pnl += position.unrealized_pnl
                total_realized_pnl += position.realized_pnl
                
                if position.region == 'indian':
                    indian_count += 1
                else:
                    us_count += 1
            
            total_pnl = total_unrealized_pnl + total_realized_pnl
            total_pnl_percent = (total_pnl / total_cost_basis * 100) if total_cost_basis > 0 else 0
            
            self.portfolio_cache = PortfolioSummary(
                total_value=total_value,
                total_cost_basis=total_cost_basis,
                total_unrealized_pnl=total_unrealized_pnl,
                total_realized_pnl=total_realized_pnl,
                total_pnl=total_pnl,
                total_pnl_percent=total_pnl_percent,
                buying_power=0.0,  # Would need account data
                day_pnl=0.0,  # Would need daily calculation
                positions_count=len(self.positions_cache),
                indian_positions=indian_count,
                us_positions=us_count,
                last_updated=datetime.now().isoformat()
            )
            
        except Exception as e:
            logger.error(f"Error updating portfolio summary: {e}")
    
    def get_all_positions(self) -> List[Position]:
        """Get all current positions"""
        return list(self.positions_cache.values())
    
    def get_positions_by_region(self, region: str) -> List[Position]:
        """Get positions for specific region"""
        return [pos for pos in self.positions_cache.values() if pos.region == region]
    
    def get_position(self, symbol: str, region: str) -> Optional[Position]:
        """Get specific position"""
        position_key = f"{region}_{symbol}"
        return self.positions_cache.get(position_key)
    
    def get_portfolio_summary(self) -> Optional[PortfolioSummary]:
        """Get portfolio summary"""
        return self.portfolio_cache
    
    async def get_account_info(self) -> Dict[str, Any]:
        """Get combined account information from both brokers"""
        try:
            account_info = {
                'indian': {},
                'us': {},
                'combined': {},
                'last_updated': datetime.now().isoformat()
            }
            
            # Get Indian account info
            if self.angel_one_connector:
                try:
                    indian_account = await self.angel_one_connector.get_account_info()
                    account_info['indian'] = indian_account
                except Exception as e:
                    logger.error(f"Error getting Indian account info: {e}")
                    account_info['indian'] = {'error': str(e)}
            
            # Get US account info
            if self.alpaca_connector:
                try:
                    us_account = await self.alpaca_connector.get_account_info()
                    account_info['us'] = us_account
                except Exception as e:
                    logger.error(f"Error getting US account info: {e}")
                    account_info['us'] = {'error': str(e)}
            
            # Combine account information
            if self.portfolio_cache:
                account_info['combined'] = {
                    'total_portfolio_value': self.portfolio_cache.total_value,
                    'total_pnl': self.portfolio_cache.total_pnl,
                    'total_positions': self.portfolio_cache.positions_count,
                    'indian_positions': self.portfolio_cache.indian_positions,
                    'us_positions': self.portfolio_cache.us_positions
                }
            
            return account_info
            
        except Exception as e:
            logger.error(f"Error getting account info: {e}")
            return {'error': str(e)}
    
    def _save_cached_positions(self):
        """Save positions to cache file"""
        try:
            cache_data = {
                'positions': {key: asdict(pos) for key, pos in self.positions_cache.items()},
                'portfolio_summary': asdict(self.portfolio_cache) if self.portfolio_cache else None,
                'last_sync': self.last_sync_time.isoformat() if self.last_sync_time else None
            }
            
            with open(self.cache_file, 'w') as f:
                json.dump(cache_data, f, indent=2, default=str)
                
        except Exception as e:
            logger.error(f"Error saving position cache: {e}")
    
    def _load_cached_positions(self):
        """Load positions from cache file"""
        try:
            if self.cache_file.exists():
                with open(self.cache_file, 'r') as f:
                    cache_data = json.load(f)
                
                # Load positions
                positions_data = cache_data.get('positions', {})
                for key, pos_data in positions_data.items():
                    self.positions_cache[key] = Position(**pos_data)
                
                # Load portfolio summary
                portfolio_data = cache_data.get('portfolio_summary')
                if portfolio_data:
                    self.portfolio_cache = PortfolioSummary(**portfolio_data)
                
                # Load last sync time
                last_sync = cache_data.get('last_sync')
                if last_sync:
                    self.last_sync_time = datetime.fromisoformat(last_sync)
                
                logger.info(f"📁 Loaded {len(self.positions_cache)} cached positions")
                
        except Exception as e:
            logger.error(f"Error loading position cache: {e}")
    
    async def get_real_pnl_data(self) -> Dict[str, Any]:
        """Get real P&L data from brokers"""
        try:
            await self.sync_all_positions()
            
            pnl_data = {
                'total_unrealized_pnl': 0.0,
                'total_realized_pnl': 0.0,
                'total_pnl': 0.0,
                'day_pnl': 0.0,
                'indian_pnl': 0.0,
                'us_pnl': 0.0,
                'position_breakdown': [],
                'last_updated': datetime.now().isoformat()
            }
            
            for position in self.positions_cache.values():
                pnl_data['total_unrealized_pnl'] += position.unrealized_pnl
                pnl_data['total_realized_pnl'] += position.realized_pnl
                
                if position.region == 'indian':
                    pnl_data['indian_pnl'] += position.unrealized_pnl
                else:
                    pnl_data['us_pnl'] += position.unrealized_pnl
                
                pnl_data['position_breakdown'].append({
                    'symbol': position.symbol,
                    'region': position.region,
                    'unrealized_pnl': position.unrealized_pnl,
                    'unrealized_pnl_percent': position.unrealized_pnl_percent,
                    'market_value': position.market_value
                })
            
            pnl_data['total_pnl'] = pnl_data['total_unrealized_pnl'] + pnl_data['total_realized_pnl']
            
            return pnl_data
            
        except Exception as e:
            logger.error(f"Error getting real P&L data: {e}")
            return {'error': str(e)}

# Global instance
real_position_manager = None

def get_real_position_manager(alpaca_connector=None, angel_one_connector=None) -> RealPositionManager:
    """Get or create the global real position manager"""
    global real_position_manager
    if real_position_manager is None:
        real_position_manager = RealPositionManager(alpaca_connector, angel_one_connector)
    return real_position_manager

if __name__ == "__main__":
    # Test the position manager
    async def test_position_manager():
        manager = RealPositionManager()
        await manager.sync_all_positions()
        
        positions = manager.get_all_positions()
        print(f"Found {len(positions)} positions")
        
        for pos in positions:
            print(f"{pos.symbol}: {pos.quantity} @ {pos.current_price} = {pos.market_value}")
        
        portfolio = manager.get_portfolio_summary()
        if portfolio:
            print(f"Portfolio Value: {portfolio.total_value}")
            print(f"Total P&L: {portfolio.total_pnl}")
    
    # Run test
    asyncio.run(test_position_manager())