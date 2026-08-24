"""
Risk Management System
Implements comprehensive risk controls and position sizing
"""
import asyncio
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
import pandas as pd
import numpy as np
from loguru import logger

try:
    from ..core.config import get_config
    from ..core.orchestrator import MarketRegion
except ImportError:
    import sys
    import os
    sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from core.config import get_config
    from core.orchestrator import MarketRegion


class RiskLevel(Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class RiskLimits:
    """Risk limit configuration"""
    max_capital_allocation: float = 0.05  # 5% of total capital
    daily_loss_limit: float = 0.01  # 1% of allocated capital
    position_risk_limit: float = 0.005  # 0.5% risk per trade
    max_correlation_exposure: float = 0.15  # 15% in correlated positions
    max_single_position: float = 0.02  # 2% in single position
    max_sector_exposure: float = 0.20  # 20% in single sector
    volatility_multiplier: float = 2.0  # Stop loss multiplier based on volatility


@dataclass
class Position:
    """Position data structure"""
    symbol: str
    region: MarketRegion
    quantity: float
    entry_price: float
    current_price: float
    unrealized_pnl: float
    realized_pnl: float = 0.0
    entry_time: datetime = field(default_factory=datetime.now)
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    risk_amount: float = 0.0
    sector: Optional[str] = None


class RiskManager:
    """Comprehensive risk management system"""
    
    def __init__(self):
        self.config = get_config()
        self.limits = RiskLimits()
        self.positions: Dict[str, Position] = {}
        self.closed_positions: List[Position] = []
        self.daily_pnl = 0.0
        self.daily_trades = 0
        self.portfolio_value = 100000.0  # Default portfolio value
        self.risk_metrics = {}
        
        # Load risk limits from config
        self._load_risk_limits()
        
        # Historical volatility cache
        self.volatility_cache: Dict[str, float] = {}
        
        # Correlation matrix cache
        self.correlation_matrix: Optional[pd.DataFrame] = None
        
        # Risk monitoring
        self._monitoring_active = False
    
    def _load_risk_limits(self):
        """Load risk limits from configuration"""
        self.limits.max_capital_allocation = self.config.max_capital_allocation
        self.limits.daily_loss_limit = self.config.daily_loss_limit
        self.limits.position_risk_limit = self.config.position_risk_limit
    
    async def start_monitoring(self):
        """Start risk monitoring"""
        self._monitoring_active = True
        asyncio.create_task(self._risk_monitoring_loop())
        logger.info("Risk monitoring started")
    
    async def stop_monitoring(self):
        """Stop risk monitoring"""
        self._monitoring_active = False
        logger.info("Risk monitoring stopped")
    
    async def _risk_monitoring_loop(self):
        """Continuous risk monitoring loop"""
        while self._monitoring_active:
            try:
                await self._check_risk_limits()
                await self._update_stop_losses()
                await self._calculate_risk_metrics()
                await asyncio.sleep(30)  # Check every 30 seconds
            except Exception as e:
                logger.error(f"Error in risk monitoring: {e}")
                await asyncio.sleep(30)
    
    def calculate_position_size(
        self,
        symbol: str,
        entry_price: float,
        stop_loss: float,
        region: MarketRegion,
        volatility: Optional[float] = None
    ) -> Tuple[float, float]:
        """
        Calculate optimal position size based on risk parameters
        Returns: (quantity, risk_amount)
        """
        try:
            # Get available capital
            available_capital = self.portfolio_value * self.limits.max_capital_allocation
            
            # Calculate risk per share
            risk_per_share = abs(entry_price - stop_loss)
            
            # Adjust for volatility if provided
            if volatility:
                volatility_adjustment = min(2.0, max(0.5, volatility / 0.02))
                risk_per_share *= volatility_adjustment
            
            # Calculate maximum risk amount
            max_risk = available_capital * self.limits.position_risk_limit
            
            # Calculate position size
            if risk_per_share > 0:
                quantity = max_risk / risk_per_share
            else:
                quantity = 0
            
            # Apply maximum position limit
            max_position_value = self.portfolio_value * self.limits.max_single_position
            max_quantity_by_value = max_position_value / entry_price
            
            quantity = min(quantity, max_quantity_by_value)
            
            # Calculate actual risk amount
            risk_amount = quantity * risk_per_share
            
            logger.info(f"Position sizing for {symbol}: Qty={quantity:.2f}, Risk=${risk_amount:.2f}")
            
            return quantity, risk_amount
            
        except Exception as e:
            logger.error(f"Error calculating position size for {symbol}: {e}")
            return 0.0, 0.0
    
    async def validate_order(
        self,
        symbol: str,
        quantity: float,
        side: str,
        price: float,
        region: MarketRegion
    ) -> Tuple[bool, str]:
        """
        Validate order against risk limits
        Returns: (is_valid, reason)
        """
        try:
            # Check if trading is halted due to daily loss limit
            if self.daily_pnl <= -abs(self.portfolio_value * self.limits.daily_loss_limit):
                return False, "Daily loss limit exceeded"
            
            # Calculate position value
            position_value = quantity * price
            
            # Check single position limit
            if position_value > self.portfolio_value * self.limits.max_single_position:
                return False, f"Position value exceeds single position limit"
            
            # Check capital allocation limit
            total_exposure = sum(pos.quantity * pos.current_price for pos in self.positions.values())
            new_exposure = total_exposure + position_value
            
            if new_exposure > self.portfolio_value * self.limits.max_capital_allocation:
                return False, "Total exposure exceeds capital allocation limit"
            
            # Check correlation limits
            if not await self._check_correlation_limits(symbol, position_value, region):
                return False, "Correlation exposure limit exceeded"
            
            # Check sector concentration
            if not await self._check_sector_limits(symbol, position_value):
                return False, "Sector concentration limit exceeded"
            
            return True, "Order validated"
            
        except Exception as e:
            logger.error(f"Error validating order: {e}")
            return False, f"Validation error: {e}"
    
    async def _check_correlation_limits(self, symbol: str, position_value: float, region: MarketRegion) -> bool:
        """Check correlation exposure limits"""
        try:
            if self.correlation_matrix is None:
                return True  # Skip if no correlation data
            
            # Calculate correlation exposure
            correlation_exposure = 0.0
            
            for pos_symbol, position in self.positions.items():
                if pos_symbol in self.correlation_matrix.index and symbol in self.correlation_matrix.columns:
                    correlation_value = self.correlation_matrix.loc[pos_symbol, symbol]
                    # Handle different pandas data types safely
                    try:
                        if pd.isna(correlation_value):
                            continue
                        correlation = abs(float(str(correlation_value)))
                        if correlation > 0.7:  # High correlation threshold
                            correlation_exposure += position.quantity * position.current_price
                    except (ValueError, TypeError):
                        # Skip if correlation value is not numeric
                        continue
            
            total_correlated_exposure = correlation_exposure + position_value
            max_correlated_exposure = self.portfolio_value * self.limits.max_correlation_exposure
            
            return total_correlated_exposure <= max_correlated_exposure
            
        except Exception as e:
            logger.error(f"Error checking correlation limits: {e}")
            return True  # Allow trade if check fails
    
    async def _check_sector_limits(self, symbol: str, position_value: float) -> bool:
        """Check sector concentration limits"""
        try:
            # Get sector for symbol (placeholder implementation)
            sector = await self._get_symbol_sector(symbol)
            if not sector:
                return True
            
            # Calculate current sector exposure
            sector_exposure = sum(
                pos.quantity * pos.current_price 
                for pos in self.positions.values() 
                if pos.sector == sector
            )
            
            total_sector_exposure = sector_exposure + position_value
            max_sector_exposure = self.portfolio_value * self.limits.max_sector_exposure
            
            return total_sector_exposure <= max_sector_exposure
            
        except Exception as e:
            logger.error(f"Error checking sector limits: {e}")
            return True  # Allow trade if check fails
    
    async def _get_symbol_sector(self, symbol: str) -> Optional[str]:
        """Get sector classification for symbol"""
        # Placeholder implementation
        # In real implementation, this would query a financial data provider
        sector_mapping = {
            'AAPL': 'Technology',
            'MSFT': 'Technology',
            'GOOGL': 'Technology',
            'TSLA': 'Automotive',
            'JPM': 'Financial',
            'TCS': 'Technology',
            'RELIANCE': 'Energy',
            'INFY': 'Technology'
        }
        return sector_mapping.get(symbol.upper())
    
    def add_position(self, position: Position):
        """Add a new position"""
        self.positions[position.symbol] = position
        logger.info(f"Position added: {position.symbol}")
    
    def update_position_price(self, symbol: str, current_price: float):
        """Update position with current price"""
        if symbol in self.positions:
            position = self.positions[symbol]
            old_price = position.current_price
            position.current_price = current_price
            position.unrealized_pnl = (current_price - position.entry_price) * position.quantity
            
            if old_price != current_price:
                logger.debug(f"Position updated: {symbol} @ {current_price}")
    
    def close_position(self, symbol: str, exit_price: float) -> Optional[Position]:
        """Close a position and calculate realized P&L"""
        if symbol in self.positions:
            position = self.positions[symbol]
            position.current_price = exit_price
            position.realized_pnl = (exit_price - position.entry_price) * position.quantity
            self.daily_pnl += position.realized_pnl
            
            # Remove from active positions
            closed_position = self.positions.pop(symbol)
            self.closed_positions.append(closed_position)
            
            logger.info(f"Position closed: {symbol}, P&L: ${position.realized_pnl:.2f}")
            return closed_position
        
        return None

    def drain_closed_positions(self) -> List[Position]:
        """Return and clear recently closed positions for downstream reconciliation."""
        drained = list(self.closed_positions)
        self.closed_positions.clear()
        return drained
    
    async def _check_risk_limits(self):
        """Check all risk limits and take action if needed"""
        try:
            # Check daily loss limit
            if self.daily_pnl <= -abs(self.portfolio_value * self.limits.daily_loss_limit):
                await self._handle_daily_loss_limit_breach()
            
            # Check individual position stop losses
            for symbol, position in list(self.positions.items()):
                if position.stop_loss and position.current_price <= position.stop_loss:
                    await self._trigger_stop_loss(symbol)
                
                # Check for excessive unrealized loss
                if position.unrealized_pnl <= -position.risk_amount * 1.5:
                    logger.warning(f"Position {symbol} exceeding risk limit")
            
        except Exception as e:
            logger.error(f"Error checking risk limits: {e}")
    
    async def _handle_daily_loss_limit_breach(self):
        """Handle daily loss limit breach"""
        logger.critical("Daily loss limit breached - halting all trading")
        
        # Close all positions (emergency mode)
        for symbol in list(self.positions.keys()):
            await self._emergency_close_position(symbol)
    
    async def _trigger_stop_loss(self, symbol: str):
        """Trigger stop loss for a position"""
        if symbol in self.positions:
            position = self.positions[symbol]
            logger.warning(f"Stop loss triggered for {symbol} at {position.current_price}")
            
            # In real implementation, this would place a market order
            # For now, we'll just close the position
            self.close_position(symbol, position.current_price)
    
    async def _emergency_close_position(self, symbol: str):
        """Emergency position closure"""
        if symbol in self.positions:
            position = self.positions[symbol]
            logger.critical(f"Emergency closure of {symbol}")
            
            # Close at current market price
            self.close_position(symbol, position.current_price)
    
    async def _update_stop_losses(self):
        """Update trailing stop losses"""
        for symbol, position in self.positions.items():
            try:
                # Implement trailing stop logic
                if position.quantity > 0:  # Long position
                    new_stop = position.current_price * 0.95  # 5% trailing stop
                    if position.stop_loss is None or new_stop > position.stop_loss:
                        position.stop_loss = new_stop
                
                elif position.quantity < 0:  # Short position
                    new_stop = position.current_price * 1.05  # 5% trailing stop
                    if position.stop_loss is None or new_stop < position.stop_loss:
                        position.stop_loss = new_stop
                        
            except Exception as e:
                logger.error(f"Error updating stop loss for {symbol}: {e}")
    
    async def _calculate_risk_metrics(self):
        """Calculate portfolio risk metrics"""
        try:
            if not self.positions:
                return
            
            # Calculate total exposure
            total_exposure = sum(pos.quantity * pos.current_price for pos in self.positions.values())
            
            # Calculate total unrealized P&L
            total_unrealized = sum(pos.unrealized_pnl for pos in self.positions.values())
            
            # Calculate portfolio beta (simplified)
            portfolio_beta = 1.0  # Placeholder
            
            # Calculate Value at Risk (simplified)
            var_95 = total_exposure * 0.05  # 5% VaR
            
            self.risk_metrics = {
                'total_exposure': total_exposure,
                'total_unrealized_pnl': total_unrealized,
                'daily_pnl': self.daily_pnl,
                'position_count': len(self.positions),
                'portfolio_beta': portfolio_beta,
                'var_95': var_95,
                'capital_utilization': total_exposure / self.portfolio_value,
                'updated_at': datetime.now()
            }
            
        except Exception as e:
            logger.error(f"Error calculating risk metrics: {e}")
    
    def get_risk_summary(self) -> Dict:
        """Get current risk summary"""
        return {
            'risk_limits': {
                'max_capital_allocation': self.limits.max_capital_allocation,
                'daily_loss_limit': self.limits.daily_loss_limit,
                'position_risk_limit': self.limits.position_risk_limit
            },
            'current_status': {
                'daily_pnl': self.daily_pnl,
                'position_count': len(self.positions),
                'total_exposure': sum(pos.quantity * pos.current_price for pos in self.positions.values()),
                'portfolio_value': self.portfolio_value
            },
            'risk_metrics': self.risk_metrics,
            'positions': [
                {
                    'symbol': pos.symbol,
                    'quantity': pos.quantity,
                    'unrealized_pnl': pos.unrealized_pnl,
                    'risk_amount': pos.risk_amount
                }
                for pos in self.positions.values()
            ]
        }
    
    def update_portfolio_value(self, new_value: float):
        """Update portfolio value for risk calculations"""
        self.portfolio_value = new_value
        logger.info(f"Portfolio value updated: ${new_value:,.2f}")
    
    def reset_daily_metrics(self):
        """Reset daily metrics (call at start of each trading day)"""
        self.daily_pnl = 0.0
        self.daily_trades = 0
        logger.info("Daily risk metrics reset")