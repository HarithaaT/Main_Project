"""
Order History and Portfolio Tracking System
Comprehensive tracking of all trades and portfolio performance
"""
import json
import os
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, asdict
import pandas as pd
from loguru import logger

@dataclass
class TradeRecord:
    """Individual trade record"""
    timestamp: datetime
    symbol: str
    action: str  # BUY, SELL
    quantity: float
    price: float
    amount: float
    market: str  # INDIAN, US
    order_id: str
    status: str  # success, failed, pending
    connector: str  # angel_one, alpaca
    fees: float = 0.0
    notes: str = ""
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization"""
        data = asdict(self)
        data['timestamp'] = self.timestamp.isoformat()
        return data
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'TradeRecord':
        """Create from dictionary"""
        data = data.copy()
        data['timestamp'] = datetime.fromisoformat(data['timestamp'])
        return cls(**data)

@dataclass
class PortfolioPosition:
    """Portfolio position tracking"""
    symbol: str
    market: str
    total_quantity: float
    average_price: float
    current_price: float
    total_invested: float
    current_value: float
    unrealized_pnl: float
    realized_pnl: float
    last_updated: datetime
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        data = asdict(self)
        data['last_updated'] = self.last_updated.isoformat()
        return data

class OrderHistoryTracker:
    """Comprehensive order and portfolio tracking"""
    
    def __init__(self, data_dir: str = "trading_data"):
        self.data_dir = data_dir
        self.trades_file = os.path.join(data_dir, "trade_history.json")
        self.portfolio_file = os.path.join(data_dir, "portfolio.json")
        
        # Create data directory if it doesn't exist
        os.makedirs(data_dir, exist_ok=True)
        
        # Load existing data
        self.trades: List[TradeRecord] = self._load_trades()
        self.portfolio: Dict[str, PortfolioPosition] = self._load_portfolio()
        
        logger.info(f"Order history tracker initialized with {len(self.trades)} trades")
    
    def clean_test_data(self):
        """Remove all test/demo trades and positions"""
        logger.info("Cleaning test and demo data from trade history...")
        
        # Filter out test trades
        original_count = len(self.trades)
        self.trades = [trade for trade in self.trades 
                      if not (trade.order_id.startswith('test_') or 
                             trade.notes.lower().startswith('test') or
                             trade.notes.lower().startswith('demo') or
                             trade.notes.lower().startswith('simulation'))]
        
        # Filter out test positions by symbol patterns
        test_keys = [key for key, position in self.portfolio.items() 
                    if position.symbol.upper().startswith('TEST') or 
                       key.startswith('test_')]
        
        for key in test_keys:
            del self.portfolio[key]
        
        # Save cleaned data
        self._save_trades()
        self._save_portfolio()
        
        removed_trades = original_count - len(self.trades)
        removed_positions = len(test_keys)
        
        logger.info(f"Cleaned {removed_trades} test trades and {removed_positions} test positions")
        print(f"✅ Removed {removed_trades} test trades and {removed_positions} test positions")
        return removed_trades, removed_positions

    def _load_trades(self) -> List[TradeRecord]:
        """Load trade history from file"""
        try:
            if os.path.exists(self.trades_file):
                with open(self.trades_file, 'r') as f:
                    data = json.load(f)
                return [TradeRecord.from_dict(trade) for trade in data]
        except Exception as e:
            logger.error(f"Error loading trade history: {e}")
        return []
    
    def _load_portfolio(self) -> Dict[str, PortfolioPosition]:
        """Load portfolio from file"""
        try:
            if os.path.exists(self.portfolio_file):
                with open(self.portfolio_file, 'r') as f:
                    data = json.load(f)
                portfolio = {}
                for key, pos_data in data.items():
                    pos_data['last_updated'] = datetime.fromisoformat(pos_data['last_updated'])
                    portfolio[key] = PortfolioPosition(**pos_data)
                return portfolio
        except Exception as e:
            logger.error(f"Error loading portfolio: {e}")
        return {}
    
    def _save_trades(self):
        """Save trade history to file"""
        try:
            with open(self.trades_file, 'w') as f:
                json.dump([trade.to_dict() for trade in self.trades], f, indent=2)
        except Exception as e:
            logger.error(f"Error saving trade history: {e}")
    
    def _save_portfolio(self):
        """Save portfolio to file"""
        try:
            portfolio_data = {key: pos.to_dict() for key, pos in self.portfolio.items()}
            with open(self.portfolio_file, 'w') as f:
                json.dump(portfolio_data, f, indent=2)
        except Exception as e:
            logger.error(f"Error saving portfolio: {e}")
    
    def record_trade(
        self,
        symbol: str,
        action: str,
        quantity: float,
        price: float,
        market: str,
        order_id: str,
        status: str = "success",
        connector: str = "unknown",
        fees: float = 0.0,
        notes: str = ""
    ):
        """Record a new trade"""
        trade = TradeRecord(
            timestamp=datetime.now(),
            symbol=symbol,
            action=action.upper(),
            quantity=quantity,
            price=price,
            amount=quantity * price,
            market=market.upper(),
            order_id=order_id,
            status=status,
            connector=connector,
            fees=fees,
            notes=notes
        )
        
        self.trades.append(trade)
        self._save_trades()
        
        # Update portfolio
        self._update_portfolio_position(trade)
        
        logger.info(f"📝 Trade recorded: {action} {quantity} {symbol} @ ₹{price:.2f}")
    
    def _update_portfolio_position(self, trade: TradeRecord):
        """Update portfolio position based on trade"""
        position_key = f"{trade.symbol}_{trade.market}"
        
        if position_key not in self.portfolio:
            # New position
            if trade.action == "BUY":
                self.portfolio[position_key] = PortfolioPosition(
                    symbol=trade.symbol,
                    market=trade.market,
                    total_quantity=trade.quantity,
                    average_price=trade.price,
                    current_price=trade.price,
                    total_invested=trade.amount + trade.fees,
                    current_value=trade.amount,
                    unrealized_pnl=0.0,
                    realized_pnl=0.0,
                    last_updated=trade.timestamp
                )
        else:
            # Existing position
            position = self.portfolio[position_key]
            
            if trade.action == "BUY":
                # Add to position
                new_total_quantity = position.total_quantity + trade.quantity
                new_total_invested = position.total_invested + trade.amount + trade.fees
                position.average_price = new_total_invested / new_total_quantity
                position.total_quantity = new_total_quantity
                position.total_invested = new_total_invested
                
            elif trade.action == "SELL":
                # Reduce position
                if trade.quantity <= position.total_quantity:
                    # Calculate realized P&L
                    realized_pnl = (trade.price - position.average_price) * trade.quantity - trade.fees
                    position.realized_pnl += realized_pnl
                    position.total_quantity -= trade.quantity
                    
                    if position.total_quantity <= 0:
                        # Position closed
                        del self.portfolio[position_key]
                        self._save_portfolio()
                        return
            
            position.last_updated = trade.timestamp
        
        self._save_portfolio()
    
    def update_current_prices(self, price_updates: Dict[str, float]):
        """Update current prices for portfolio valuation"""
        for position_key, position in self.portfolio.items():
            symbol = position.symbol
            if symbol in price_updates:
                position.current_price = price_updates[symbol]
                position.current_value = position.total_quantity * position.current_price
                position.unrealized_pnl = position.current_value - position.total_invested
                position.last_updated = datetime.now()
        
        self._save_portfolio()
    
    def get_trades_summary(self, days: int = 30) -> Dict[str, Any]:
        """Get trading summary for specified days"""
        cutoff_date = datetime.now() - timedelta(days=days)
        recent_trades = [t for t in self.trades if t.timestamp >= cutoff_date]
        
        if not recent_trades:
            return {
                "total_trades": 0,
                "successful_trades": 0,
                "failed_trades": 0,
                "success_rate": 0,
                "total_volume": 0,
                "markets": {},
                "top_symbols": []
            }
        
        successful_trades = [t for t in recent_trades if t.status == "success"]
        failed_trades = [t for t in recent_trades if t.status == "failed"]
        
        # Market breakdown
        markets = {}
        for trade in recent_trades:
            if trade.market not in markets:
                markets[trade.market] = {"count": 0, "volume": 0}
            markets[trade.market]["count"] += 1
            markets[trade.market]["volume"] += trade.amount
        
        # Top symbols
        symbol_counts = {}
        for trade in recent_trades:
            symbol_counts[trade.symbol] = symbol_counts.get(trade.symbol, 0) + 1
        
        top_symbols = sorted(symbol_counts.items(), key=lambda x: x[1], reverse=True)[:5]
        
        return {
            "total_trades": len(recent_trades),
            "successful_trades": len(successful_trades),
            "failed_trades": len(failed_trades),
            "success_rate": len(successful_trades) / len(recent_trades) * 100 if recent_trades else 0,
            "total_volume": sum(t.amount for t in recent_trades),
            "markets": markets,
            "top_symbols": top_symbols
        }
    
    def get_portfolio_summary(self) -> Dict[str, Any]:
        """Get current portfolio summary"""
        if not self.portfolio:
            return {
                "total_positions": 0,
                "total_invested": 0,
                "current_value": 0,
                "total_pnl": 0,
                "unrealized_pnl": 0,
                "realized_pnl": 0,
                "positions": []
            }
        
        total_invested = sum(pos.total_invested for pos in self.portfolio.values())
        current_value = sum(pos.current_value for pos in self.portfolio.values())
        unrealized_pnl = sum(pos.unrealized_pnl for pos in self.portfolio.values())
        realized_pnl = sum(pos.realized_pnl for pos in self.portfolio.values())
        
        positions = []
        for pos in self.portfolio.values():
            positions.append({
                "symbol": pos.symbol,
                "market": pos.market,
                "quantity": pos.total_quantity,
                "avg_price": pos.average_price,
                "current_price": pos.current_price,
                "invested": pos.total_invested,
                "value": pos.current_value,
                "pnl": pos.unrealized_pnl,
                "pnl_percent": (pos.unrealized_pnl / pos.total_invested * 100) if pos.total_invested > 0 else 0
            })
        
        return {
            "total_positions": len(self.portfolio),
            "total_invested": total_invested,
            "current_value": current_value,
            "total_pnl": unrealized_pnl + realized_pnl,
            "unrealized_pnl": unrealized_pnl,
            "realized_pnl": realized_pnl,
            "positions": sorted(positions, key=lambda x: abs(x["pnl"]), reverse=True)
        }
    
    def get_recent_trades(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Get recent trades for display"""
        recent_trades = sorted(self.trades, key=lambda x: x.timestamp, reverse=True)[:limit]
        return [trade.to_dict() for trade in recent_trades]
    
    def export_to_csv(self, output_dir: str = "exports"):
        """Export trading data to CSV files"""
        os.makedirs(output_dir, exist_ok=True)
        
        # Export trades
        if self.trades:
            trades_df = pd.DataFrame([trade.to_dict() for trade in self.trades])
            trades_file = os.path.join(output_dir, f"trades_{datetime.now().strftime('%Y%m%d')}.csv")
            trades_df.to_csv(trades_file, index=False)
            logger.info(f"Trades exported to {trades_file}")
        
        # Export portfolio
        if self.portfolio:
            portfolio_data = []
            for pos in self.portfolio.values():
                portfolio_data.append(pos.to_dict())
            
            portfolio_df = pd.DataFrame(portfolio_data)
            portfolio_file = os.path.join(output_dir, f"portfolio_{datetime.now().strftime('%Y%m%d')}.csv")
            portfolio_df.to_csv(portfolio_file, index=False)
            logger.info(f"Portfolio exported to {portfolio_file}")

# Global instance
order_tracker = OrderHistoryTracker()