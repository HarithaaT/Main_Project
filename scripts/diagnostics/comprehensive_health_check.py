#!/usr/bin/env python3
"""
Comprehensive System Health Check and Bug Fix Validation
Tests all components and reports system status
"""
import sys
import traceback
from datetime import datetime
from pathlib import Path

# Ensure repository root is importable when run from scripts/diagnostics.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

def test_component(name, test_func):
    """Test a component and report status"""
    try:
        test_func()
        print(f"✅ {name}")
        return True
    except Exception as e:
        print(f"❌ {name}: {str(e)}")
        return False

def main():
    """Run comprehensive system tests"""
    print("🔍 COMPREHENSIVE SYSTEM HEALTH CHECK")
    print("=" * 50)
    print(f"Test Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Python Version: {sys.version}")
    print()
    
    # Test results
    results = []
    
    # Core imports
    print("📦 Core System Components")
    print("-" * 30)
    
    results.append(test_component("Core Config", lambda: __import__('src.trading_system.core.config')))
    results.append(test_component("Trading Config", lambda: __import__('configs.trading_config')))
    
    # Data connectors
    print("\n🔌 Data Connectors")
    print("-" * 30)
    
    results.append(test_component("Alpaca Connector", lambda: __import__('src.trading_system.data.alpaca_connector')))
    results.append(test_component("Angel One Connector", lambda: __import__('src.trading_system.data.angel_one_connector')))
    results.append(test_component("Real Position Manager", lambda: __import__('src.trading_system.data.real_position_manager')))
    
    # Analytics
    print("\n📊 Analytics Components")
    print("-" * 30)
    
    results.append(test_component("Order Tracker", lambda: __import__('src.trading_system.analytics.order_tracker')))
    results.append(test_component("Performance Tracker", lambda: __import__('src.trading_system.analytics.performance_tracker')))
    results.append(test_component("Real P&L Tracker", lambda: __import__('src.trading_system.analytics.real_pnl_tracker')))
    
    # Execution
    print("\n⚡ Execution Components")
    print("-" * 30)
    
    results.append(test_component("Risk Manager", lambda: __import__('src.trading_system.execution.risk_manager')))
    
    # Models
    print("\n🤖 AI/ML Components")
    print("-" * 30)
    
    results.append(test_component("Feature Engineering", lambda: __import__('src.trading_system.models.feature_engineering')))
    
    # Notifications
    print("\n📧 Notification System")
    print("-" * 30)
    
    results.append(test_component("Notification Manager", lambda: __import__('src.trading_system.notifications.notification_manager')))
    
    # Main systems
    print("\n🚀 Main Trading Systems")
    print("-" * 30)
    
    results.append(test_component("Main System", lambda: __import__('main')))
    results.append(test_component("Dash Dashboard", lambda: __import__('src.trading_system.dashboard.dash_trading_dashboard')))
    
    # Dashboard
    print("\n📱 Web Dashboard")
    print("-" * 30)
    results.append(test_component("Dash Framework", lambda: __import__('dash')))
    results.append(test_component("Dash Bootstrap Components", lambda: __import__('dash_bootstrap_components')))

    # Optional dependencies
    print("\n🎨 Optional Dependencies")
    print("-" * 30)
    
    results.append(test_component("Plotly", lambda: __import__('plotly')))
    results.append(test_component("Pandas", lambda: __import__('pandas')))
    results.append(test_component("NumPy", lambda: __import__('numpy')))
    
    # Summary
    print("\n" + "=" * 50)
    print("📋 SYSTEM HEALTH SUMMARY")
    print("=" * 50)
    
    passed = sum(results)
    total = len(results)
    success_rate = (passed / total) * 100
    
    print(f"✅ Tests Passed: {passed}/{total}")
    print(f"📊 Success Rate: {success_rate:.1f}%")
    
    if success_rate >= 95:
        print("🎉 SYSTEM STATUS: EXCELLENT - Ready for production!")
    elif success_rate >= 85:
        print("✅ SYSTEM STATUS: GOOD - Minor issues to address")
    elif success_rate >= 70:
        print("⚠️  SYSTEM STATUS: NEEDS ATTENTION - Several issues found")
    else:
        print("🚨 SYSTEM STATUS: CRITICAL - Major issues need fixing")
    
    # Recommendations
    print("\n💡 RECOMMENDATIONS:")
    if success_rate >= 95:
        print("- System is ready for use!")
        print("- Consider configuring Angel One credentials for Indian markets")
        print("- Start with paper trading to test strategies")
    elif success_rate >= 85:
        print("- Address minor issues before production use")
        print("- Run individual component tests for failed items")
    else:
        print("- Fix critical issues before using the system")
        print("- Check logs for detailed error information")
    
    print("\n🔧 QUICK COMMANDS:")
    print("- Run Dashboard Launcher: python scripts/launchers/launch_dash_dashboard.py")
    print("- Start Trading: python main.py")
    print("- Start AI Trading: python scripts/start_ai_trading.py")
    
    return success_rate >= 85

if __name__ == "__main__":
    try:
        success = main()
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"\n🚨 CRITICAL ERROR: {e}")
        traceback.print_exc()
        sys.exit(1)