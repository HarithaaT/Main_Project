"""
Real-World AI Trading Configuration
Virtual Capital with Real Market Execution
Indian Market: 9:30 AM - 3:30 PM IST
US Market: 7:00 PM - 1:30 AM IST
"""

# Trading Configuration
TRADING_CONFIG = {
    # Virtual Capital Allocation
    "virtual_capital": {
        "total_capital": 500000,  # ₹5,00,000 virtual capital
        "indian_market_allocation": 0.6,  # 60% for Indian markets (₹3,00,000)
        "us_market_allocation": 0.4,  # 40% for US markets (₹2,00,000)
        "currency_conversion": "auto",  # Auto USD/INR conversion
    },
    
    # Trading Sessions (IST Timezone)
    "trading_sessions": {
        "indian_market": {
            "start_time": "09:30",
            "end_time": "15:30", 
            "timezone": "Asia/Kolkata",
            "trading_days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
            "exchanges": ["NSE", "BSE"],
            "strategies": ["day_trading", "swing_trading"]
        },
        "us_market": {
            "start_time": "19:00",  # 7:00 PM IST = 9:30 AM EST (market open)
            "end_time": "01:30",    # 1:30 AM IST = 4:00 PM EST (market close)
            "timezone": "Asia/Kolkata", 
            "trading_days": ["Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"],  # IST days when US is open
            "exchanges": ["NASDAQ", "NYSE"],
            "strategies": ["day_trading", "swing_trading"]
        }
    },
    
    # AI Trading Parameters
    "ai_trading": {
        "max_positions_per_session": 10,
        "max_position_size": 50000,  # Max ₹50,000 per position
        "risk_per_trade": 0.02,  # 2% risk per trade
        "profit_target": 0.06,   # 6% profit target
        "stop_loss": 0.03,       # 3% stop loss
        "trading_styles": ["momentum", "reversal", "breakout", "swing"],
        "min_trade_amount": 1000,  # Minimum ₹1,000 per trade
    },
    
    # Market Selection Criteria
    "market_selection": {
        "volatility_threshold": 0.02,
        "volume_threshold": 100000,
        "spread_threshold": 0.005,
        "correlation_analysis": True,
        "cross_market_opportunities": True
    }
}