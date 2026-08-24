@echo off
echo ===========================================
echo INTELLIGENT TRADING SYSTEM SETUP (Windows)
echo ===========================================

:: Check if Python is installed
python --version >nul 2>&1
if errorlevel 1 (
    echo Error: Python is not installed or not in PATH
    echo Please install Python 3.9+ from https://www.python.org/
    pause
    exit /b 1
)

echo Python is available, proceeding with setup...

:: Run the Python setup script
python setup.py

:: Check if setup was successful
if errorlevel 1 (
    echo Setup failed. Please check the error messages above.
    pause
    exit /b 1
)

echo.
echo Setup completed! You can now:
echo 1. Configure your API keys in .env file
echo 2. Run: python main.py
echo 3. Or run dashboard: python scripts/launchers/launch_dash_dashboard.py
echo.
pause