"""
Performance Tracking and Analytics Module
Tracks trading performance and learning metrics
"""
import asyncio
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime, timedelta
import pandas as pd
import numpy as np
from dataclasses import dataclass, field
from loguru import logger
import json


@dataclass
class TradeRecord:
    """Individual trade record"""
    symbol: str
    region: str
    side: str  # 'buy' or 'sell'
    quantity: float
    entry_price: float
    exit_price: Optional[float] = None
    entry_time: datetime = field(default_factory=datetime.now)
    exit_time: Optional[datetime] = None
    pnl: Optional[float] = None
    commission: float = 0.0
    strategy: str = "default"
    confidence: float = 0.5
    market_conditions: Dict = field(default_factory=dict)


@dataclass
class PerformanceMetrics:
    """Performance metrics container"""
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    total_pnl: float = 0.0
    gross_profit: float = 0.0
    gross_loss: float = 0.0
    win_rate: float = 0.0
    profit_factor: float = 0.0
    sharpe_ratio: float = 0.0
    max_drawdown: float = 0.0
    avg_win: float = 0.0
    avg_loss: float = 0.0
    largest_win: float = 0.0
    largest_loss: float = 0.0
    consecutive_wins: int = 0
    consecutive_losses: int = 0
    avg_trade_duration: float = 0.0  # in hours
    updated_at: datetime = field(default_factory=datetime.now)


