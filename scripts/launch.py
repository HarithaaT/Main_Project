#!/usr/bin/env python
"""
Quick launcher for the intelligent trading system.
Handles environment setup and starts the Dash dashboard.
"""

import subprocess
import sys
import os
from pathlib import Path

def print_header():
    print("\n" + "="*50)
    print("🤖 INTELLIGENT TRADING SYSTEM")
    print("   85% Complete - Ready for Paper Trading!")
    print("="*50 + "\n")

def check_dependencies():
    """Check if required packages are installed"""
    required = ['dash', 'plotly', 'pandas', 'numpy', 'alpaca']
    missing = []
    
    for package in required:
        try:
            __import__(package)
            print(f"✅ {package}")
        except ImportError:
            print(f"❌ {package} (missing)")
            missing.append(package)
    
    return missing

def install_dependencies():
    """Install missing dependencies"""
    print("\n📦 Installing dependencies from requirements.txt...")
    print("⏳ This may take a few minutes...\n")
    
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"])
        print("\n✅ All dependencies installed!\n")
        return True
    except subprocess.CalledProcessError:
        print("\n❌ Failed to install dependencies!")
        print("💡 Try running: pip install -r requirements.txt\n")
        return False

def start_dashboard():
    """Start the Dash dashboard"""
    print("🚀 Starting Dash Trading Dashboard...")
    print("📊 Dashboard will open at: http://localhost:8050")
    print("⏳ Please wait...\n")
    print("="*50)
    print("💡 TIP: Press Ctrl+C to stop the dashboard")
    print("="*50 + "\n")
    
    dashboard_path = "scripts/launchers/launch_dash_dashboard.py"
    
    try:
        subprocess.run([sys.executable, dashboard_path])
    except KeyboardInterrupt:
        print("\n\n👋 Dashboard stopped. Thank you for using the system!")
    except Exception as e:
        print(f"\n❌ Error starting dashboard: {e}")
        print("\n💡 Try running manually:")
        print(f"   python {dashboard_path}")

def main():
    print_header()
    
    # Change to repository root directory
    script_dir = Path(__file__).parent
    os.chdir(script_dir.parent)
    
    print("📋 Checking dependencies...\n")
    missing = check_dependencies()
    
    if missing:
        print(f"\n⚠️  Missing {len(missing)} package(s)")
        response = input("\n❓ Install missing dependencies? (y/n): ")
        
        if response.lower() in ['y', 'yes']:
            if not install_dependencies():
                return
        else:
            print("\n❌ Cannot start without required dependencies!")
            print("💡 Install manually: pip install -r requirements.txt")
            return
    else:
        print("\n✅ All dependencies installed!\n")
    
    start_dashboard()

if __name__ == "__main__":
    main()
