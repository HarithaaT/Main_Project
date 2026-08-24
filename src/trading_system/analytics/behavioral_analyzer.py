"""
Behavioral Learning & Pattern Recognition
Learns from trading patterns and provides educational insights
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, timedelta
from loguru import logger
import json
from collections import defaultdict, Counter


class BehavioralAnalyzer:
    """
    Analyze trading behavior patterns and provide insights
    
    Features:
    1. Pattern Recognition - Identify recurring trading patterns
    2. Bias Detection - Spot emotional trading behaviors
    3. Performance Attribution - What drives success/failure
    4. Educational Feedback - Real-time learning suggestions
    """
    
    # Common trading biases
    KNOWN_BIASES = {
        'loss_aversion': {
            'pattern': 'Holding losing trades too long',
            'signal': 'avg_loss_duration > avg_win_duration * 2'
        },
        'overtrading': {
            'pattern': 'Too many trades in short period',
            'signal': 'trades_per_day > 5'
        },
        'revenge_trading': {
            'pattern': 'Trading immediately after loss',
            'signal': 'trade_within_30min_of_loss'
        },
        'confirmation_bias': {
            'pattern': 'Only taking trades in one direction',
            'signal': 'buy_sell_ratio > 3 or < 0.33'
        },
        'fomo': {
            'pattern': 'Chasing momentum without analysis',
            'signal': 'trades_after_big_moves > 50%'
        }
    }
    
    def __init__(self, history_file: str = 'data/behavior_history.json'):
        """
        Initialize behavioral analyzer
        
        Args:
            history_file: Path to store behavior history
        """
        self.history_file = history_file
        self.trade_history = []
        self.pattern_cache = defaultdict(list)
        self.detected_biases = set()
        
        # Load existing history
        self._load_history()
        
        logger.info("🧠 Behavioral Analyzer initialized")
        logger.info(f"   📊 Loaded {len(self.trade_history)} historical trades")
    
    def _load_history(self):
        """Load trading history from file"""
        try:
            with open(self.history_file, 'r') as f:
                data = json.load(f)
                self.trade_history = data.get('trades', [])
                self.detected_biases = set(data.get('biases', []))
        except FileNotFoundError:
            logger.info("No existing behavior history found - starting fresh")
        except Exception as e:
            logger.warning(f"Error loading behavior history: {e}")
    
    def _save_history(self):
        """Save trading history to file"""
        try:
            data = {
                'trades': self.trade_history,
                'biases': list(self.detected_biases),
                'last_updated': datetime.now().isoformat()
            }
            with open(self.history_file, 'w') as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            logger.error(f"Error saving behavior history: {e}")
    
    def record_trade(
        self,
        symbol: str,
        action: str,
        quantity: int,
        entry_price: float,
        exit_price: Optional[float] = None,
        reason: str = '',
        confidence: float = 0.0,
        signals: Dict[str, Any] = None
    ):
        """
        Record a trade for behavioral analysis
        
        Args:
            symbol: Stock symbol
            action: BUY or SELL
            quantity: Number of shares
            entry_price: Entry price
            exit_price: Exit price (if trade is closed)
            reason: Reason for trade
            confidence: Confidence level (0-1)
            signals: Technical/sentiment signals that triggered trade
        """
        trade = {
            'id': len(self.trade_history) + 1,
            'timestamp': datetime.now().isoformat(),
            'symbol': symbol,
            'action': action,
            'quantity': quantity,
            'entry_price': entry_price,
            'exit_price': exit_price,
            'reason': reason,
            'confidence': confidence,
            'signals': signals or {},
            'status': 'CLOSED' if exit_price else 'OPEN',
            'pnl_pct': ((exit_price - entry_price) / entry_price * 100) if exit_price else 0
        }
        
        self.trade_history.append(trade)
        self._save_history()
        
        logger.debug(f"📝 Recorded trade: {symbol} {action} @ ${entry_price:.2f}")
    
    def detect_patterns(self, lookback_trades: int = 50) -> Dict[str, Any]:
        """
        Detect recurring trading patterns
        
        Args:
            lookback_trades: Number of recent trades to analyze
            
        Returns:
            Dictionary of detected patterns
        """
        if len(self.trade_history) < 10:
            return {'message': 'Insufficient trade history (need 10+ trades)'}
        
        recent_trades = self.trade_history[-lookback_trades:]
        
        patterns = {
            'total_trades': len(recent_trades),
            'winning_trades': sum(1 for t in recent_trades if t.get('pnl_pct', 0) > 0),
            'losing_trades': sum(1 for t in recent_trades if t.get('pnl_pct', 0) < 0),
            'win_rate': 0,
            'avg_win': 0,
            'avg_loss': 0,
            'profit_factor': 0,
            'favorite_symbols': [],
            'time_patterns': {},
            'confidence_correlation': 0
        }
        
        # Calculate win rate
        closed_trades = [t for t in recent_trades if t['status'] == 'CLOSED']
        if closed_trades:
            winning = [t for t in closed_trades if t['pnl_pct'] > 0]
            losing = [t for t in closed_trades if t['pnl_pct'] < 0]
            
            patterns['win_rate'] = len(winning) / len(closed_trades) * 100
            patterns['avg_win'] = np.mean([t['pnl_pct'] for t in winning]) if winning else 0
            patterns['avg_loss'] = np.mean([t['pnl_pct'] for t in losing]) if losing else 0
            
            # Profit factor
            total_wins = sum(t['pnl_pct'] for t in winning)
            total_losses = abs(sum(t['pnl_pct'] for t in losing))
            patterns['profit_factor'] = total_wins / total_losses if total_losses > 0 else 0
        
        # Favorite symbols
        symbol_counts = Counter([t['symbol'] for t in recent_trades])
        patterns['favorite_symbols'] = [
            {'symbol': sym, 'count': count} 
            for sym, count in symbol_counts.most_common(5)
        ]
        
        # Time patterns (hour of day)
        try:
            hours = [datetime.fromisoformat(t['timestamp']).hour for t in recent_trades]
            hour_counts = Counter(hours)
            patterns['time_patterns'] = {
                'most_active_hour': hour_counts.most_common(1)[0][0],
                'trades_by_hour': dict(hour_counts)
            }
        except:
            pass
        
        # Confidence correlation with success
        try:
            confidences = [t['confidence'] for t in closed_trades if t.get('confidence')]
            outcomes = [1 if t['pnl_pct'] > 0 else 0 for t in closed_trades if t.get('confidence')]
            if confidences and outcomes:
                patterns['confidence_correlation'] = np.corrcoef(confidences, outcomes)[0, 1]
        except:
            pass
        
        return patterns
    
    def detect_biases(self) -> List[Dict[str, Any]]:
        """
        Detect psychological trading biases
        
        Returns:
            List of detected biases with severity
        """
        if len(self.trade_history) < 20:
            return [{'message': 'Need 20+ trades to detect biases reliably'}]
        
        detected = []
        recent_trades = self.trade_history[-100:]  # Last 100 trades
        
        # 1. Loss Aversion (holding losers too long)
        closed_trades = [t for t in recent_trades if t['status'] == 'CLOSED']
        if closed_trades:
            winners = [t for t in closed_trades if t['pnl_pct'] > 0]
            losers = [t for t in closed_trades if t['pnl_pct'] < 0]
            
            if len(losers) > 5 and abs(np.mean([t['pnl_pct'] for t in losers])) > np.mean([t['pnl_pct'] for t in winners]) * 1.5:
                detected.append({
                    'bias': 'loss_aversion',
                    'severity': 'HIGH',
                    'description': 'You are holding losing trades longer than winners',
                    'impact': 'Reduces overall profitability',
                    'suggestion': 'Set strict stop-losses and honor them'
                })
                self.detected_biases.add('loss_aversion')
        
        # 2. Overtrading
        daily_trade_counts = defaultdict(int)
        for trade in recent_trades:
            date = datetime.fromisoformat(trade['timestamp']).date()
            daily_trade_counts[date] += 1
        
        avg_trades_per_day = np.mean(list(daily_trade_counts.values()))
        if avg_trades_per_day > 5:
            detected.append({
                'bias': 'overtrading',
                'severity': 'MEDIUM',
                'description': f'Average {avg_trades_per_day:.1f} trades per day',
                'impact': 'Increases transaction costs and stress',
                'suggestion': 'Focus on quality over quantity - wait for high-confidence setups'
            })
            self.detected_biases.add('overtrading')
        
        # 3. Confirmation Bias (only trading one direction)
        buy_count = sum(1 for t in recent_trades if t['action'] == 'BUY')
        sell_count = sum(1 for t in recent_trades if t['action'] == 'SELL')
        
        if buy_count > 0 and sell_count > 0:
            ratio = buy_count / sell_count if sell_count > 0 else float('inf')
            if ratio > 3 or ratio < 0.33:
                detected.append({
                    'bias': 'confirmation_bias',
                    'severity': 'MEDIUM',
                    'description': f'Strong directional bias (Buy:Sell = {ratio:.1f}:1)',
                    'impact': 'Missing opportunities in opposite direction',
                    'suggestion': 'Consider both long and short opportunities objectively'
                })
                self.detected_biases.add('confirmation_bias')
        
        # 4. FOMO (Fear of Missing Out)
        # Detect trades taken after big price moves
        # This would require price history correlation
        
        return detected
    
    def get_educational_insights(self) -> List[Dict[str, str]]:
        """
        Generate educational insights based on trading patterns
        
        Returns:
            List of educational tips and insights
        """
        insights = []
        
        patterns = self.detect_patterns()
        
        # Win rate insights
        win_rate = patterns.get('win_rate', 0)
        if win_rate < 40:
            insights.append({
                'category': 'Performance',
                'level': 'BEGINNER',
                'insight': f'Your win rate is {win_rate:.1f}%. Focus on improving your entry timing.',
                'action': 'Wait for stronger technical confirmation before entering trades'
            })
        elif win_rate > 60:
            insights.append({
                'category': 'Performance',
                'level': 'ADVANCED',
                'insight': f'Excellent win rate of {win_rate:.1f}%! You are selecting good trades.',
                'action': 'Consider increasing position sizes on high-confidence setups'
            })
        
        # Profit factor insights
        profit_factor = patterns.get('profit_factor', 0)
        if 0 < profit_factor < 1.5:
            insights.append({
                'category': 'Risk Management',
                'level': 'INTERMEDIATE',
                'insight': f'Profit factor of {profit_factor:.2f} means average wins are too small.',
                'action': 'Let your winners run longer - consider trailing stops'
            })
        
        # Confidence correlation
        conf_corr = patterns.get('confidence_correlation', 0)
        if conf_corr > 0.5:
            insights.append({
                'category': 'Decision Making',
                'level': 'ADVANCED',
                'insight': f'Strong correlation ({conf_corr:.2f}) between confidence and success!',
                'action': 'Trust your analysis - trade larger on high-confidence setups'
            })
        elif conf_corr < 0:
            insights.append({
                'category': 'Decision Making',
                'level': 'BEGINNER',
                'insight': 'Your confidence doesn\'t match outcomes. Need better analysis.',
                'action': 'Review your criteria for high-confidence trades'
            })
        
        return insights
    
    def generate_report(self) -> Dict[str, Any]:
        """
        Generate comprehensive behavioral analysis report
        
        Returns:
            Complete report with patterns, biases, and insights
        """
        report = {
            'timestamp': datetime.now().isoformat(),
            'patterns': self.detect_patterns(),
            'biases': self.detect_biases(),
            'insights': self.get_educational_insights(),
            'total_trades_analyzed': len(self.trade_history),
            'recommendation': ''
        }
        
        # Overall recommendation
        win_rate = report['patterns'].get('win_rate', 0)
        bias_count = len([b for b in report['biases'] if 'bias' in b])
        
        if win_rate > 55 and bias_count == 0:
            report['recommendation'] = 'EXCELLENT: Continue current strategy with confidence'
        elif win_rate > 50:
            report['recommendation'] = 'GOOD: Minor adjustments needed, address detected biases'
        elif win_rate > 40:
            report['recommendation'] = 'NEEDS WORK: Focus on quality setups and risk management'
        else:
            report['recommendation'] = 'CRITICAL: Review strategy fundamentals, consider paper trading'
        
        logger.info(f"📊 Behavioral report generated: {report['recommendation']}")
        return report


# Test function
def test_behavioral_analyzer():
    """Test behavioral analyzer"""
    
    print("\n" + "="*70)
    print("Testing Behavioral Learning ML System")
    print("="*70 + "\n")
    
    analyzer = BehavioralAnalyzer('data/test_behavior_history.json')
    
    # Simulate some trades
    print("1. Simulating 30 trades...")
    np.random.seed(42)
    
    symbols = ['AAPL', 'GOOGL', 'MSFT', 'TSLA', 'NVDA']
    
    for i in range(30):
        symbol = np.random.choice(symbols)
        action = np.random.choice(['BUY', 'SELL'], p=[0.7, 0.3])  # Bias toward BUY
        entry = 100 + np.random.randn() * 10
        
        # 55% win rate
        if np.random.random() < 0.55:
            exit = entry * (1 + np.random.uniform(0.01, 0.05))  # Small win
        else:
            exit = entry * (1 - np.random.uniform(0.02, 0.08))  # Larger loss (loss aversion)
        
        analyzer.record_trade(
            symbol=symbol,
            action=action,
            quantity=100,
            entry_price=entry,
            exit_price=exit,
            reason='Test trade',
            confidence=np.random.uniform(0.5, 0.9)
        )
    
    print(f"   ✅ Recorded {len(analyzer.trade_history)} trades\n")
    
    # Detect patterns
    print("2. Detecting Trading Patterns...")
    patterns = analyzer.detect_patterns()
    print(f"   Win Rate: {patterns['win_rate']:.1f}%")
    print(f"   Avg Win: {patterns['avg_win']:.2f}%")
    print(f"   Avg Loss: {patterns['avg_loss']:.2f}%")
    print(f"   Profit Factor: {patterns['profit_factor']:.2f}")
    print(f"   Favorite: {patterns['favorite_symbols'][0]['symbol']} ({patterns['favorite_symbols'][0]['count']} trades)")
    
    # Detect biases
    print("\n3. Detecting Psychological Biases...")
    biases = analyzer.detect_biases()
    for bias in biases:
        if 'bias' in bias:
            print(f"   ⚠️  {bias['bias'].upper()} ({bias['severity']})")
            print(f"      {bias['description']}")
            print(f"      💡 {bias['suggestion']}")
    
    # Get insights
    print("\n4. Educational Insights...")
    insights = analyzer.get_educational_insights()
    for insight in insights[:3]:
        print(f"   📚 {insight['category']} ({insight['level']})")
        print(f"      {insight['insight']}")
        print(f"      → {insight['action']}\n")
    
    # Generate full report
    print("5. Generating Comprehensive Report...")
    report = analyzer.generate_report()
    print(f"   ✅ {report['recommendation']}\n")
    
    print("="*70)
    print("✅ Behavioral Learning ML System test complete!")
    print("="*70 + "\n")


if __name__ == "__main__":
    test_behavioral_analyzer()
