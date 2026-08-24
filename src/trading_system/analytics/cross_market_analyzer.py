"""
Cross-Market Arbitrage Analyzer
Detects arbitrage opportunities between US and Indian markets
Analyzes ADRs, sector correlations, and overnight gaps
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, timedelta
from loguru import logger
import asyncio


class CrossMarketAnalyzer:
    """
    Analyze cross-market opportunities between US and Indian markets
    
    Features:
    1. ADR Arbitrage - Price discrepancies between ADRs and underlying stocks
    2. Sector Rotation - Detect sector trends across markets
    3. Overnight Gap Prediction - Use one market to predict another
    4. Currency Impact - Account for INR/USD movements
    """
    
    # Known ADR pairs (US ADR : Indian Stock)
    ADR_PAIRS = {
        'INFY': 'INFY.NS',      # Infosys
        'WIT': 'WIPRO.NS',      # Wipro
        'HDB': 'HDFCBANK.NS',   # HDFC Bank
        'IBN': 'ICICIBANK.NS',  # ICICI Bank
        'RDY': 'DRREDDY.NS',    # Dr. Reddy's
        'TTM': 'TATAMOTORS.NS', # Tata Motors
    }
    
    # Sector mappings
    SECTOR_MAPPINGS = {
        'IT': {
            'US': ['MSFT', 'GOOGL', 'AAPL', 'NVDA'],
            'INDIA': ['INFY', 'TCS', 'WIPRO', 'HCLTECH']
        },
        'Finance': {
            'US': ['JPM', 'BAC', 'WFC', 'GS'],
            'INDIA': ['HDFCBANK', 'ICICIBANK', 'AXISBANK', 'KOTAKBANK']
        },
        'Auto': {
            'US': ['TSLA', 'F', 'GM'],
            'INDIA': ['TATAMOTORS', 'M&M', 'MARUTI']
        }
    }
    
    def __init__(self, currency_rate: float = 83.0):
        """
        Initialize cross-market analyzer
        
        Args:
            currency_rate: USD to INR conversion rate (default: 83)
        """
        self.currency_rate = currency_rate
        self.arbitrage_threshold = 0.02  # 2% price difference
        self.correlation_threshold = 0.7  # Strong correlation
        
        logger.info("🌍 Cross-Market Analyzer initialized")
        logger.info(f"   💱 USD/INR: {currency_rate}")
        logger.info(f"   📊 Tracking {len(self.ADR_PAIRS)} ADR pairs")
    
    async def analyze_adr_arbitrage(
        self,
        us_data: Dict[str, pd.DataFrame],
        indian_data: Dict[str, pd.DataFrame]
    ) -> List[Dict[str, Any]]:
        """
        Detect ADR arbitrage opportunities
        
        Args:
            us_data: US market data {symbol: DataFrame}
            indian_data: Indian market data {symbol: DataFrame}
            
        Returns:
            List of arbitrage opportunities
        """
        opportunities = []
        
        for us_symbol, indian_symbol in self.ADR_PAIRS.items():
            try:
                # Get latest prices
                if us_symbol not in us_data or indian_symbol not in indian_data:
                    continue
                
                us_price = us_data[us_symbol]['close'].iloc[-1]
                indian_price = indian_data[indian_symbol]['close'].iloc[-1]
                
                # Convert Indian price to USD
                indian_price_usd = indian_price / self.currency_rate
                
                # Calculate price difference (%)
                price_diff = (us_price - indian_price_usd) / indian_price_usd
                
                # Check if arbitrage opportunity exists
                if abs(price_diff) > self.arbitrage_threshold:
                    signal = 'BUY_US_SELL_INDIA' if price_diff < 0 else 'BUY_INDIA_SELL_US'
                    
                    opportunity = {
                        'type': 'ADR_ARBITRAGE',
                        'us_symbol': us_symbol,
                        'indian_symbol': indian_symbol,
                        'us_price': us_price,
                        'indian_price_inr': indian_price,
                        'indian_price_usd': indian_price_usd,
                        'price_difference_pct': price_diff * 100,
                        'signal': signal,
                        'potential_profit_pct': abs(price_diff) * 100,
                        'confidence': min(abs(price_diff) / 0.05, 1.0),  # Max at 5% diff
                        'timestamp': datetime.now()
                    }
                    
                    opportunities.append(opportunity)
                    logger.info(f"💰 ADR Arbitrage found: {us_symbol}/{indian_symbol} "
                               f"{price_diff*100:.2f}% difference")
                    
            except Exception as e:
                logger.warning(f"Error analyzing {us_symbol}/{indian_symbol}: {e}")
        
        return opportunities
    
    async def analyze_sector_rotation(
        self,
        us_data: Dict[str, pd.DataFrame],
        indian_data: Dict[str, pd.DataFrame],
        lookback_days: int = 30
    ) -> Dict[str, Any]:
        """
        Analyze sector performance across markets
        
        Returns sector rotation signals based on cross-market strength
        """
        sector_analysis = {}
        
        for sector, symbols in self.SECTOR_MAPPINGS.items():
            try:
                # Calculate sector returns for US
                us_returns = []
                for symbol in symbols['US']:
                    if symbol in us_data and len(us_data[symbol]) >= lookback_days:
                        returns = (us_data[symbol]['close'].iloc[-1] / 
                                 us_data[symbol]['close'].iloc[-lookback_days] - 1)
                        us_returns.append(returns)
                
                # Calculate sector returns for India
                indian_returns = []
                for symbol in symbols['INDIA']:
                    if symbol in indian_data and len(indian_data[symbol]) >= lookback_days:
                        returns = (indian_data[symbol]['close'].iloc[-1] / 
                                 indian_data[symbol]['close'].iloc[-lookback_days] - 1)
                        indian_returns.append(returns)
                
                if us_returns and indian_returns:
                    us_avg = np.mean(us_returns)
                    indian_avg = np.mean(indian_returns)
                    
                    # Detect rotation signal
                    rotation_strength = indian_avg - us_avg
                    
                    if rotation_strength > 0.05:  # India outperforming by 5%
                        signal = 'ROTATE_TO_INDIA'
                    elif rotation_strength < -0.05:  # US outperforming
                        signal = 'ROTATE_TO_US'
                    else:
                        signal = 'NEUTRAL'
                    
                    sector_analysis[sector] = {
                        'us_performance': us_avg * 100,
                        'indian_performance': indian_avg * 100,
                        'rotation_strength': rotation_strength * 100,
                        'signal': signal,
                        'confidence': min(abs(rotation_strength) / 0.1, 1.0)
                    }
                    
                    logger.debug(f"📊 {sector}: US {us_avg*100:.1f}%, "
                               f"India {indian_avg*100:.1f}% → {signal}")
                    
            except Exception as e:
                logger.warning(f"Error analyzing sector {sector}: {e}")
        
        return sector_analysis
    
    async def predict_overnight_gap(
        self,
        us_data: pd.DataFrame,
        indian_data: pd.DataFrame
    ) -> Dict[str, Any]:
        """
        Predict overnight gap using cross-market information
        
        US market closes → Indian market opens (time difference)
        Use US close to predict Indian open gap
        """
        try:
            # Calculate US overnight return (previous close to today close)
            us_returns = us_data['close'].pct_change().iloc[-5:]
            us_avg_return = us_returns.mean()
            us_volatility = us_returns.std()
            
            # Calculate correlation between US close and Indian next-day open
            # This would require historical gap data
            
            # Simplified prediction
            predicted_gap = us_avg_return * 0.6  # 60% of US movement typically carries over
            
            prediction = {
                'predicted_gap_pct': predicted_gap * 100,
                'us_recent_momentum': us_avg_return * 100,
                'volatility': us_volatility * 100,
                'confidence': 0.65,  # Medium confidence
                'signal': 'GAP_UP' if predicted_gap > 0.01 else 'GAP_DOWN' if predicted_gap < -0.01 else 'FLAT'
            }
            
            return prediction
            
        except Exception as e:
            logger.error(f"Error predicting overnight gap: {e}")
            return {}
    
    async def analyze_currency_impact(
        self,
        usd_inr_change_pct: float,
        indian_data: pd.DataFrame
    ) -> Dict[str, Any]:
        """
        Analyze how currency movements impact cross-border investments
        
        Args:
            usd_inr_change_pct: USD/INR change percentage
            indian_data: Indian stock data
            
        Returns:
            Currency impact analysis
        """
        try:
            # Currency appreciation/depreciation impact
            # For US investors in Indian stocks:
            # - INR appreciation → Positive (get more USD back)
            # - INR depreciation → Negative (get less USD back)
            
            stock_return = (indian_data['close'].iloc[-1] / 
                          indian_data['close'].iloc[-30] - 1) * 100
            
            # Effective return for US investor = Stock return + Currency return
            effective_return = stock_return + usd_inr_change_pct
            
            currency_impact = {
                'stock_return_pct': stock_return,
                'currency_change_pct': usd_inr_change_pct,
                'effective_return_pct': effective_return,
                'currency_contribution': (usd_inr_change_pct / effective_return * 100) 
                                        if effective_return != 0 else 0,
                'recommendation': 'HEDGE_CURRENCY' if abs(usd_inr_change_pct) > 2 else 'NO_HEDGE'
            }
            
            return currency_impact
            
        except Exception as e:
            logger.error(f"Error analyzing currency impact: {e}")
            return {}
    
    async def get_comprehensive_analysis(
        self,
        us_data: Dict[str, pd.DataFrame],
        indian_data: Dict[str, pd.DataFrame]
    ) -> Dict[str, Any]:
        """
        Get complete cross-market analysis
        
        Returns:
            Comprehensive analysis with all signals
        """
        logger.info("🌍 Running comprehensive cross-market analysis...")
        
        # Run all analyses in parallel
        arbitrage, sector_rotation = await asyncio.gather(
            self.analyze_adr_arbitrage(us_data, indian_data),
            self.analyze_sector_rotation(us_data, indian_data)
        )
        
        analysis = {
            'adr_arbitrage_opportunities': arbitrage,
            'sector_rotation': sector_rotation,
            'opportunity_count': len(arbitrage),
            'timestamp': datetime.now()
        }
        
        # Generate summary
        if arbitrage:
            best_opportunity = max(arbitrage, key=lambda x: x['potential_profit_pct'])
            analysis['best_arbitrage'] = best_opportunity
            logger.info(f"💎 Best opportunity: {best_opportunity['us_symbol']} "
                       f"({best_opportunity['potential_profit_pct']:.2f}% profit potential)")
        
        return analysis


# Test function
async def test_cross_market_analyzer():
    """Test cross-market analyzer"""
    
    print("\n" + "="*70)
    print("Testing Cross-Market Arbitrage Analyzer")
    print("="*70 + "\n")
    
    analyzer = CrossMarketAnalyzer(currency_rate=83.0)
    
    # Create sample data
    us_data = {
        'INFY': pd.DataFrame({
            'close': [20.5, 20.8, 21.0, 21.2, 21.5],
            'volume': [1000000] * 5
        }),
        'MSFT': pd.DataFrame({
            'close': [350, 355, 360, 365, 370],
            'volume': [5000000] * 5
        })
    }
    
    indian_data = {
        'INFY.NS': pd.DataFrame({
            'close': [1700, 1710, 1720, 1730, 1750],  # INR
            'volume': [2000000] * 5
        }),
        'TCS': pd.DataFrame({
            'close': [3500, 3520, 3540, 3560, 3580],
            'volume': [1500000] * 5
        })
    }
    
    # Test ADR arbitrage
    print("1. Testing ADR Arbitrage...")
    arbitrage = await analyzer.analyze_adr_arbitrage(us_data, indian_data)
    if arbitrage:
        for opp in arbitrage:
            print(f"   ✅ Found: {opp['us_symbol']} vs {opp['indian_symbol']}")
            print(f"      Price diff: {opp['price_difference_pct']:.2f}%")
            print(f"      Signal: {opp['signal']}")
    else:
        print("   ℹ️  No arbitrage opportunities found")
    
    print("\n✅ Cross-Market Analyzer test complete!\n")


if __name__ == "__main__":
    asyncio.run(test_cross_market_analyzer())
