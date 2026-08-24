#!/usr/bin/env python3
"""
Dash Trading Dashboard Launcher
Handles proper path setup and imports
"""

import sys
import os

# Add project root to Python path
project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, project_root)
sys.path.insert(0, os.path.join(project_root, 'src'))

# Now import and run the dashboard
try:
    from src.trading_system.dashboard.dash_trading_dashboard import DashTradingDashboard
    
    if __name__ == '__main__':
        print("🚀 Launching Dash Trading Dashboard...")
        print("📊 Dashboard will be available at: http://localhost:8050")
        
        # Create and run dashboard
        dashboard = DashTradingDashboard()
        dashboard.run(debug=False, port=8050)
        
except ImportError as e:
    print(f"❌ Import error: {e}")
    print("Make sure all dependencies are installed:")
    print("pip install dash dash-bootstrap-components dash-daq plotly pandas numpy")
except Exception as e:
    print(f"❌ Error starting dashboard: {e}")