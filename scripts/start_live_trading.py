"""
Launcher for live trading using the current system entrypoint.

Note: Actual order placement is controlled by live_trading_enabled in environment config.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

# Ensure project root is importable when script is run directly.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from main import main as run_main


if __name__ == "__main__":
    asyncio.run(run_main())