class PerformanceTracker:
    """Comprehensive performance tracking and analytics"""
    
    def __init__(self):
        self.trades: List[TradeRecord] = []
        self.daily_pnl: Dict[str, float] = {}
        self.monthly_metrics: Dict[str, PerformanceMetrics] = {}
        self.behavioral_patterns: Dict[str, Any] = {}
        
        # Learning analytics
        self.strategy_performance: Dict[str, PerformanceMetrics] = {}
        self.market_condition_performance: Dict[str, float] = {}
        self.time_based_performance: Dict[str, float] = {}
        
        # Real-time tracking
        self._monitoring_active = False
        self.current_equity_curve: List[Tuple[datetime, float]] = []
        self.portfolio_value_history: List[Tuple[datetime, float]] = []
        
        # Educational insights
        self.learning_insights: List[Dict[str, Any]] = []
        
    async def start(self):
        """Start performance tracking"""
        self._monitoring_active = True
        asyncio.create_task(self._performance_monitoring_loop())
        logger.info("Performance tracking started")
    
    async def stop(self):
        """Stop performance tracking"""
        self._monitoring_active = False
        logger.info("Performance tracking stopped")
    
    async def _performance_monitoring_loop(self):
        """Continuous performance monitoring"""
        while self._monitoring_active:
            try:
                await self._update_real_time_metrics()
                await self._detect_behavioral_patterns()
                await self._generate_insights()
                await asyncio.sleep(300)  # Update every 5 minutes
            except Exception as e:
                logger.error(f"Error in performance monitoring: {e}")
                await asyncio.sleep(300)
    
    def record_trade(self, trade: TradeRecord):
        """Record a completed trade"""
        try:
            # Calculate P&L if not provided
            if trade.pnl is None and trade.exit_price is not None:
                if trade.side.lower() == 'buy':
                    trade.pnl = (trade.exit_price - trade.entry_price) * trade.quantity
                else:  # sell
                    trade.pnl = (trade.entry_price - trade.exit_price) * trade.quantity
                
                # Subtract commission
                trade.pnl -= trade.commission
            
            self.trades.append(trade)
            
            # Update daily P&L
            trade_date = trade.exit_time.date() if trade.exit_time else datetime.now().date()
            date_str = trade_date.isoformat()
            
            if date_str not in self.daily_pnl:
                self.daily_pnl[date_str] = 0.0
            self.daily_pnl[date_str] += trade.pnl or 0.0
            
            logger.info(f"Trade recorded: {trade.symbol} {trade.side} - P&L: ${trade.pnl:.2f}")
            
            # Update metrics (schedule for async execution)
            asyncio.create_task(self._update_performance_metrics())
            
        except Exception as e:
            logger.error(f"Error recording trade: {e}")
    
    async def _update_performance_metrics(self):
        """Update comprehensive performance metrics"""
        try:
            if not self.trades:
                return
            
            # Calculate overall metrics
            completed_trades = [t for t in self.trades if t.pnl is not None]
            
            if not completed_trades:
                return
            
            total_trades = len(completed_trades)
            pnls = [t.pnl for t in completed_trades if t.pnl is not None]
            
            winning_trades = [t for t in completed_trades if t.pnl is not None and t.pnl > 0]
            losing_trades = [t for t in completed_trades if t.pnl is not None and t.pnl < 0]
            
            total_pnl = sum(pnls)
            gross_profit = sum([t.pnl for t in winning_trades if t.pnl is not None])
            gross_loss = abs(sum([t.pnl for t in losing_trades if t.pnl is not None]))
            
            win_rate = len(winning_trades) / total_trades if total_trades > 0 else 0
            profit_factor = gross_profit / gross_loss if gross_loss > 0 else float('inf')
            
            avg_win = gross_profit / len(winning_trades) if winning_trades else 0
            avg_loss = gross_loss / len(losing_trades) if losing_trades else 0
            
            largest_win = max([t.pnl for t in winning_trades if t.pnl is not None]) if winning_trades else 0
            largest_loss = min([t.pnl for t in losing_trades if t.pnl is not None]) if losing_trades else 0
            
            # Calculate trade durations
            durations = []
            for trade in completed_trades:
                if trade.exit_time and trade.entry_time:
                    duration = (trade.exit_time - trade.entry_time).total_seconds() / 3600
                    durations.append(duration)
            
            avg_duration = np.mean(durations) if durations else 0
            
            # Calculate Sharpe ratio (simplified)
            if len(pnls) > 1:
                returns = np.array(pnls)
                sharpe_ratio = np.mean(returns) / np.std(returns) if np.std(returns) > 0 else 0
            else:
                sharpe_ratio = 0
            
            # Calculate max drawdown
            max_drawdown = self._calculate_max_drawdown()
            
            # Calculate consecutive wins/losses
            consecutive_wins, consecutive_losses = self._calculate_consecutive_streaks()
            
            # Create metrics object
            metrics = PerformanceMetrics(
                total_trades=total_trades,
                winning_trades=len(winning_trades),
                losing_trades=len(losing_trades),
                total_pnl=total_pnl,
                gross_profit=gross_profit,
                gross_loss=gross_loss,
                win_rate=win_rate,
                profit_factor=profit_factor,
                sharpe_ratio=float(sharpe_ratio),
                max_drawdown=max_drawdown,
                avg_win=avg_win,
                avg_loss=avg_loss,
                largest_win=largest_win,
                largest_loss=largest_loss,
                consecutive_wins=consecutive_wins,
                consecutive_losses=consecutive_losses,
                avg_trade_duration=float(avg_duration),
                updated_at=datetime.now()
            )
            
            # Store current month metrics
            current_month = datetime.now().strftime("%Y-%m")
            self.monthly_metrics[current_month] = metrics
            
            # Update strategy-specific metrics
            await self._update_strategy_metrics()
            
        except Exception as e:
            logger.error(f"Error updating performance metrics: {e}")
    
    def _calculate_max_drawdown(self) -> float:
        """Calculate maximum drawdown"""
        try:
            if not self.trades:
                return 0.0
            
            # Create equity curve
            equity_values = []
            running_total = 0.0
            
            for trade in sorted(self.trades, key=lambda x: x.entry_time):
                if trade.pnl is not None:
                    running_total += trade.pnl
                    equity_values.append(running_total)
            
            if not equity_values:
                return 0.0
            
            # Calculate drawdown
            peak = equity_values[0]
            max_dd = 0.0
            
            for value in equity_values:
                if value > peak:
                    peak = value
                
                drawdown = (peak - value) / peak if peak != 0 else 0
                max_dd = max(max_dd, drawdown)
            
            return max_dd
            
        except Exception as e:
            logger.error(f"Error calculating max drawdown: {e}")
            return 0.0
    
    def _calculate_consecutive_streaks(self) -> Tuple[int, int]:
        """Calculate consecutive wins and losses"""
        try:
            if not self.trades:
                return 0, 0
            
            completed_trades = [t for t in self.trades if t.pnl is not None]
            completed_trades.sort(key=lambda x: x.entry_time)
            
            max_wins = 0
            max_losses = 0
            current_wins = 0
            current_losses = 0
            
            for trade in completed_trades:
                if trade.pnl is not None and trade.pnl > 0:
                    current_wins += 1
                    current_losses = 0
                    max_wins = max(max_wins, current_wins)
                elif trade.pnl is not None:
                    current_losses += 1
                    current_wins = 0
                    max_losses = max(max_losses, current_losses)
            
            return max_wins, max_losses
            
        except Exception as e:
            logger.error(f"Error calculating consecutive streaks: {e}")
            return 0, 0
    
    async def _update_strategy_metrics(self):
        """Update performance metrics by strategy"""
        try:
            strategies = set([t.strategy for t in self.trades if t.pnl is not None])
            
            for strategy in strategies:
                strategy_trades = [t for t in self.trades if t.strategy == strategy and t.pnl is not None]
                
                if not strategy_trades:
                    continue
                
                # Calculate strategy-specific metrics (similar to overall metrics)
                total_trades = len(strategy_trades)
                winning_trades = [t for t in strategy_trades if t.pnl is not None and t.pnl > 0]
                losing_trades = [t for t in strategy_trades if t.pnl is not None and t.pnl < 0]
                
                total_pnl = sum([t.pnl for t in strategy_trades if t.pnl is not None])
                win_rate = len(winning_trades) / total_trades if total_trades > 0 else 0
                
                self.strategy_performance[strategy] = PerformanceMetrics(
                    total_trades=total_trades,
                    winning_trades=len(winning_trades),
                    losing_trades=len(losing_trades),
                    total_pnl=total_pnl,
                    win_rate=win_rate,
                    updated_at=datetime.now()
                )
                
        except Exception as e:
            logger.error(f"Error updating strategy metrics: {e}")
    
    async def _update_real_time_metrics(self):
        """Update real-time performance metrics"""
        try:
            current_time = datetime.now()
            
            # Update equity curve
            current_pnl = sum([t.pnl for t in self.trades if t.pnl is not None])
            self.current_equity_curve.append((current_time, current_pnl))
            
            # Keep only last 1000 points
            if len(self.current_equity_curve) > 1000:
                self.current_equity_curve = self.current_equity_curve[-1000:]
                
        except Exception as e:
            logger.error(f"Error updating real-time metrics: {e}")
    
    async def _detect_behavioral_patterns(self):
        """Detect user behavioral patterns"""
        try:
            if len(self.trades) < 10:
                return
            
            # Analyze trading frequency by time of day
            hour_frequency = {}
            for trade in self.trades:
                hour = trade.entry_time.hour
                hour_frequency[hour] = hour_frequency.get(hour, 0) + 1
            
            # Find peak trading hours
            peak_hours = sorted(hour_frequency.items(), key=lambda x: x[1], reverse=True)[:3]
            
            # Analyze win/loss patterns by day of week
            dow_performance = {}
            for trade in self.trades:
                if trade.pnl is not None:
                    dow = trade.entry_time.weekday()
                    if dow not in dow_performance:
                        dow_performance[dow] = []
                    dow_performance[dow].append(trade.pnl)
            
            # Calculate average P&L by day of week
            dow_avg_pnl = {dow: np.mean(pnls) for dow, pnls in dow_performance.items()}
            
            # Detect revenge trading patterns
            revenge_trades = self._detect_revenge_trading()
            
            self.behavioral_patterns = {
                'peak_trading_hours': peak_hours,
                'dow_performance': dow_avg_pnl,
                'revenge_trading_instances': revenge_trades,
                'updated_at': datetime.now()
            }
            
        except Exception as e:
            logger.error(f"Error detecting behavioral patterns: {e}")
    
    def _detect_revenge_trading(self) -> int:
        """Detect potential revenge trading instances"""
        try:
            revenge_count = 0
            
            # Sort trades by time
            sorted_trades = sorted([t for t in self.trades if t.pnl is not None], 
                                 key=lambda x: x.entry_time)
            
            for i in range(1, len(sorted_trades)):
                current_trade = sorted_trades[i]
                previous_trade = sorted_trades[i-1]
                
                # Check if current trade was placed shortly after a loss
                time_diff = (current_trade.entry_time - previous_trade.entry_time).total_seconds() / 60
                
                if (previous_trade.pnl is not None and previous_trade.pnl < 0 and 
                    time_diff < 30 and  # Within 30 minutes
                    current_trade.quantity > previous_trade.quantity * 1.5):  # Larger position
                    revenge_count += 1
            
            return revenge_count
            
        except Exception as e:
            logger.error(f"Error detecting revenge trading: {e}")
            return 0
    
    async def _generate_insights(self):
        """Generate educational insights and recommendations"""
        try:
            insights = []
            
            # Performance insights
            if self.monthly_metrics:
                current_month = datetime.now().strftime("%Y-%m")
                if current_month in self.monthly_metrics:
                    metrics = self.monthly_metrics[current_month]
                    
                    if metrics.win_rate < 0.4:
                        insights.append({
                            'type': 'performance',
                            'severity': 'warning',
                            'message': f'Low win rate ({metrics.win_rate:.1%}). Consider reviewing entry criteria.',
                            'recommendation': 'Focus on higher probability setups and improve risk management.'
                        })
                    
                    if metrics.profit_factor < 1.2:
                        insights.append({
                            'type': 'performance',
                            'severity': 'warning',
                            'message': f'Low profit factor ({metrics.profit_factor:.2f}). Average wins not covering losses well.',
                            'recommendation': 'Consider letting winners run longer or cutting losses sooner.'
                        })
            
            # Behavioral insights
            if self.behavioral_patterns:
                revenge_trades = self.behavioral_patterns.get('revenge_trading_instances', 0)
                if revenge_trades > 0:
                    insights.append({
                        'type': 'behavioral',
                        'severity': 'caution',
                        'message': f'Detected {revenge_trades} potential revenge trading instances.',
                        'recommendation': 'Take breaks after losses to avoid emotional trading decisions.'
                    })
                
                # Day of week performance insights
                dow_perf = self.behavioral_patterns.get('dow_performance', {})
                if dow_perf:
                    best_day = max(dow_perf.items(), key=lambda x: x[1])
                    worst_day = min(dow_perf.items(), key=lambda x: x[1])
                    
                    day_names = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
                    
                    insights.append({
                        'type': 'behavioral',
                        'severity': 'info',
                        'message': f'Best trading day: {day_names[best_day[0]]} (${best_day[1]:.2f} avg)',
                        'recommendation': f'Consider focusing more activity on {day_names[best_day[0]]}s.'
                    })
            
            self.learning_insights = insights[-10:]  # Keep last 10 insights
            
        except Exception as e:
            logger.error(f"Error generating insights: {e}")
    
    def get_performance_summary(self) -> Dict[str, Any]:
        """Get comprehensive performance summary"""
        try:
            current_month = datetime.now().strftime("%Y-%m")
            current_metrics = self.monthly_metrics.get(current_month, PerformanceMetrics())
            
            return {
                'current_metrics': {
                    'total_trades': current_metrics.total_trades,
                    'win_rate': current_metrics.win_rate,
                    'total_pnl': current_metrics.total_pnl,
                    'profit_factor': current_metrics.profit_factor,
                    'sharpe_ratio': current_metrics.sharpe_ratio,
                    'max_drawdown': current_metrics.max_drawdown,
                    'avg_win': current_metrics.avg_win,
                    'avg_loss': current_metrics.avg_loss
                },
                'strategy_performance': {
                    strategy: {
                        'total_trades': metrics.total_trades,
                        'win_rate': metrics.win_rate,
                        'total_pnl': metrics.total_pnl
                    }
                    for strategy, metrics in self.strategy_performance.items()
                },
                'behavioral_patterns': self.behavioral_patterns,
                'insights': self.learning_insights,
                'daily_pnl': dict(list(self.daily_pnl.items())[-30:]),  # Last 30 days
                'equity_curve': self.current_equity_curve[-100:],  # Last 100 points
                'updated_at': datetime.now().isoformat()
            }
            
        except Exception as e:
            logger.error(f"Error getting performance summary: {e}")
            return {}
    
    async def update_metrics(self):
        """Public method to trigger metrics update"""
        await self._update_performance_metrics()
    
    def export_trades_to_csv(self, filename: Optional[str] = None) -> str:
        """Export trade history to CSV"""
        try:
            if filename is None:
                filename = f"trades_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
            
            trades_data = []
            for trade in self.trades:
                trades_data.append({
                    'symbol': trade.symbol,
                    'region': trade.region,
                    'side': trade.side,
                    'quantity': trade.quantity,
                    'entry_price': trade.entry_price,
                    'exit_price': trade.exit_price,
                    'entry_time': trade.entry_time,
                    'exit_time': trade.exit_time,
                    'pnl': trade.pnl,
                    'commission': trade.commission,
                    'strategy': trade.strategy,
                    'confidence': trade.confidence
                })
            
            df = pd.DataFrame(trades_data)
            df.to_csv(filename, index=False)
            
            logger.info(f"Trades exported to {filename}")
            return filename
            
        except Exception as e:
            logger.error(f"Error exporting trades: {e}")
            return ""