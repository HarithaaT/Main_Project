"""
Real P&L Performance Tracker
Enhanced performance tracking using actual broker P&L calculations
"""
import asyncio
from typing import Dict, List, Any, Optional
from datetime import datetime, timedelta
import pandas as pd
import numpy as np
from dataclasses import dataclass
import json
from pathlib import Path
import logging

logger = logging.getLogger(__name__)

@dataclass
class RealPerformanceMetrics:
    """Real performance metrics from broker data"""
    total_portfolio_value: float = 0.0
    total_unrealized_pnl: float = 0.0
    total_realized_pnl: float = 0.0
    total_pnl: float = 0.0
    total_pnl_percent: float = 0.0
    day_pnl: float = 0.0
    day_pnl_percent: float = 0.0
    positions_count: int = 0
    indian_pnl: float = 0.0
    us_pnl: float = 0.0
    largest_position_pnl: float = 0.0
    smallest_position_pnl: float = 0.0
    best_performer: str = ""
    worst_performer: str = ""
    last_updated: str = ""

class RealPnLTracker:
    """Enhanced performance tracker using real broker P&L data"""
    
    def __init__(self, real_position_manager=None):
        """Initialize with real position manager"""
        self.real_position_manager = real_position_manager
        
        # Historical data storage
        self.historical_data = []
        self.daily_snapshots = {}
        self.performance_cache = {}
        
        # Data persistence
        self.data_file = Path("data/real_pnl_history.json")
        self.data_file.parent.mkdir(exist_ok=True)
        
        # Load historical data
        self._load_historical_data()
    
    async def capture_current_snapshot(self) -> Dict[str, Any]:
        """Capture current portfolio snapshot with real P&L data"""
        try:
            if not self.real_position_manager:
                logger.warning("Real position manager not available")
                return {}
            
            # Get real P&L data from position manager
            pnl_data = await self.real_position_manager.get_real_pnl_data()
            portfolio_summary = self.real_position_manager.get_portfolio_summary()
            
            if 'error' in pnl_data:
                logger.error(f"Error getting P&L data: {pnl_data['error']}")
                return {}
            
            # Create snapshot
            snapshot = {
                'timestamp': datetime.now().isoformat(),
                'date': datetime.now().strftime('%Y-%m-%d'),
                'portfolio_value': portfolio_summary.total_value if portfolio_summary else 0.0,
                'total_unrealized_pnl': pnl_data.get('total_unrealized_pnl', 0.0),
                'total_realized_pnl': pnl_data.get('total_realized_pnl', 0.0),
                'total_pnl': pnl_data.get('total_pnl', 0.0),
                'indian_pnl': pnl_data.get('indian_pnl', 0.0),
                'us_pnl': pnl_data.get('us_pnl', 0.0),
                'positions_count': len(pnl_data.get('position_breakdown', [])),
                'position_breakdown': pnl_data.get('position_breakdown', [])
            }
            
            # Store in historical data
            self.historical_data.append(snapshot)
            
            # Update daily snapshot (keep latest for each day)
            today = snapshot['date']
            self.daily_snapshots[today] = snapshot
            
            # Clean old data (keep last 365 days)
            self._clean_old_data()
            
            # Save to file
            self._save_historical_data()
            
            logger.info(f"📊 Captured P&L snapshot: Total P&L ₹{snapshot['total_pnl']:,.2f}")
            return snapshot
            
        except Exception as e:
            logger.error(f"Error capturing snapshot: {e}")
            return {}
    
    async def get_real_performance_metrics(self) -> RealPerformanceMetrics:
        """Get current performance metrics using real broker data"""
        try:
            # Capture current snapshot
            current_snapshot = await self.capture_current_snapshot()
            if not current_snapshot:
                return RealPerformanceMetrics()
            
            # Calculate day P&L (compare with yesterday)
            yesterday = (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d')
            yesterday_snapshot = self.daily_snapshots.get(yesterday, {})
            
            day_pnl = 0.0
            day_pnl_percent = 0.0
            if yesterday_snapshot:
                day_pnl = current_snapshot['total_pnl'] - yesterday_snapshot.get('total_pnl', 0.0)
                if yesterday_snapshot.get('portfolio_value', 0) > 0:
                    day_pnl_percent = (day_pnl / yesterday_snapshot['portfolio_value']) * 100
            
            # Find best and worst performers
            position_breakdown = current_snapshot.get('position_breakdown', [])
            best_performer = ""
            worst_performer = ""
            largest_pnl = float('-inf')
            smallest_pnl = float('inf')
            
            for pos in position_breakdown:
                pnl = pos.get('unrealized_pnl', 0)
                if pnl > largest_pnl:
                    largest_pnl = pnl
                    best_performer = f"{pos.get('symbol', 'Unknown')} ({pos.get('region', '')})"
                if pnl < smallest_pnl:
                    smallest_pnl = pnl
                    worst_performer = f"{pos.get('symbol', 'Unknown')} ({pos.get('region', '')})"
            
            # Calculate total P&L percent
            portfolio_value = current_snapshot.get('portfolio_value', 0)
            total_pnl = current_snapshot.get('total_pnl', 0)
            total_cost_basis = portfolio_value - total_pnl if portfolio_value > 0 else 0
            total_pnl_percent = (total_pnl / total_cost_basis * 100) if total_cost_basis > 0 else 0
            
            return RealPerformanceMetrics(
                total_portfolio_value=portfolio_value,
                total_unrealized_pnl=current_snapshot.get('total_unrealized_pnl', 0.0),
                total_realized_pnl=current_snapshot.get('total_realized_pnl', 0.0),
                total_pnl=total_pnl,
                total_pnl_percent=total_pnl_percent,
                day_pnl=day_pnl,
                day_pnl_percent=day_pnl_percent,
                positions_count=current_snapshot.get('positions_count', 0),
                indian_pnl=current_snapshot.get('indian_pnl', 0.0),
                us_pnl=current_snapshot.get('us_pnl', 0.0),
                largest_position_pnl=largest_pnl if largest_pnl != float('-inf') else 0.0,
                smallest_position_pnl=smallest_pnl if smallest_pnl != float('inf') else 0.0,
                best_performer=best_performer,
                worst_performer=worst_performer,
                last_updated=current_snapshot.get('timestamp', '')
            )
            
        except Exception as e:
            logger.error(f"Error getting real performance metrics: {e}")
            return RealPerformanceMetrics()
    
    def get_equity_curve_data(self, days: int = 30) -> List[Dict[str, Any]]:
        """Get equity curve data for charts"""
        try:
            # Get last N days of daily snapshots
            sorted_dates = sorted(self.daily_snapshots.keys())
            recent_dates = sorted_dates[-days:] if len(sorted_dates) >= days else sorted_dates
            
            equity_curve = []
            for date in recent_dates:
                snapshot = self.daily_snapshots[date]
                equity_curve.append({
                    'date': date,
                    'portfolio_value': snapshot.get('portfolio_value', 0.0),
                    'total_pnl': snapshot.get('total_pnl', 0.0),
                    'unrealized_pnl': snapshot.get('total_unrealized_pnl', 0.0),
                    'realized_pnl': snapshot.get('total_realized_pnl', 0.0)
                })
            
            return equity_curve
            
        except Exception as e:
            logger.error(f"Error getting equity curve data: {e}")
            return []
    
    def get_pnl_breakdown_by_region(self) -> Dict[str, Any]:
        """Get P&L breakdown by region (Indian vs US)"""
        try:
            if not self.daily_snapshots:
                return {}
            
            latest_date = max(self.daily_snapshots.keys())
            latest_snapshot = self.daily_snapshots[latest_date]
            
            return {
                'indian_pnl': latest_snapshot.get('indian_pnl', 0.0),
                'us_pnl': latest_snapshot.get('us_pnl', 0.0),
                'total_pnl': latest_snapshot.get('total_pnl', 0.0),
                'indian_percentage': (latest_snapshot.get('indian_pnl', 0.0) / latest_snapshot.get('total_pnl', 1)) * 100 if latest_snapshot.get('total_pnl', 0) != 0 else 0,
                'us_percentage': (latest_snapshot.get('us_pnl', 0.0) / latest_snapshot.get('total_pnl', 1)) * 100 if latest_snapshot.get('total_pnl', 0) != 0 else 0,
                'last_updated': latest_snapshot.get('timestamp', '')
            }
            
        except Exception as e:
            logger.error(f"Error getting P&L breakdown: {e}")
            return {}
    
    def get_position_performance_ranking(self) -> List[Dict[str, Any]]:
        """Get positions ranked by performance"""
        try:
            if not self.daily_snapshots:
                return []
            
            latest_date = max(self.daily_snapshots.keys())
            latest_snapshot = self.daily_snapshots[latest_date]
            position_breakdown = latest_snapshot.get('position_breakdown', [])
            
            # Sort positions by unrealized P&L
            ranked_positions = sorted(
                position_breakdown,
                key=lambda x: x.get('unrealized_pnl', 0),
                reverse=True
            )
            
            return ranked_positions
            
        except Exception as e:
            logger.error(f"Error getting position ranking: {e}")
            return []
    
    def get_performance_summary(self) -> Dict[str, Any]:
        """Get comprehensive performance summary with real data"""
        try:
            # Use asyncio to get current metrics
            import asyncio
            try:
                loop = asyncio.get_event_loop()
                metrics = loop.run_until_complete(self.get_real_performance_metrics())
            except RuntimeError:
                # Create new event loop if none exists
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                metrics = loop.run_until_complete(self.get_real_performance_metrics())
            
            equity_curve = self.get_equity_curve_data(30)
            pnl_breakdown = self.get_pnl_breakdown_by_region()
            position_ranking = self.get_position_performance_ranking()
            
            return {
                'current_metrics': {
                    'total_trades': len(self.historical_data),
                    'win_rate': self._calculate_win_rate(),
                    'total_pnl': metrics.total_pnl,
                    'profit_factor': metrics.total_pnl_percent / 100 if metrics.total_pnl_percent != 0 else 0,
                    'portfolio_value': metrics.total_portfolio_value,
                    'day_pnl': metrics.day_pnl,
                    'positions_count': metrics.positions_count
                },
                'equity_history': equity_curve,
                'daily_pnl': {snapshot['date']: snapshot.get('total_pnl', 0) for snapshot in equity_curve},
                'pnl_breakdown': pnl_breakdown,
                'position_ranking': position_ranking,
                'best_performer': metrics.best_performer,
                'worst_performer': metrics.worst_performer,
                'last_updated': metrics.last_updated
            }
            
        except Exception as e:
            logger.error(f"Error getting performance summary: {e}")
            return {
                'current_metrics': {'total_trades': 0, 'win_rate': 0, 'total_pnl': 0, 'profit_factor': 0},
                'equity_history': [],
                'daily_pnl': {},
                'error': str(e)
            }
    
    def _calculate_win_rate(self) -> float:
        """Calculate win rate from historical data"""
        try:
            if len(self.historical_data) < 2:
                return 0.0
            
            winning_days = 0
            total_days = 0
            
            for i in range(1, len(self.historical_data)):
                current_pnl = self.historical_data[i].get('total_pnl', 0)
                previous_pnl = self.historical_data[i-1].get('total_pnl', 0)
                
                if current_pnl > previous_pnl:
                    winning_days += 1
                total_days += 1
            
            return (winning_days / total_days * 100) if total_days > 0 else 0.0
            
        except Exception as e:
            logger.error(f"Error calculating win rate: {e}")
            return 0.0
    
    def _clean_old_data(self):
        """Remove data older than 365 days"""
        try:
            cutoff_date = datetime.now() - timedelta(days=365)
            cutoff_str = cutoff_date.strftime('%Y-%m-%d')
            
            # Clean daily snapshots
            old_dates = [date for date in self.daily_snapshots.keys() if date < cutoff_str]
            for date in old_dates:
                del self.daily_snapshots[date]
            
            # Clean historical data
            self.historical_data = [
                snapshot for snapshot in self.historical_data
                if snapshot.get('date', '') >= cutoff_str
            ]
            
        except Exception as e:
            logger.error(f"Error cleaning old data: {e}")
    
    def _save_historical_data(self):
        """Save historical data to file"""
        try:
            data = {
                'historical_data': self.historical_data,
                'daily_snapshots': self.daily_snapshots,
                'last_updated': datetime.now().isoformat()
            }
            
            with open(self.data_file, 'w') as f:
                json.dump(data, f, indent=2, default=str)
                
        except Exception as e:
            logger.error(f"Error saving historical data: {e}")
    
    def _load_historical_data(self):
        """Load historical data from file"""
        try:
            if self.data_file.exists():
                with open(self.data_file, 'r') as f:
                    data = json.load(f)
                
                self.historical_data = data.get('historical_data', [])
                self.daily_snapshots = data.get('daily_snapshots', {})
                
                logger.info(f"📁 Loaded {len(self.historical_data)} historical P&L records")
                
        except Exception as e:
            logger.error(f"Error loading historical data: {e}")

# Global instance
real_pnl_tracker = None

def get_real_pnl_tracker(real_position_manager=None) -> RealPnLTracker:
    """Get or create the global real P&L tracker"""
    global real_pnl_tracker
    if real_pnl_tracker is None:
        real_pnl_tracker = RealPnLTracker(real_position_manager)
    return real_pnl_tracker

if __name__ == "__main__":
    # Test the real P&L tracker
    async def test_real_pnl_tracker():
        tracker = RealPnLTracker()
        
        # Test snapshot capture
        snapshot = await tracker.capture_current_snapshot()
        print("Snapshot:", snapshot)
        
        # Test performance metrics
        metrics = await tracker.get_real_performance_metrics()
        print("Metrics:", metrics)
        
        # Test performance summary
        summary = tracker.get_performance_summary()
        print("Summary:", summary)
    
    # Run test
    asyncio.run(test_real_pnl_tracker())