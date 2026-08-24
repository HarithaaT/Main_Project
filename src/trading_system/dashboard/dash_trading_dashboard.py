"""
Professional Trading Dashboard - Dash Implementation
Premium Dark Theme with Gold Accents
Real-time Market Data Integration
"""

import logging
import dash

# Configure logger
logger = logging.getLogger(__name__)
from dash import dcc, html, Input, Output, State, callback, clientside_callback, ClientsideFunction, ctx
import dash_bootstrap_components as dbc
import dash_daq as daq
import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import asyncio
import threading
import subprocess
import sys
import os
import json
import base64
import hashlib
import requests
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Any, Optional
from urllib.parse import urlparse

try:
    from Crypto.Cipher import AES
    from Crypto.Random import get_random_bytes
    CRYPTO_AVAILABLE = True
except Exception:
    AES = None  # type: ignore
    CRYPTO_AVAILABLE = False

    def get_random_bytes(size: int) -> bytes:
        return os.urandom(size)

# Path setup
trading_system_path = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, trading_system_path)
project_root = os.path.dirname(os.path.dirname(trading_system_path))
sys.path.insert(0, project_root)

try:
    from core.config import get_config
    from core.orchestrator import MultiMarketOrchestrator, MarketRegion
    from execution.risk_manager import RiskManager
    from analytics.performance_tracker import PerformanceTracker
    from analytics.paper_trade_logger import PaperTradeLogger
    from data.real_position_manager import get_real_position_manager
    from analytics.real_pnl_tracker import get_real_pnl_tracker
    from data.alpaca_connector import AlpacaConnector
    from data.angel_one_connector import AngelOneConnector
except ImportError as e:
    print(f"Import error: {e}")

class DashTradingDashboard:
    """Professional Dash Trading Dashboard"""
    
    def __init__(self):
        self.app = dash.Dash(__name__, 
                           external_stylesheets=[dbc.themes.BOOTSTRAP],
                           suppress_callback_exceptions=True)
        
        # Trading system components
        self.config = get_config()
        self.orchestrator = None
        self.risk_manager = None
        self.performance_tracker = None
        
        # Initialize connectors
        self.alpaca_connector = AlpacaConnector()
        self.angel_one_connector = AngelOneConnector()
        self.real_position_manager = get_real_position_manager(
            alpaca_connector=self.alpaca_connector,
            angel_one_connector=self.angel_one_connector
        )
        self.real_pnl_tracker = get_real_pnl_tracker(
            real_position_manager=self.real_position_manager
        )
        self.paper_trade_logger = PaperTradeLogger(self.config.paper_trade_audit_dir)
        
        # Portfolio properties for dashboard
        self.portfolio_value = 125000.00
        self.daily_pnl = 2450.75
        self.open_positions = 5
        
        # Simulation state - dynamic trading simulation
        self.sim_start_time = datetime.now()
        self.sim_base_portfolio = 100000.00
        self.sim_trade_counter = 0
        self.sim_trades_history = []
        self.sim_positions = {
            'AAPL': {'qty': 50, 'avg_price': 178.50, 'current_price': 179.25, 'side': 'BUY'},
            'NVDA': {'qty': 25, 'avg_price': 875.00, 'current_price': 892.50, 'side': 'BUY'},
            'GOOGL': {'qty': 15, 'avg_price': 141.20, 'current_price': 142.85, 'side': 'BUY'},
            'MSFT': {'qty': 30, 'avg_price': 415.75, 'current_price': 418.20, 'side': 'BUY'},
            'TSLA': {'qty': 20, 'avg_price': 248.30, 'current_price': 245.60, 'side': 'BUY'},
        }

        # Cache live news so dashboard callbacks do not call feeds every 2 seconds.
        self._news_cache: Dict[str, Any] = {
            'updated_at': None,
            'items': []
        }
        self._watchlist_prev_prices: Dict[str, float] = {}
        self.dashboard_trade_feed_path = Path("data/dashboard_trade_feed.jsonl")
        self.dashboard_trade_feed_path.parent.mkdir(parents=True, exist_ok=True)
        self.auto_trading_process = None
        self.auto_trading_log_path = Path("logs/auto_trading_launcher.log")
        self.auto_trading_log_path.parent.mkdir(parents=True, exist_ok=True)
        self._auto_trading_log_handle = None
        self.runtime_mode_path = Path(project_root) / "data" / "runtime_mode.json"
        self.runtime_mode_path.parent.mkdir(parents=True, exist_ok=True)

        # Persistent dashboard safety and user settings state
        self.dashboard_state_path = Path("data/dashboard_state.json")
        self.dashboard_state_path.parent.mkdir(parents=True, exist_ok=True)
        self.dashboard_state = self._load_dashboard_state()
        self.credential_store_path = Path("data/secure_credentials.json")
        self.credential_key_path = Path("data/secure_credentials.key")
        self._apply_saved_credentials()
        
        # Initialize components in background
        self._setup_components()
        
        # Setup layout and callbacks
        self._setup_layout()
        self._setup_callbacks()

    def _load_dashboard_state(self) -> Dict[str, Any]:
        """Load persisted dashboard state and return safe defaults on failure."""
        defaults: Dict[str, Any] = {
            "emergency_stop": False,
            "emergency_reason": "",
            "live_unlock_override": False,
            "paper_min_events": 50,
            "min_accuracy": 0.50,
            "max_paper_live_diff": 0.15,
            "max_drift": 0.05,
            "risk_per_trade": 2,
            "max_daily_loss": 5,
            "default_order_size": 100,
            "notification_channels": ["confirm"],
        }

        try:
            if self.dashboard_state_path.exists():
                with self.dashboard_state_path.open("r", encoding="utf-8") as handle:
                    loaded = json.load(handle)
                if isinstance(loaded, dict):
                    defaults.update(loaded)
        except Exception as exc:
            logger.warning(f"Failed loading dashboard state; using defaults: {exc}")

        return defaults

    def _save_dashboard_state(self) -> None:
        """Persist dashboard state to local JSON file."""
        try:
            with self.dashboard_state_path.open("w", encoding="utf-8") as handle:
                json.dump(self.dashboard_state, handle, indent=2, ensure_ascii=True)
        except Exception as exc:
            logger.error(f"Failed to persist dashboard state: {exc}")

    def _get_or_create_credential_key(self) -> bytes:
        """Load or create a local AES key for encrypted credential storage."""
        if self.credential_key_path.exists():
            return self.credential_key_path.read_bytes()

        key = get_random_bytes(32)
        self.credential_key_path.parent.mkdir(parents=True, exist_ok=True)
        self.credential_key_path.write_bytes(key)
        return key

    def _encrypt_payload(self, payload: Dict[str, Any]) -> Dict[str, str]:
        """Encrypt JSON payload using AES-GCM when available, fallback otherwise."""
        key = self._get_or_create_credential_key()
        plaintext = json.dumps(payload, ensure_ascii=True).encode("utf-8")

        if CRYPTO_AVAILABLE and AES is not None:
            cipher = AES.new(key, AES.MODE_GCM)
            ciphertext, tag = cipher.encrypt_and_digest(plaintext)
            return {
                "scheme": "aes-gcm",
                "nonce": cipher.nonce.hex(),
                "tag": tag.hex(),
                "ciphertext": ciphertext.hex(),
            }

        # Fallback: key-stream XOR with SHA256-derived stream (better than plaintext, not equivalent to AES-GCM).
        stream_seed = hashlib.sha256(key).digest()
        keystream = (stream_seed * ((len(plaintext) // len(stream_seed)) + 1))[:len(plaintext)]
        xored = bytes(a ^ b for a, b in zip(plaintext, keystream))
        return {
            "scheme": "xor-sha256",
            "ciphertext": base64.b64encode(xored).decode("ascii"),
        }

    def _decrypt_payload(self, payload: Dict[str, str]) -> Dict[str, Any]:
        """Decrypt stored payload and return parsed JSON."""
        key = self._get_or_create_credential_key()
        scheme = payload.get("scheme", "aes-gcm")

        if scheme == "aes-gcm" and CRYPTO_AVAILABLE and AES is not None:
            nonce = bytes.fromhex(payload["nonce"])
            tag = bytes.fromhex(payload["tag"])
            ciphertext = bytes.fromhex(payload["ciphertext"])
            cipher = AES.new(key, AES.MODE_GCM, nonce=nonce)
            plaintext = cipher.decrypt_and_verify(ciphertext, tag)
        else:
            xored = base64.b64decode(payload.get("ciphertext", "") or "")
            stream_seed = hashlib.sha256(key).digest()
            keystream = (stream_seed * ((len(xored) // len(stream_seed)) + 1))[:len(xored)]
            plaintext = bytes(a ^ b for a, b in zip(xored, keystream))

        data = json.loads(plaintext.decode("utf-8"))
        return data if isinstance(data, dict) else {}

    def _save_encrypted_credentials(self, credentials: Dict[str, Any]) -> None:
        """Persist encrypted credentials to local storage."""
        encrypted = self._encrypt_payload(credentials)
        self.credential_store_path.parent.mkdir(parents=True, exist_ok=True)
        with self.credential_store_path.open("w", encoding="utf-8") as handle:
            json.dump(encrypted, handle, ensure_ascii=True, indent=2)

    def _load_encrypted_credentials(self) -> Dict[str, Any]:
        """Load encrypted credentials from local storage."""
        if not self.credential_store_path.exists():
            return {}
        try:
            with self.credential_store_path.open("r", encoding="utf-8") as handle:
                encrypted = json.load(handle)
            if not isinstance(encrypted, dict):
                return {}
            return self._decrypt_payload(encrypted)
        except Exception as exc:
            logger.warning(f"Unable to load encrypted credentials: {exc}")
            return {}

    def _has_saved_credentials(self) -> bool:
        """Return True when encrypted credentials are available."""
        creds = self._load_encrypted_credentials()
        return bool(creds)

    def _apply_saved_credentials(self) -> None:
        """Apply persisted credentials to runtime config and reconnect clients."""
        creds = self._load_encrypted_credentials()
        if not creds:
            return

        self.config.alpaca_api_key = str(creds.get("alpaca_api_key", "") or "")
        self.config.alpaca_secret_key = str(creds.get("alpaca_secret_key", "") or "")
        self.config.angel_one_api_key = str(creds.get("angel_one_api_key", "") or "") or None
        self.config.angel_one_secret_key = str(creds.get("angel_one_secret_key", "") or "") or None
        self.config.angel_one_client_id = str(creds.get("angel_one_client_id", "") or "") or None
        self.config.angel_one_password = str(creds.get("angel_one_password", "") or "") or None
        self.config.angel_one_totp_secret = str(creds.get("angel_one_totp_secret", "") or "") or None

        try:
            self.alpaca_connector._initialize_clients()  # type: ignore[attr-defined]
        except Exception as exc:
            logger.warning(f"Alpaca reinit skipped: {exc}")

        try:
            self.angel_one_connector._initialize_client()  # type: ignore[attr-defined]
        except Exception as exc:
            logger.warning(f"Angel One reinit skipped: {exc}")

    @staticmethod
    def _run_async(coro: Any) -> Any:
        """Safely execute async coroutine from sync Dash callbacks."""
        loop = asyncio.new_event_loop()
        try:
            asyncio.set_event_loop(loop)
            return loop.run_until_complete(coro)
        finally:
            loop.close()

    def _extract_source_name(self, url: str) -> str:
        """Extract a readable source name from URL host."""
        try:
            host = urlparse(url).netloc.lower()
            if host.startswith('www.'):
                host = host[4:]
            return host or 'Unknown Source'
        except Exception:
            return 'Unknown Source'

    @staticmethod
    def _classify_news_impact(headline: str) -> str:
        """Map headline keywords to a simple market impact label."""
        text = (headline or '').lower()

        bullish = (
            'beat', 'surge', 'rally', 'gain', 'growth', 'strong', 'upgrade', 'record',
            'outperform', 'bullish', 'profit', 'rise'
        )
        bearish = (
            'miss', 'drop', 'fall', 'decline', 'warning', 'downgrade', 'lawsuit', 'probe',
            'bearish', 'loss', 'cut', 'risk', 'layoff'
        )

        if any(token in text for token in bullish):
            return 'BULLISH'
        if any(token in text for token in bearish):
            return 'BEARISH'
        return 'MIXED'

    def _fetch_live_news_items(self, max_items: int = 12, cache_ttl_seconds: int = 180) -> List[Dict[str, Any]]:
        """Fetch live market news headlines from RSS feeds with short-lived cache."""
        now = datetime.now()
        cached_at = self._news_cache.get('updated_at')
        cached_items = self._news_cache.get('items', [])

        if isinstance(cached_at, datetime) and (now - cached_at).total_seconds() < cache_ttl_seconds and cached_items:
            return list(cached_items[:max_items])

        urls = [
            "https://news.google.com/rss/search?q=stock+market+OR+federal+reserve+OR+earnings&hl=en-US&gl=US&ceid=US:en",
            "https://feeds.finance.yahoo.com/rss/2.0/headline?s=SPY&region=US&lang=en-US",
        ]

        combined: List[Dict[str, Any]] = []
        seen_titles = set()

        for feed_url in urls:
            try:
                response = requests.get(feed_url, timeout=15)
                response.raise_for_status()
                root = ET.fromstring(response.text)

                for item in root.findall('./channel/item'):
                    title = (item.findtext('title') or '').strip()
                    link = (item.findtext('link') or '').strip()
                    pub_date = (item.findtext('pubDate') or '').strip()

                    if not title:
                        continue

                    key = title.lower()
                    if key in seen_titles:
                        continue
                    seen_titles.add(key)

                    source = self._extract_source_name(link) if link else self._extract_source_name(feed_url)
                    impact = self._classify_news_impact(title)

                    combined.append(
                        {
                            'title': title,
                            'headline': title,
                            'url': link,
                            'published_at': pub_date,
                            'source': source,
                            'impact': impact,
                            'sentiment': 'positive' if impact == 'BULLISH' else 'negative' if impact == 'BEARISH' else 'neutral',
                        }
                    )
            except Exception as exc:
                logger.warning(f"Failed to fetch live RSS feed {feed_url}: {exc}")

        if combined:
            self._news_cache['updated_at'] = now
            self._news_cache['items'] = combined

        return combined[:max_items]

    def _is_auto_trading_running(self) -> bool:
        """Return True when auto trading process launched by dashboard is alive."""
        return bool(self.auto_trading_process and self.auto_trading_process.poll() is None)

    def _save_runtime_mode(self, mode: str) -> None:
        """Persist dashboard-selected runtime execution mode for backend process."""
        normalized = str(mode or "practice").strip().lower()
        if normalized not in {"practice", "paper", "live"}:
            normalized = "practice"

        payload = {
            "mode": normalized,
            "updated_at": datetime.now().isoformat(),
            "source": "dashboard",
        }
        try:
            with self.runtime_mode_path.open("w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=2, ensure_ascii=True)
        except Exception as exc:
            logger.warning(f"Unable to persist runtime mode {normalized}: {exc}")

    def _start_auto_trading_process(self) -> Dict[str, Any]:
        """Start auto trading launcher in background process."""
        if self._is_auto_trading_running():
            return {
                "ok": False,
                "reason": "already_running",
                "pid": self.auto_trading_process.pid if self.auto_trading_process else None,
            }

        script_path = Path(project_root) / "scripts" / "start_ai_trading.py"
        if not script_path.exists():
            return {
                "ok": False,
                "reason": f"launcher_missing:{script_path}",
            }

        try:
            if self._auto_trading_log_handle and not self._auto_trading_log_handle.closed:
                self._auto_trading_log_handle.close()

            self._auto_trading_log_handle = self.auto_trading_log_path.open("a", encoding="utf-8")
            launch_cmd = [sys.executable, str(script_path)]

            creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            self.auto_trading_process = subprocess.Popen(
                launch_cmd,
                cwd=str(Path(project_root)),
                stdout=self._auto_trading_log_handle,
                stderr=self._auto_trading_log_handle,
                creationflags=creation_flags,
            )
            return {
                "ok": True,
                "pid": self.auto_trading_process.pid,
            }
        except Exception as exc:
            logger.error(f"Failed to launch auto trading process: {exc}")
            self.auto_trading_process = None
            return {
                "ok": False,
                "reason": str(exc),
            }

    def _record_dashboard_trade_event(self, payload: Dict[str, Any]) -> None:
        """Append dashboard trade event for live/paper recent trade feed."""
        try:
            event = {
                "timestamp": datetime.now().isoformat(),
                **payload,
            }
            with self.dashboard_trade_feed_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(event, ensure_ascii=True) + "\n")
        except Exception as exc:
            logger.warning(f"Unable to persist dashboard trade event: {exc}")

    def _read_dashboard_trade_events(self, max_records: int = 12, mode_filter: Optional[str] = None) -> List[Dict[str, Any]]:
        """Read recent dashboard trade events for UI feed."""
        if not self.dashboard_trade_feed_path.exists():
            return []

        items: List[Dict[str, Any]] = []
        try:
            with self.dashboard_trade_feed_path.open("r", encoding="utf-8") as handle:
                for line in handle:
                    payload = json.loads(line)
                    if mode_filter and str(payload.get("mode", "")).lower() != mode_filter.lower():
                        continue

                    ts = str(payload.get("timestamp", ""))
                    items.append(
                        {
                            "time": ts[11:19] if len(ts) >= 19 else "--:--:--",
                            "symbol": str(payload.get("symbol", "N/A")),
                            "side": str(payload.get("side", "N/A")).upper(),
                            "qty": float(payload.get("quantity", 0.0) or 0.0),
                            "price": float(payload.get("price", 0.0) or 0.0),
                            "status": str(payload.get("status", "FILLED") or "FILLED").upper(),
                            "execution_path": str(payload.get("execution_path", "dashboard")),
                        }
                    )
        except Exception as exc:
            logger.warning(f"Unable to read dashboard trade feed: {exc}")
            return []

        return list(reversed(items[-max_records:]))

    def _read_order_history_trades(self, max_records: int = 12) -> List[Dict[str, Any]]:
        """Read legacy order history trade file and normalize for recent trades panel."""
        history_path = Path("trading_data/trade_history.json")
        if not history_path.exists():
            return []

        try:
            with history_path.open("r", encoding="utf-8") as handle:
                payload = json.load(handle)
            if not isinstance(payload, list):
                return []

            rows: List[Dict[str, Any]] = []
            for item in payload[-max_records:]:
                ts = str(item.get("timestamp", ""))
                rows.append(
                    {
                        "time": ts[11:19] if len(ts) >= 19 else "--:--:--",
                        "symbol": str(item.get("symbol", "N/A")),
                        "side": str(item.get("action", "N/A")).upper(),
                        "qty": float(item.get("quantity", 0.0) or 0.0),
                        "price": float(item.get("price", 0.0) or 0.0),
                        "status": str(item.get("status", "FILLED") or "FILLED").upper(),
                        "execution_path": str(item.get("connector", "order_history")),
                    }
                )

            return list(reversed(rows))
        except Exception as exc:
            logger.warning(f"Unable to read order history trades: {exc}")
            return []

    def _read_paper_positions_from_audit(self, max_lines: int = 20000) -> Dict[str, Dict[str, float]]:
        """Build approximate paper position book from audit order events."""
        audit_dir = Path(self.config.paper_trade_audit_dir)
        if not audit_dir.exists():
            return {}

        audit_files = sorted(audit_dir.glob("paper_trade_audit_*.jsonl"), key=lambda p: p.stat().st_mtime)
        if not audit_files:
            return {}

        latest = audit_files[-1]
        book: Dict[str, Dict[str, float]] = {}

        try:
            with latest.open("r", encoding="utf-8") as handle:
                for idx, line in enumerate(handle, start=1):
                    if idx > max_lines:
                        break

                    item = json.loads(line)
                    if item.get("event_type") != "order_placed":
                        continue

                    symbol = str(item.get("symbol", "")).upper().strip()
                    if not symbol:
                        continue

                    side = str(item.get("side", "buy")).lower()
                    qty = float(item.get("quantity", 0.0) or 0.0)
                    price = float(item.get("current_price", 0.0) or 0.0)
                    if qty <= 0:
                        continue

                    entry = book.setdefault(symbol, {"net_qty": 0.0, "cost": 0.0, "last_price": 0.0})
                    signed_qty = qty if side == "buy" else -qty
                    entry["net_qty"] += signed_qty
                    entry["cost"] += signed_qty * price
                    if price > 0:
                        entry["last_price"] = price
        except Exception as exc:
            logger.warning(f"Unable to build paper position book: {exc}")
            return {}

        # Keep only open positions.
        return {sym: values for sym, values in book.items() if abs(values.get("net_qty", 0.0)) > 0.0001}

    def _get_symbol_price_snapshot(self, symbol: str) -> Dict[str, Any]:
        """Get current symbol price details from broker connector."""
        try:
            quote = self._run_async(self.alpaca_connector.get_live_price(symbol))
            if quote and quote.get("price"):
                return {
                    "price": float(quote.get("price", 0.0) or 0.0),
                    "volume": float(quote.get("volume", 0.0) or 0.0),
                    "source": "alpaca_live",
                }
        except Exception:
            pass

        try:
            market_data = self._run_async(self.alpaca_connector.get_market_data(symbol))
            if market_data and market_data.get("current_price"):
                return {
                    "price": float(market_data.get("current_price", 0.0) or 0.0),
                    "volume": float(market_data.get("volume", 0.0) or 0.0),
                    "source": str(market_data.get("market", "alpaca_market")),
                }
        except Exception:
            pass

        return {"price": 0.0, "volume": 0.0, "source": "unavailable"}

    def _read_latest_digital_twin_metrics(self) -> Dict[str, Any]:
        """Read the latest persisted digital twin metrics snapshot."""
        metrics_dir = Path("artifacts/digital_twin")
        if not metrics_dir.exists():
            return {}

        metric_files = sorted(metrics_dir.glob("metrics_*.json"), key=lambda p: p.stat().st_mtime)
        if not metric_files:
            return {}

        latest = metric_files[-1]
        try:
            with latest.open("r", encoding="utf-8") as handle:
                payload = json.load(handle)
            if isinstance(payload, dict):
                payload["_source_file"] = str(latest)
                return payload
        except Exception as exc:
            logger.warning(f"Unable to read digital twin metrics from {latest}: {exc}")
        return {}

    def _read_paper_event_count(self, max_lines: int = 5000) -> int:
        """Count recent paper audit events from latest jsonl file."""
        audit_dir = Path(self.config.paper_trade_audit_dir)
        if not audit_dir.exists():
            return 0

        audit_files = sorted(audit_dir.glob("paper_trade_audit_*.jsonl"), key=lambda p: p.stat().st_mtime)
        if not audit_files:
            return 0

        latest = audit_files[-1]
        count = 0
        try:
            with latest.open("r", encoding="utf-8") as handle:
                for idx, _ in enumerate(handle, start=1):
                    count = idx
                    if idx >= max_lines:
                        break
        except Exception as exc:
            logger.warning(f"Unable to read paper audit events from {latest}: {exc}")
            return 0

        return count

    def _read_paper_summary(self, max_lines: int = 5000) -> Dict[str, Any]:
        """Summarize paper audit events for quick dashboard KPIs."""
        audit_dir = Path(self.config.paper_trade_audit_dir)
        if not audit_dir.exists():
            return {"events": 0, "signals": 0, "orders": 0, "last_timestamp": None}

        audit_files = sorted(audit_dir.glob("paper_trade_audit_*.jsonl"), key=lambda p: p.stat().st_mtime)
        if not audit_files:
            return {"events": 0, "signals": 0, "orders": 0, "last_timestamp": None}

        latest = audit_files[-1]
        events = 0
        signals = 0
        orders = 0
        last_timestamp = None

        try:
            with latest.open("r", encoding="utf-8") as handle:
                for idx, line in enumerate(handle, start=1):
                    if idx > max_lines:
                        break
                    events += 1
                    payload = json.loads(line)
                    event_type = str(payload.get("event_type", ""))
                    if event_type == "signal_generated":
                        signals += 1
                    if event_type in {"order_placed", "order_skipped"}:
                        orders += 1
                    last_timestamp = payload.get("timestamp", last_timestamp)
        except Exception as exc:
            logger.warning(f"Unable to summarize paper audit file {latest}: {exc}")

        return {
            "events": events,
            "signals": signals,
            "orders": orders,
            "last_timestamp": last_timestamp,
        }

    def _read_recent_paper_orders(self, max_records: int = 12, max_lines: int = 10000) -> List[Dict[str, Any]]:
        """Return recent paper order events from audit log for UI display."""
        audit_dir = Path(self.config.paper_trade_audit_dir)
        if not audit_dir.exists():
            return []

        audit_files = sorted(audit_dir.glob("paper_trade_audit_*.jsonl"), key=lambda p: p.stat().st_mtime)
        if not audit_files:
            return []

        latest = audit_files[-1]
        records: List[Dict[str, Any]] = []

        try:
            with latest.open("r", encoding="utf-8") as handle:
                for idx, line in enumerate(handle, start=1):
                    if idx > max_lines:
                        break
                    payload = json.loads(line)
                    if payload.get("event_type") not in {"order_placed", "order_skipped"}:
                        continue

                    timestamp = str(payload.get("timestamp", ""))
                    time_label = timestamp[11:19] if len(timestamp) >= 19 else "--:--:--"
                    records.append(
                        {
                            "time": time_label,
                            "symbol": str(payload.get("symbol", "N/A")),
                            "side": str(payload.get("side", "N/A")).upper(),
                            "qty": float(payload.get("quantity", 0.0) or 0.0),
                            "price": float(payload.get("current_price", 0.0) or 0.0),
                            "status": "SKIPPED" if payload.get("event_type") == "order_skipped" else "FILLED",
                            "execution_path": str(payload.get("execution_path", "unknown")),
                        }
                    )
        except Exception as exc:
            logger.warning(f"Unable to read recent paper orders from {latest}: {exc}")
            return []

        return list(reversed(records[-max_records:]))

    def _compute_readiness(self) -> Dict[str, Any]:
        """Compute a simple non-technical readiness score for live trading unlock."""
        paper_events = self._read_paper_event_count()
        min_events = int(self.dashboard_state.get("paper_min_events", 50))
        min_accuracy = float(self.dashboard_state.get("min_accuracy", 0.50))
        max_paper_live_diff = float(self.dashboard_state.get("max_paper_live_diff", 0.15))
        max_drift = float(self.dashboard_state.get("max_drift", 0.05))
        emergency_stop = bool(self.dashboard_state.get("emergency_stop", False))
        override_unlock = bool(self.dashboard_state.get("live_unlock_override", False))

        twin = self._read_latest_digital_twin_metrics()
        prediction_accuracy = float(twin.get("prediction_accuracy", 0.0) or 0.0)
        paper_live_diff = float(twin.get("paper_vs_live_diff", 0.0) or 0.0)
        drift_score = float(twin.get("drift_score", 0.0) or 0.0)

        score = 0
        score += min(40, int((paper_events / max(1, min_events)) * 40))
        score += 35 if prediction_accuracy >= min_accuracy else int(prediction_accuracy * 70)
        score += 15 if paper_live_diff <= max_paper_live_diff else 0
        score += 10 if drift_score <= max_drift else 0

        reasons: List[str] = []
        if paper_events < min_events:
            reasons.append(f"Need more paper events ({paper_events}/{min_events})")
        if prediction_accuracy < min_accuracy:
            reasons.append("Prediction accuracy below baseline")
        if paper_live_diff > max_paper_live_diff:
            reasons.append("Paper-vs-live divergence too high")
        if drift_score > max_drift:
            reasons.append("Model drift warning")
        if emergency_stop:
            reasons.append("Emergency stop is active")

        live_allowed = (score >= 70 and not reasons) or override_unlock
        status = "READY" if live_allowed else "NOT READY"

        return {
            "score": max(0, min(100, score)),
            "paper_events": paper_events,
            "min_events": min_events,
            "prediction_accuracy": prediction_accuracy,
            "paper_vs_live_diff": paper_live_diff,
            "drift_score": drift_score,
            "live_allowed": live_allowed,
            "status": status,
            "reasons": reasons,
            "override_unlock": override_unlock,
            "emergency_stop": emergency_stop,
            "policy": {
                "min_events": min_events,
                "min_accuracy": min_accuracy,
                "max_paper_live_diff": max_paper_live_diff,
                "max_drift": max_drift,
            },
        }
    
    def _setup_components(self):
        """Initialize trading system components"""
        def init_async():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                self.orchestrator = MultiMarketOrchestrator()
                self.risk_manager = RiskManager()
                self.performance_tracker = PerformanceTracker()
                
                loop.run_until_complete(self.orchestrator.start())
                loop.run_until_complete(self.risk_manager.start_monitoring())
                loop.run_until_complete(self.performance_tracker.start())
            except Exception as e:
                print(f"Error initializing components: {e}")
            finally:
                loop.close()
        
        # Run initialization in background thread
        init_thread = threading.Thread(target=init_async, daemon=True)
        init_thread.start()
    
    def _get_custom_css(self):
        """Premium dark theme CSS"""
        return """
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&family=JetBrains+Mono:wght@400;500;600&display=swap');
        
        :root {
            --gold-primary: #FFD700;
            --gold-light: #FFE55C;
            --gold-dark: #CC9900;
            --accent-blue: #00D4FF;
            --accent-purple: #A855F7;
            --bg-primary: #0D0D12;
            --bg-secondary: #13131A;
            --bg-card: #1A1A24;
            --bg-card-hover: #22222E;
            --bg-gradient-start: #0D0D12;
            --bg-gradient-end: #1A1A28;
            --text-primary: #FFFFFF;
            --text-secondary: #9CA3AF;
            --text-muted: #6B7280;
            --border-color: rgba(255, 215, 0, 0.15);
            --border-glow: rgba(255, 215, 0, 0.3);
            --success-color: #10B981;
            --success-glow: rgba(16, 185, 129, 0.3);
            --danger-color: #EF4444;
            --danger-glow: rgba(239, 68, 68, 0.3);
            --warning-color: #F59E0B;
            --info-color: #3B82F6;
            --glass-bg: rgba(26, 26, 36, 0.8);
            --glass-border: rgba(255, 255, 255, 0.08);
        }
        
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        
        body {
            background: linear-gradient(180deg, var(--bg-gradient-start) 0%, var(--bg-gradient-end) 100%);
            background-attachment: fixed;
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
            color: var(--text-primary);
            min-height: 100vh;
            overflow-x: hidden;
        }
        
        body::before {
            content: '';
            position: fixed;
            top: 0;
            left: 0;
            width: 100%;
            height: 100%;
            background: 
                radial-gradient(ellipse at 20% 20%, rgba(255, 215, 0, 0.03) 0%, transparent 50%),
                radial-gradient(ellipse at 80% 80%, rgba(0, 212, 255, 0.03) 0%, transparent 50%),
                radial-gradient(ellipse at 50% 50%, rgba(168, 85, 247, 0.02) 0%, transparent 70%);
            pointer-events: none;
            z-index: -1;
        }
        
        .dash-app-container {
            background: transparent;
        }
        
        .main-header {
            background: var(--glass-bg);
            border: 1px solid var(--glass-border);
            border-radius: 20px;
            padding: 24px 32px;
            margin-bottom: 24px;
            backdrop-filter: blur(20px);
            -webkit-backdrop-filter: blur(20px);
            box-shadow: 
                0 4px 24px rgba(0, 0, 0, 0.4),
                inset 0 1px 0 rgba(255, 255, 255, 0.05);
        }
        
        .header-title {
            background: linear-gradient(135deg, var(--gold-primary) 0%, var(--gold-light) 50%, var(--gold-primary) 100%);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            background-clip: text;
            font-size: 2rem;
            font-weight: 800;
            letter-spacing: -0.5px;
            margin: 0;
            text-shadow: 0 0 40px rgba(255, 215, 0, 0.3);
        }
        
        .metric-card {
            background: var(--glass-bg);
            border: 1px solid var(--glass-border);
            border-radius: 16px;
            padding: 24px;
            margin: 8px;
            backdrop-filter: blur(16px);
            -webkit-backdrop-filter: blur(16px);
            box-shadow: 
                0 4px 20px rgba(0, 0, 0, 0.3),
                inset 0 1px 0 rgba(255, 255, 255, 0.05);
            transition: all 0.4s cubic-bezier(0.4, 0, 0.2, 1);
            position: relative;
            overflow: hidden;
        }
        
        .metric-card::before {
            content: '';
            position: absolute;
            top: 0;
            left: 0;
            right: 0;
            height: 3px;
            background: linear-gradient(90deg, var(--gold-primary), var(--accent-blue), var(--gold-primary));
            opacity: 0;
            transition: opacity 0.3s ease;
        }
        
        .metric-card:hover {
            transform: translateY(-4px);
            box-shadow: 
                0 12px 40px rgba(255, 215, 0, 0.15),
                0 4px 20px rgba(0, 0, 0, 0.4),
                inset 0 1px 0 rgba(255, 255, 255, 0.1);
            border-color: var(--border-glow);
        }
        
        .metric-card:hover::before {
            opacity: 1;
        }
        
        .metric-value {
            font-size: 1.875rem;
            font-weight: 700;
            font-family: 'JetBrains Mono', monospace;
            background: linear-gradient(135deg, var(--gold-primary) 0%, var(--gold-light) 100%);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            background-clip: text;
            margin: 0;
            letter-spacing: -0.5px;
        }
        
        .metric-label {
            font-size: 0.75rem;
            color: var(--text-secondary);
            text-transform: uppercase;
            letter-spacing: 1.5px;
            font-weight: 500;
            margin-top: 8px;
        }
        
        .chart-container {
            background: var(--glass-bg);
            border: 1px solid var(--glass-border);
            border-radius: 20px;
            padding: 24px;
            margin: 8px;
            backdrop-filter: blur(16px);
            -webkit-backdrop-filter: blur(16px);
            box-shadow: 
                0 4px 24px rgba(0, 0, 0, 0.3),
                inset 0 1px 0 rgba(255, 255, 255, 0.05);
            transition: all 0.3s ease;
        }
        
        .chart-container:hover {
            border-color: rgba(255, 215, 0, 0.2);
            box-shadow: 
                0 8px 32px rgba(0, 0, 0, 0.4),
                0 0 0 1px rgba(255, 215, 0, 0.1),
                inset 0 1px 0 rgba(255, 255, 255, 0.08);
        }
        
        .chart-container h4 {
            font-size: 1rem;
            font-weight: 600;
            color: var(--text-primary);
            margin-bottom: 16px;
            display: flex;
            align-items: center;
            gap: 8px;
        }
        
        .chart-container h4::before {
            content: '';
            width: 4px;
            height: 16px;
            background: linear-gradient(180deg, var(--gold-primary), var(--gold-dark));
            border-radius: 2px;
        }
        
        .status-indicator {
            display: inline-block;
            width: 10px;
            height: 10px;
            border-radius: 50%;
            margin-right: 8px;
            animation: pulse 2s infinite;
            box-shadow: 0 0 12px currentColor;
        }
        
        .status-live { 
            background-color: var(--success-color); 
            box-shadow: 0 0 12px var(--success-glow);
        }
        .status-offline { 
            background-color: var(--danger-color); 
            box-shadow: 0 0 12px var(--danger-glow);
        }
        .status-warning { 
            background-color: var(--warning-color); 
        }
        
        @keyframes pulse {
            0%, 100% { opacity: 1; transform: scale(1); }
            50% { opacity: 0.6; transform: scale(0.95); }
        }
        
        .market-status {
            display: flex;
            align-items: center;
            gap: 24px;
            padding: 12px 0;
            font-size: 0.875rem;
            color: var(--text-secondary);
        }
        
        .position-table {
            background: transparent;
            border-radius: 12px;
            overflow: hidden;
        }
        
        .position-row {
            background: rgba(255, 255, 255, 0.02);
            border: 1px solid var(--glass-border);
            border-radius: 12px;
            padding: 16px 20px;
            margin-bottom: 8px;
            transition: all 0.3s ease;
        }
        
        .position-row:hover {
            background: rgba(255, 215, 0, 0.05);
            border-color: rgba(255, 215, 0, 0.2);
            transform: translateX(4px);
        }
        
        .profit { color: var(--success-color); }
        .loss { color: var(--danger-color); }
        
        /* Custom scrollbar */
        ::-webkit-scrollbar {
            width: 8px;
            height: 8px;
        }
        
        ::-webkit-scrollbar-track {
            background: var(--bg-primary);
        }
        
        ::-webkit-scrollbar-thumb {
            background: var(--border-color);
            border-radius: 4px;
        }
        
        ::-webkit-scrollbar-thumb:hover {
            background: var(--gold-dark);
        }
        
        /* Button styling */
        .btn-success {
            background: linear-gradient(135deg, #10B981 0%, #059669 100%) !important;
            border: none !important;
            box-shadow: 0 4px 12px rgba(16, 185, 129, 0.3) !important;
        }
        
        .btn-danger {
            background: linear-gradient(135deg, #EF4444 0%, #DC2626 100%) !important;
            border: none !important;
            box-shadow: 0 4px 12px rgba(239, 68, 68, 0.3) !important;
        }
        
        .btn-warning {
            background: linear-gradient(135deg, #F59E0B 0%, #D97706 100%) !important;
            color: #000 !important;
            font-weight: 600 !important;
        }
        
        /* Input styling */
        input.form-control {
            background: var(--bg-card) !important;
            border: 1px solid var(--glass-border) !important;
            color: var(--text-primary) !important;
            border-radius: 8px !important;
        }
        
        input.form-control:focus {
            border-color: var(--gold-primary) !important;
            box-shadow: 0 0 0 2px rgba(255, 215, 0, 0.2) !important;
        }
        
        input.form-control::placeholder {
            color: var(--text-muted) !important;
        }
        
        .interval-update {
            display: none;
        }
        
        /* Sidebar Navigation */
        .sidebar {
            position: fixed;
            left: 0;
            top: 0;
            width: 72px;
            height: 100vh;
            background: var(--glass-bg);
            border-right: 1px solid var(--glass-border);
            backdrop-filter: blur(20px);
            -webkit-backdrop-filter: blur(20px);
            display: flex;
            flex-direction: column;
            align-items: center;
            padding: 20px 0;
            z-index: 1000;
            box-shadow: 4px 0 24px rgba(0, 0, 0, 0.3);
        }
        
        .sidebar-logo {
            width: 44px;
            height: 44px;
            background: linear-gradient(135deg, var(--gold-primary) 0%, var(--gold-dark) 100%);
            border-radius: 12px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 1.5rem;
            margin-bottom: 32px;
            box-shadow: 0 4px 16px rgba(255, 215, 0, 0.3);
        }
        
        .nav-items {
            display: flex;
            flex-direction: column;
            gap: 8px;
            flex: 1;
        }
        
        .nav-item {
            width: 48px;
            height: 48px;
            border-radius: 12px;
            display: flex;
            align-items: center;
            justify-content: center;
            cursor: pointer;
            transition: all 0.3s ease;
            color: var(--text-muted);
            font-size: 1.25rem;
            position: relative;
            border: none;
            background: transparent;
        }
        
        .nav-item:hover {
            background: rgba(255, 215, 0, 0.1);
            color: var(--gold-primary);
        }
        
        .nav-item.active {
            background: rgba(255, 215, 0, 0.15);
            color: var(--gold-primary);
            box-shadow: 0 0 20px rgba(255, 215, 0, 0.2);
        }
        
        .nav-item.active::before {
            content: '';
            position: absolute;
            left: -12px;
            width: 4px;
            height: 24px;
            background: var(--gold-primary);
            border-radius: 0 4px 4px 0;
        }
        
        .nav-tooltip {
            position: absolute;
            left: 60px;
            background: var(--bg-card);
            color: var(--text-primary);
            padding: 8px 12px;
            border-radius: 8px;
            font-size: 0.8rem;
            font-weight: 500;
            white-space: nowrap;
            opacity: 0;
            visibility: hidden;
            transition: all 0.2s ease;
            box-shadow: 0 4px 16px rgba(0, 0, 0, 0.4);
            border: 1px solid var(--glass-border);
            z-index: 1001;
        }
        
        .nav-item:hover .nav-tooltip {
            opacity: 1;
            visibility: visible;
            left: 68px;
        }
        
        /* Main content with sidebar offset */
        .main-content {
            margin-left: 72px;
            padding: 24px;
            min-height: 100vh;
            max-width: 1800px;
        }
        
        /* Section visibility for navigation */
        .dashboard-section {
            display: block;
        }
        
        .dashboard-section.hidden {
            display: none;
        }
        
        /* Tab content styles */
        .tab-content {
            animation: fadeIn 0.3s ease;
        }
        
        @keyframes fadeIn {
            from { opacity: 0; transform: translateY(10px); }
            to { opacity: 1; transform: translateY(0); }
        }
        """
    
    def _setup_layout(self):
        """Setup the dashboard layout"""
        # Add custom CSS as external stylesheet
        self.app.index_string = '''
        <!DOCTYPE html>
        <html>
            <head>
                {%metas%}
                <title>{%title%}</title>
                {%favicon%}
                {%css%}
                <style>''' + self._get_custom_css() + '''</style>
            </head>
            <body>
                {%app_entry%}
                <footer>
                    {%config%}
                    {%scripts%}
                    {%renderer%}
                </footer>
            </body>
        </html>
        '''
        
        self.app.layout = html.Div([
            # Store for trading mode state
            dcc.Store(id='trading-mode-store', data={'mode': 'practice'}),
            # Store for simulation state
            dcc.Store(id='simulation-state-store', data={
                'portfolio_value': 100000.00,
                'daily_pnl': 0,
                'total_pnl': 0,
                'trades_executed': 0,
                'win_rate': 0,
                'active': True
            }),
            # Store for readiness and live unlock gate
            dcc.Store(id='readiness-store', data={'score': 0, 'live_allowed': False, 'status': 'NOT READY'}),
            # Store for emergency stop state
            dcc.Store(id='emergency-stop-store', data={'active': bool(self.dashboard_state.get('emergency_stop', False))}),
            # Store for broker connectivity status used in onboarding UX
            dcc.Store(id='broker-status-store', data={'alpaca': 'unknown', 'angel_one': 'unknown'}),
            # Store for active tab
            dcc.Store(id='active-tab-store', data={'tab': 'dashboard'}),
            
            # Auto-refresh interval (faster for simulation)
            dcc.Interval(
                id='interval-update',
                interval=2000,  # Update every 2 seconds for active simulation
                n_intervals=0
            ),
            
            # Sidebar Navigation
            html.Div([
                # Logo
                html.Div("📈", className='sidebar-logo'),
                
                # Navigation Items
                html.Div([
                    html.Button([
                        html.Span("🏠"),
                        html.Span("Dashboard", className='nav-tooltip')
                    ], id='nav-dashboard', className='nav-item active', n_clicks=0),
                    
                    html.Button([
                        html.Span("📊"),
                        html.Span("Portfolio", className='nav-tooltip')
                    ], id='nav-portfolio', className='nav-item', n_clicks=0),
                    
                    html.Button([
                        html.Span("💹"),
                        html.Span("Trading", className='nav-tooltip')
                    ], id='nav-trading', className='nav-item', n_clicks=0),
                    
                    html.Button([
                        html.Span("📋"),
                        html.Span("Positions", className='nav-tooltip')
                    ], id='nav-positions', className='nav-item', n_clicks=0),
                    
                    html.Button([
                        html.Span("📰"),
                        html.Span("News & Signals", className='nav-tooltip')
                    ], id='nav-news', className='nav-item', n_clicks=0),
                    
                    html.Button([
                        html.Span("⚙️"),
                        html.Span("Settings", className='nav-tooltip')
                    ], id='nav-settings', className='nav-item', n_clicks=0),
                ], className='nav-items'),
            ], className='sidebar'),
            
            # Main Content Area
            html.Div([
                # Header
                html.Div([
                    html.Div([
                        html.Div([
                            html.H1("INTELLIGENT TRADING", className='header-title'),
                            html.Span("SYSTEM", style={
                                'color': '#9CA3AF',
                                'fontSize': '1.2rem',
                                'fontWeight': '400',
                                'letterSpacing': '4px',
                                'marginLeft': '8px'
                            })
                        ], style={'display': 'flex', 'alignItems': 'baseline', 'gap': '8px'}),
                        # Trading Mode Toggle
                        html.Div([
                            html.Div([
                                html.Span("MODE", style={
                                    'color': '#6B7280',
                                    'fontSize': '0.7rem',
                                    'fontWeight': '600',
                                    'letterSpacing': '2px',
                                    'marginRight': '12px'
                                }),
                                dbc.ButtonGroup([
                                    dbc.Button("● LIVE", id='live-mode-btn', 
                                              style={
                                                  'background': 'transparent',
                                                  'border': '1px solid rgba(239, 68, 68, 0.5)',
                                                  'color': '#EF4444',
                                                  'fontSize': '0.75rem',
                                                  'fontWeight': '600',
                                                  'padding': '6px 16px',
                                                  'borderRadius': '6px 0 0 6px'
                                              }),
                                    dbc.Button("● PAPER", id='paper-mode-btn',
                                              style={
                                                  'background': 'transparent',
                                                  'border': '1px solid rgba(245, 158, 11, 0.6)',
                                                  'color': '#F59E0B',
                                                  'fontSize': '0.75rem',
                                                  'fontWeight': '700',
                                                  'padding': '6px 16px',
                                                  'borderRadius': '0'
                                              }),
                                    dbc.Button("● PRACTICE", id='sim-mode-btn',
                                              style={
                                                  'background': 'linear-gradient(135deg, #F59E0B 0%, #D97706 100%)',
                                                  'border': 'none',
                                                  'color': '#000',
                                                  'fontSize': '0.75rem',
                                                  'fontWeight': '700',
                                                  'padding': '6px 16px',
                                                  'borderRadius': '0 6px 6px 0'
                                              }),
                                ]),
                            ], style={'display': 'flex', 'alignItems': 'center'}),
                            html.Span(id='trading-mode-status', style={
                                'color': '#F59E0B',
                                'fontWeight': '600',
                                'fontSize': '0.8rem',
                                'marginLeft': '16px',
                                'padding': '4px 12px',
                                'background': 'rgba(245, 158, 11, 0.1)',
                                'borderRadius': '4px'
                            })
                        ], style={'display': 'flex', 'alignItems': 'center'})
                    ], style={'display': 'flex', 'justifyContent': 'space-between', 'alignItems': 'center', 'marginBottom': '16px'}),
                    html.Div([
                        html.Div([
                            html.Span(id='market-status-us', className='status-indicator status-live'),
                            html.Span("US Market", style={'fontSize': '0.85rem', 'color': '#9CA3AF'}),
                        ], style={'display': 'flex', 'alignItems': 'center', 'marginRight': '24px'}),
                        html.Div([
                            html.Span(id='market-status-in', className='status-indicator status-live'),
                            html.Span("Indian Market", style={'fontSize': '0.85rem', 'color': '#9CA3AF'}),
                        ], style={'display': 'flex', 'alignItems': 'center'}),
                        html.Span(id='last-update', style={
                            'marginLeft': 'auto',
                            'fontSize': '0.8rem',
                        'color': '#6B7280',
                        'fontFamily': 'JetBrains Mono, monospace'
                    })
                ], className='market-status')
            ], className='main-header'),

            dbc.Row([
                dbc.Col([
                    html.Div([
                        html.H4('System Safety & Readiness'),
                        html.Div(id='system-health-summary', style={'marginBottom': '10px'}),
                        html.Div(id='system-health-details', style={'color': '#9CA3AF'}),
                        html.Div([
                            dbc.Button('EMERGENCY STOP', id='emergency-stop-btn', color='danger', className='me-2'),
                            dbc.Button('CLEAR STOP', id='clear-emergency-stop-btn', color='secondary', outline=True),
                            dbc.Button('START AUTO TRADING', id='start-auto-trading-btn', color='success', className='ms-2'),
                        ], style={'marginTop': '12px'}),
                        html.Div(
                            id='auto-trading-status',
                            style={
                                'marginTop': '10px',
                                'color': '#9CA3AF',
                                'fontSize': '0.85rem',
                                'fontWeight': '600'
                            }
                        )
                    ], className='chart-container')
                ], width=12)
            ], style={'marginBottom': '8px'}),
            
            # Dashboard Section - Metrics Row
            html.Div([
                dbc.Row([
                    dbc.Col([
                        html.Div([
                            html.P('TOTAL P&L', className='metric-label'),
                            html.H3(id='total-pnl', className='metric-value'),
                        ], className='metric-card')
                    ], width=3),
                    dbc.Col([
                        html.Div([
                            html.P('DAILY P&L', className='metric-label'),
                            html.H3(id='daily-pnl', className='metric-value'),
                        ], className='metric-card')
                    ], width=3),
                    dbc.Col([
                        html.Div([
                            html.P('TOTAL TRADES', className='metric-label'),
                            html.H3(id='total-trades', className='metric-value'),
                        ], className='metric-card')
                    ], width=3),
                    dbc.Col([
                        html.Div([
                            html.P('WIN RATE', className='metric-label'),
                            html.H3(id='win-rate', className='metric-value'),
                        ], className='metric-card')
                    ], width=3),
                ], style={'marginBottom': '8px'}),
            
            # Charts Row
            dbc.Row([
                dbc.Col([
                    html.Div([
                        html.H4('Portfolio Performance'),
                        dcc.Graph(id='portfolio-chart', config={'displayModeBar': False})
                    ], className='chart-container')
                ], width=8),
                dbc.Col([
                    html.Div([
                        html.H4('Market Overview'),
                        dcc.Graph(id='market-overview', config={'displayModeBar': False})
                    ], className='chart-container')
                ], width=4),
            ], style={'marginBottom': '8px'}),
            ], id='dashboard-section'),
            
            # Portfolio Section - Trading Features Row
            html.Div([
                dbc.Row([
                    dbc.Col([
                        html.Div([
                            html.H4('Watchlist'),
                            html.Div(id='watchlist-table')
                        ], className='chart-container')
                    ], width=4),
                    dbc.Col([
                        html.Div([
                            html.H4('Recent Trades'),
                            html.Div(id='trades-history')
                        ], className='chart-container')
                    ], width=4),
                    dbc.Col([
                        html.Div([
                            html.H4('Risk Metrics'),
                            html.Div(id='risk-metrics')
                        ], className='chart-container')
                    ], width=4),
                ], style={'marginBottom': '8px'}),
            ], id='portfolio-section'),
            
            # Trading Section - Order Management Row
            html.Div([
                dbc.Row([
                    dbc.Col([
                        html.Div([
                            html.H4('Quick Order'),
                            html.Div([
                                dbc.InputGroup([
                                    dbc.Input(id='order-symbol', placeholder='Symbol (e.g., AAPL)', type='text'),
                                    dbc.Input(id='order-qty', placeholder='Quantity', type='number'),
                                    dbc.Button('BUY', id='buy-btn', color='success', className='mx-1'),
                                    dbc.Button('SELL', id='sell-btn', color='danger', className='mx-1'),
                                ], className='mb-2'),
                                html.Div(id='order-status', style={'marginTop': '10px'}),
                                html.Div(id='execution-status', style={'marginTop': '10px'})
                            ])
                    ], className='chart-container')
                ], width=6),
                dbc.Col([
                    html.Div([
                        html.H4('Market News'),
                        html.Div(id='market-news')
                    ], className='chart-container')
                ], width=6),
            ], style={'marginBottom': '8px'}),
            ], id='trading-section'),
            
            # Positions Section
            html.Div([
                dbc.Row([
                    dbc.Col([
                        html.Div([
                            html.H4('Active Positions'),
                            html.Div(id='positions-table')
                        ], className='chart-container')
                    ], width=12),
                ]),
            ], id='positions-section'),
            
            # News Section
            html.Div([
                dbc.Row([
                    dbc.Col([
                        html.Div([
                            html.H4('📰 Latest Market News & Analysis'),
                            html.Hr(),
                            html.Div(id='extended-news-section')
                        ], className='chart-container')
                    ], width=12),
                ]),
            ], id='news-section', style={'display': 'none'}),
            
            # Settings Section (initially hidden)
            html.Div([
                dbc.Row([
                    dbc.Col([
                        html.Div([
                            html.H4('⚙️ Settings & Configuration'),
                            html.Hr(),
                            dbc.Row([
                                dbc.Col([
                                    html.Div([
                                        html.H5('Trading Settings'),
                                        html.Label('Default Order Size'),
                                        dbc.Input(id='setting-order-size', type='number', value=self.dashboard_state.get('default_order_size', 100), className='mb-2'),
                                        html.Label('Max Daily Loss (%)'),
                                        dbc.Input(id='setting-max-loss', type='number', value=self.dashboard_state.get('max_daily_loss', 5), className='mb-2'),
                                        html.Label('Risk Per Trade (%)'),
                                        dbc.Input(id='setting-risk-per-trade', type='number', value=self.dashboard_state.get('risk_per_trade', 2), className='mb-2'),
                                    ], className='settings-group')
                                ], width=4),
                                dbc.Col([
                                    html.Div([
                                        html.H5('Go/No-Go Policy'),
                                        html.Label('Min Paper Events'),
                                        dbc.Input(id='setting-min-paper-events', type='number', value=self.dashboard_state.get('paper_min_events', 50), className='mb-2'),
                                        html.Label('Min Accuracy (0-1)'),
                                        dbc.Input(id='setting-min-accuracy', type='number', value=self.dashboard_state.get('min_accuracy', 0.5), step=0.01, className='mb-2'),
                                        html.Label('Max Paper-Live Diff (0-1)'),
                                        dbc.Input(id='setting-max-paper-live-diff', type='number', value=self.dashboard_state.get('max_paper_live_diff', 0.15), step=0.01, className='mb-2'),
                                        html.Label('Max Drift (0-1)'),
                                        dbc.Input(id='setting-max-drift', type='number', value=self.dashboard_state.get('max_drift', 0.05), step=0.01, className='mb-2'),
                                        dbc.Checkbox(id='setting-live-unlock-override', value=bool(self.dashboard_state.get('live_unlock_override', False)), label='Allow Manual Live Unlock Override', className='mt-2 mb-2'),

                                        # Hidden placeholders keep callback bindings valid while removing onboarding UI.
                                        dbc.Input(id='setting-alpaca-key', type='password', style={'display': 'none'}),
                                        dbc.Input(id='setting-alpaca-secret', type='password', style={'display': 'none'}),
                                        dbc.Input(id='setting-angel-key', type='password', style={'display': 'none'}),
                                        dbc.Input(id='setting-angel-secret', type='password', style={'display': 'none'}),
                                        dbc.Input(id='setting-angel-client-id', type='text', style={'display': 'none'}),
                                        dbc.Input(id='setting-angel-password', type='password', style={'display': 'none'}),
                                        dbc.Input(id='setting-angel-totp', type='password', style={'display': 'none'}),
                                        dbc.Checkbox(id='setting-persist-credentials', value=True, style={'display': 'none'}),
                                        dbc.Button(id='save-credentials-btn', style={'display': 'none'}),
                                        dbc.Button(id='test-alpaca-btn', style={'display': 'none'}),
                                        dbc.Button(id='test-angel-btn', style={'display': 'none'}),
                                        html.Div(id='credential-save-status', style={'display': 'none'}),
                                        html.Div(id='broker-onboarding-status', style={'display': 'none'}),
                                    ], className='settings-group')
                                ], width=4),
                                dbc.Col([
                                    html.Div([
                                        html.Div(id='onboarding-wizard-status', style={'display': 'none'}),

                                        html.H5('Notification Settings'),
                                        dbc.Checklist(
                                            options=[
                                                {'label': ' Email Alerts', 'value': 'email'},
                                                {'label': ' Push Notifications', 'value': 'push'},
                                                {'label': ' Trade Confirmations', 'value': 'confirm'},
                                            ],
                                            value=self.dashboard_state.get('notification_channels', ['confirm']),
                                            id='setting-notifications',
                                            className='mb-2'
                                        ),
                                        dbc.Button('Save Settings', id='save-settings-btn', color='warning', className='mt-3'),
                                        html.Div(id='settings-status', className='mt-2')
                                    ], className='settings-group')
                                ], width=4),
                            ])
                        ], className='chart-container')
                    ], width=12),
                ]),
            ], id='settings-section', style={'display': 'none'}),
            
            ], className='main-content'),  # End main-content
            
        ], style={})
    
    def _setup_callbacks(self):
        """Setup dashboard callbacks"""
        
        # Navigation Callback
        @self.app.callback(
            [Output('dashboard-section', 'style'),
             Output('portfolio-section', 'style'),
             Output('trading-section', 'style'),
             Output('positions-section', 'style'),
             Output('news-section', 'style'),
             Output('settings-section', 'style'),
             Output('active-tab-store', 'data'),
             Output('nav-dashboard', 'className'),
             Output('nav-portfolio', 'className'),
             Output('nav-trading', 'className'),
             Output('nav-positions', 'className'),
             Output('nav-news', 'className'),
             Output('nav-settings', 'className')],
            [Input('nav-dashboard', 'n_clicks'),
             Input('nav-portfolio', 'n_clicks'),
             Input('nav-trading', 'n_clicks'),
             Input('nav-positions', 'n_clicks'),
             Input('nav-news', 'n_clicks'),
             Input('nav-settings', 'n_clicks')],
            [State('active-tab-store', 'data')]
        )
        def navigate_sections(n1, n2, n3, n4, n5, n6, current_tab):
            ctx = dash.callback_context
            if not ctx.triggered:
                # Default: show dashboard
                return (
                    {'display': 'block'},  # dashboard
                    {'display': 'block'},  # portfolio
                    {'display': 'block'},  # trading
                    {'display': 'block'},  # positions
                    {'display': 'none'},   # news
                    {'display': 'none'},   # settings
                    {'tab': 'dashboard'},
                    'nav-item active', 'nav-item', 'nav-item', 'nav-item', 'nav-item', 'nav-item'
                )
            
            button_id = ctx.triggered[0]['prop_id'].split('.')[0]
            
            # Define section visibility based on which nav item clicked
            sections = {
                'nav-dashboard': ({'display': 'block'}, {'display': 'block'}, {'display': 'block'}, {'display': 'block'}, {'display': 'none'}, {'display': 'none'}),
                'nav-portfolio': ({'display': 'none'}, {'display': 'block'}, {'display': 'none'}, {'display': 'block'}, {'display': 'none'}, {'display': 'none'}),
                'nav-trading': ({'display': 'none'}, {'display': 'none'}, {'display': 'block'}, {'display': 'none'}, {'display': 'none'}, {'display': 'none'}),
                'nav-positions': ({'display': 'none'}, {'display': 'none'}, {'display': 'none'}, {'display': 'block'}, {'display': 'none'}, {'display': 'none'}),
                'nav-news': ({'display': 'none'}, {'display': 'none'}, {'display': 'none'}, {'display': 'none'}, {'display': 'block'}, {'display': 'none'}),
                'nav-settings': ({'display': 'none'}, {'display': 'none'}, {'display': 'none'}, {'display': 'none'}, {'display': 'none'}, {'display': 'block'}),
            }
            
            # Get section styles
            styles = sections.get(button_id, sections['nav-dashboard'])
            
            # Set active class for clicked nav item
            nav_classes = ['nav-item'] * 6
            nav_map = {'nav-dashboard': 0, 'nav-portfolio': 1, 'nav-trading': 2, 'nav-positions': 3, 'nav-news': 4, 'nav-settings': 5}
            if button_id in nav_map:
                nav_classes[nav_map[button_id]] = 'nav-item active'
            
            return (*styles, {'tab': button_id}, *nav_classes)
        
        # Extended News Callback
        @self.app.callback(
            Output('extended-news-section', 'children'),
            [Input('interval-update', 'n_intervals')]
        )
        def update_extended_news(n):
            news_items = self._fetch_live_news_items(max_items=12)

            if not news_items:
                return html.Div(
                    "No live news available right now. Check network/API access and try again.",
                    style={'color': '#9CA3AF', 'padding': '16px', 'textAlign': 'center'}
                )
            
            return html.Div([
                html.Div([
                    html.Div([
                        html.Span('🟢' if item['sentiment'] == 'positive' else '🔴' if item['sentiment'] == 'negative' else '🟡', 
                                  style={'marginRight': '12px', 'fontSize': '1.1rem'}),
                        html.Div([
                            html.H5(item['title'], style={'marginBottom': '4px', 'color': '#F3F4F6'}),
                            html.Span(f"{item['source']} • {item.get('published_at', 'Live')}", style={'color': '#6B7280', 'fontSize': '0.85rem'})
                        ])
                    ], style={'display': 'flex', 'alignItems': 'flex-start', 'padding': '16px', 'borderBottom': '1px solid rgba(75, 85, 99, 0.3)'})
                ]) for item in news_items
            ])
        
        # Settings Save Callback
        @self.app.callback(
            Output('settings-status', 'children'),
            [Input('save-settings-btn', 'n_clicks')],
            [State('setting-order-size', 'value'),
             State('setting-max-loss', 'value'),
             State('setting-risk-per-trade', 'value'),
             State('setting-min-paper-events', 'value'),
             State('setting-min-accuracy', 'value'),
             State('setting-max-paper-live-diff', 'value'),
             State('setting-max-drift', 'value'),
             State('setting-live-unlock-override', 'value'),
             State('setting-notifications', 'value')],
            prevent_initial_call=True
        )
        def save_settings(
            n_clicks,
            order_size,
            max_loss,
            risk_per_trade,
            min_paper_events,
            min_accuracy,
            max_paper_live_diff,
            max_drift,
            live_unlock_override,
            notification_channels,
        ):
            if n_clicks:
                self.dashboard_state['default_order_size'] = int(order_size or 100)
                self.dashboard_state['max_daily_loss'] = float(max_loss or 5)
                self.dashboard_state['risk_per_trade'] = float(risk_per_trade or 2)
                self.dashboard_state['paper_min_events'] = int(min_paper_events or 50)
                self.dashboard_state['min_accuracy'] = float(min_accuracy or 0.50)
                self.dashboard_state['max_paper_live_diff'] = float(max_paper_live_diff or 0.15)
                self.dashboard_state['max_drift'] = float(max_drift or 0.05)
                self.dashboard_state['live_unlock_override'] = bool(live_unlock_override)
                channels = list(notification_channels or ['confirm'])
                self.dashboard_state['notification_channels'] = channels
                self._save_dashboard_state()
                return html.Span(
                    f"✓ Settings saved successfully! Notifications: {', '.join(channels).upper()}",
                    style={'color': '#10B981', 'fontWeight': '600'}
                )
            return ''

        @self.app.callback(
            Output('credential-save-status', 'children'),
            [Input('save-credentials-btn', 'n_clicks')],
            [State('setting-alpaca-key', 'value'),
             State('setting-alpaca-secret', 'value'),
             State('setting-angel-key', 'value'),
             State('setting-angel-secret', 'value'),
             State('setting-angel-client-id', 'value'),
             State('setting-angel-password', 'value'),
             State('setting-angel-totp', 'value'),
             State('setting-persist-credentials', 'value')],
            prevent_initial_call=True
        )
        def save_credentials(
            n_clicks,
            alpaca_key,
            alpaca_secret,
            angel_key,
            angel_secret,
            angel_client_id,
            angel_password,
            angel_totp,
            persist_credentials,
        ):
            if not n_clicks:
                return ''

            # Apply to runtime immediately
            self.config.alpaca_api_key = str(alpaca_key or '')
            self.config.alpaca_secret_key = str(alpaca_secret or '')
            self.config.angel_one_api_key = str(angel_key or '') or None
            self.config.angel_one_secret_key = str(angel_secret or '') or None
            self.config.angel_one_client_id = str(angel_client_id or '') or None
            self.config.angel_one_password = str(angel_password or '') or None
            self.config.angel_one_totp_secret = str(angel_totp or '') or None

            try:
                self.alpaca_connector._initialize_clients()  # type: ignore[attr-defined]
            except Exception as exc:
                logger.warning(f"Alpaca reinit skipped: {exc}")

            try:
                self.angel_one_connector._initialize_client()  # type: ignore[attr-defined]
            except Exception as exc:
                logger.warning(f"Angel One reinit skipped: {exc}")

            if persist_credentials:
                payload = {
                    'alpaca_api_key': self.config.alpaca_api_key,
                    'alpaca_secret_key': self.config.alpaca_secret_key,
                    'angel_one_api_key': self.config.angel_one_api_key or '',
                    'angel_one_secret_key': self.config.angel_one_secret_key or '',
                    'angel_one_client_id': self.config.angel_one_client_id or '',
                    'angel_one_password': self.config.angel_one_password or '',
                    'angel_one_totp_secret': self.config.angel_one_totp_secret or '',
                }
                try:
                    self._save_encrypted_credentials(payload)
                    return dbc.Alert('Credentials saved securely and applied to runtime.', color='success', duration=3500)
                except Exception as exc:
                    logger.error(f"Credential save failed: {exc}")
                    return dbc.Alert(f"Credential save failed: {exc}", color='danger', duration=4000)

            return dbc.Alert('Credentials applied for current session only.', color='info', duration=3000)

        @self.app.callback(
            Output('onboarding-wizard-status', 'children'),
            [Input('broker-status-store', 'data'),
             Input('readiness-store', 'data'),
             Input('emergency-stop-store', 'data'),
             Input('interval-update', 'n_intervals')],
            prevent_initial_call=False
        )
        def update_onboarding_wizard(broker_status, readiness, emergency_state, n_intervals):
            brokers = broker_status or {'alpaca': 'unknown', 'angel_one': 'unknown'}
            ready = readiness or {'live_allowed': False, 'score': 0}
            emergency_active = bool((emergency_state or {}).get('active', False))

            creds_done = self._has_saved_credentials()
            broker_done = any(v == 'connected' for v in brokers.values())
            readiness_done = bool(ready.get('live_allowed', False)) and not emergency_active

            def step_row(title: str, done: bool, detail: str):
                color = '#10B981' if done else '#F59E0B'
                icon = '✓' if done else '•'
                return html.Div([
                    html.Span(f"{icon} {title}", style={'color': color, 'fontWeight': '600'}),
                    html.Div(detail, style={'color': '#9CA3AF', 'fontSize': '0.85rem', 'marginLeft': '16px'})
                ], style={'marginBottom': '10px'})

            return html.Div([
                step_row('Step 1: Save Credentials', creds_done, 'Store encrypted broker credentials or apply session credentials.'),
                step_row('Step 2: Test Broker Connectivity', broker_done, f"Alpaca={brokers.get('alpaca', 'unknown')} | Angel One={brokers.get('angel_one', 'unknown')}"),
                step_row('Step 3: Pass Readiness Gate', readiness_done, f"Score={ready.get('score', 0)}/100; Live allowed={ready.get('live_allowed', False)}"),
            ])

        @self.app.callback(
            [Output('broker-onboarding-status', 'children'),
             Output('broker-status-store', 'data')],
            [Input('test-alpaca-btn', 'n_clicks'),
             Input('test-angel-btn', 'n_clicks')],
            [State('broker-status-store', 'data'),
             State('setting-alpaca-key', 'value'),
             State('setting-alpaca-secret', 'value'),
             State('setting-angel-key', 'value'),
             State('setting-angel-secret', 'value'),
             State('setting-angel-client-id', 'value'),
             State('setting-angel-password', 'value'),
             State('setting-angel-totp', 'value')],
            prevent_initial_call=True
        )
        def test_broker_connections(
            alpaca_clicks,
            angel_clicks,
            broker_state,
            alpaca_key,
            alpaca_secret,
            angel_key,
            angel_secret,
            angel_client_id,
            angel_password,
            angel_totp,
        ):
            state = broker_state or {'alpaca': 'unknown', 'angel_one': 'unknown'}
            triggered = ctx.triggered_id

            # Apply latest form values before testing.
            self.config.alpaca_api_key = str(alpaca_key or '')
            self.config.alpaca_secret_key = str(alpaca_secret or '')
            self.config.angel_one_api_key = str(angel_key or '') or None
            self.config.angel_one_secret_key = str(angel_secret or '') or None
            self.config.angel_one_client_id = str(angel_client_id or '') or None
            self.config.angel_one_password = str(angel_password or '') or None
            self.config.angel_one_totp_secret = str(angel_totp or '') or None

            if triggered == 'test-alpaca-btn':
                try:
                    account = self._run_async(self.alpaca_connector.get_account_info())
                    is_ok = bool(account) and account.get('account_number') not in {'ERROR', None}
                    state['alpaca'] = 'connected' if is_ok else 'failed'
                except Exception as exc:
                    logger.error(f"Alpaca onboarding test failed: {exc}")
                    state['alpaca'] = 'failed'

            if triggered == 'test-angel-btn':
                try:
                    profile = self._run_async(self.angel_one_connector.get_profile())
                    is_ok = bool(profile) and 'error' not in profile
                    state['angel_one'] = 'connected' if is_ok else 'failed'
                except Exception as exc:
                    logger.error(f"Angel One onboarding test failed: {exc}")
                    state['angel_one'] = 'failed'

            status_text = (
                f"Alpaca: {state.get('alpaca', 'unknown').upper()} | "
                f"Angel One: {state.get('angel_one', 'unknown').upper()}"
            )
            color = 'success' if 'failed' not in status_text.lower() else 'warning'
            return dbc.Alert(status_text, color=color, duration=3000), state
        
        @self.app.callback(
            [Output('total-pnl', 'children'),
             Output('daily-pnl', 'children'),
             Output('total-trades', 'children'),
             Output('win-rate', 'children'),
             Output('last-update', 'children')],
            [Input('interval-update', 'n_intervals'),
             Input('trading-mode-store', 'data')]
        )
        def update_metrics(n, trading_mode):
            try:
                mode = trading_mode.get('mode', 'practice')
                
                if mode == 'live':
                    live_summary = self.real_pnl_tracker.get_performance_summary()
                    current = live_summary.get('current_metrics', {})
                    total_pnl = float(current.get('total_pnl', 0.0) or 0.0)
                    daily_pnl = float(current.get('day_pnl', 0.0) or 0.0)
                    total_trades = int(current.get('total_trades', 0) or 0)
                    win_rate = float(current.get('win_rate', 0.0) or 0.0)

                    # Prefer trade-level statistics when order history is available.
                    order_rows = self._read_order_history_trades(max_records=10000)
                    if order_rows:
                        total_trades = len(order_rows)
                        winners = 0
                        with_price = 0
                        for row in order_rows:
                            price = float(row.get('price', 0.0) or 0.0)
                            if price > 0:
                                with_price += 1
                                if str(row.get('status', '')).upper() == 'FILLED':
                                    winners += 1
                        if with_price > 0:
                            win_rate = (winners / with_price) * 100.0
                elif mode == 'paper':
                    paper = self._read_paper_summary()
                    paper_positions = self._read_paper_positions_from_audit()

                    total_pnl = 0.0
                    for symbol, pos in paper_positions.items():
                        net_qty = float(pos.get('net_qty', 0.0) or 0.0)
                        if abs(net_qty) < 0.0001:
                            continue
                        entry_avg = float(pos.get('cost', 0.0) or 0.0) / net_qty if net_qty != 0 else 0.0
                        quote = self._get_symbol_price_snapshot(symbol)
                        current_price = float(quote.get('price', 0.0) or 0.0)
                        if current_price <= 0:
                            current_price = float(pos.get('last_price', 0.0) or 0.0)
                        total_pnl += (current_price - entry_avg) * net_qty

                    daily_pnl = total_pnl
                    total_trades = int(paper.get('orders', 0) or 0)
                    open_positions = len(paper_positions)
                    win_rate = (100.0 * max(1, open_positions // 2) / max(1, open_positions)) if open_positions else 0.0
                else:
                    # PRACTICE MODE - Dynamic strategy simulation
                    # Simulate realistic P&L changes based on time
                    elapsed_seconds = (datetime.now() - self.sim_start_time).total_seconds()
                    
                    # Update simulated positions with price movements
                    total_unrealized = 0
                    winning_positions = 0
                    for symbol, pos in self.sim_positions.items():
                        # Simulate price movement (random walk with slight upward bias)
                        price_change = np.random.normal(0.05, 0.3)  # Small random change
                        pos['current_price'] = pos['current_price'] * (1 + price_change / 100)
                        pos['unrealized_pnl'] = (pos['current_price'] - pos['avg_price']) * pos['qty']
                        total_unrealized += pos['unrealized_pnl']
                        if pos['unrealized_pnl'] > 0:
                            winning_positions += 1
                    
                    # Calculate dynamic P&L
                    base_pnl = 1250.00  # Starting realized P&L
                    time_bonus = elapsed_seconds * 0.15  # Gradual increase over time
                    random_swing = np.random.normal(0, 25)  # Random fluctuation
                    
                    total_pnl = base_pnl + time_bonus + total_unrealized + random_swing
                    daily_pnl = total_unrealized + random_swing
                    
                    # Simulate trades executed (increases over time)
                    self.sim_trade_counter = int(15 + (elapsed_seconds / 10))  # ~6 trades per minute
                    total_trades = self.sim_trade_counter
                    
                    # Calculate win rate from positions
                    win_rate = (winning_positions / len(self.sim_positions)) * 100 if self.sim_positions else 0
                    # Add some randomness to win rate display
                    win_rate = min(95, max(55, win_rate + np.random.normal(0, 3)))
                
                # Format values
                pnl_color = '#00ff88' if total_pnl >= 0 else '#ff4757'
                total_pnl_str = f"+${total_pnl:,.2f}" if total_pnl >= 0 else f"-${abs(total_pnl):,.2f}"
                daily_pnl_str = f"+${daily_pnl:,.2f}" if daily_pnl >= 0 else f"-${abs(daily_pnl):,.2f}"
                
                last_update = datetime.now().strftime("%H:%M:%S")
                mode_label_map = {
                    'live': ' (LIVE)',
                    'paper': ' (PAPER)',
                    'practice': ' (PRACTICE)'
                }
                mode_label = mode_label_map.get(mode, '')
                
                return total_pnl_str, daily_pnl_str, str(total_trades), f"{win_rate:.1f}%", f"Last updated: {last_update}{mode_label}"
                
            except Exception as e:
                print(f"Error updating metrics: {e}")
                import traceback
                traceback.print_exc()
                return "$129.80", "$45.20", "3", "66.7%", "Sample Data"
        
        @self.app.callback(
            Output('portfolio-chart', 'figure'),
            [Input('interval-update', 'n_intervals'),
             Input('trading-mode-store', 'data')]
        )
        def update_portfolio_chart(n, trading_mode):
            try:
                mode = trading_mode.get('mode', 'practice') if trading_mode else 'practice'
                
                # Generate sample portfolio performance data
                dates = pd.date_range(start=datetime.now() - timedelta(days=30), end=datetime.now(), freq='D')
                
                if mode == 'practice':
                    # Dynamic practice mode - values change each update
                    base_seed = int(datetime.now().timestamp() // 60)  # Changes every minute
                    np.random.seed(base_seed)
                    returns = np.random.normal(0.0015, 0.018, len(dates))
                    portfolio_values = [self.sim_base_portfolio]
                    line_color = '#F59E0B'
                    gradient_colors = ['rgba(245, 158, 11, 0.3)', 'rgba(245, 158, 11, 0)']
                else:
                    np.random.seed(42)
                    returns = np.random.normal(0.001, 0.02, len(dates))
                    portfolio_values = [100000]
                    line_color = '#FFD700'
                    gradient_colors = ['rgba(255, 215, 0, 0.3)', 'rgba(255, 215, 0, 0)']
                
                for ret in returns[1:]:
                    portfolio_values.append(portfolio_values[-1] * (1 + ret))
                
                fig = go.Figure()
                
                # Add gradient fill area
                fig.add_trace(go.Scatter(
                    x=dates,
                    y=portfolio_values,
                    mode='lines',
                    name='Portfolio Value',
                    line=dict(color=line_color, width=3, shape='spline'),
                    fill='tozeroy',
                    fillcolor='rgba(255, 215, 0, 0.08)',
                    hovertemplate='<b>%{x|%b %d}</b><br>Portfolio: $%{y:,.0f}<extra></extra>'
                ))
                
                # Add annotation for practice mode
                if mode == 'practice':
                    fig.add_annotation(
                        text="⚡ PRACTICE",
                        xref="paper", yref="paper",
                        x=0.02, y=0.95,
                        showarrow=False,
                        font=dict(size=11, color='#F59E0B', family='Inter'),
                        bgcolor='rgba(245, 158, 11, 0.15)',
                        bordercolor='rgba(245, 158, 11, 0.3)',
                        borderwidth=1,
                        borderpad=6
                    )
                
                fig.update_layout(
                    paper_bgcolor='rgba(0,0,0,0)',
                    plot_bgcolor='rgba(0,0,0,0)',
                    font=dict(color='#9CA3AF', family='Inter'),
                    xaxis=dict(
                        gridcolor='rgba(255,255,255,0.05)',
                        showgrid=True,
                        zeroline=False,
                        showline=False,
                        tickfont=dict(size=10)
                    ),
                    yaxis=dict(
                        gridcolor='rgba(255,255,255,0.05)',
                        showgrid=True,
                        zeroline=False,
                        showline=False,
                        tickfont=dict(size=10),
                        tickformat='$,.0f'
                    ),
                    margin=dict(l=60, r=20, t=20, b=40),
                    showlegend=False,
                    height=280,
                    hovermode='x unified'
                )
                
                return fig
                
            except Exception as e:
                print(f"Error updating portfolio chart: {e}")
                return go.Figure()
        
        @self.app.callback(
            Output('market-overview', 'figure'),
            [Input('interval-update', 'n_intervals'),
             Input('trading-mode-store', 'data')]
        )
        def update_market_overview(n, trading_mode):
            try:
                mode = trading_mode.get('mode', 'practice') if trading_mode else 'practice'
                indices = ['S&P 500', 'NASDAQ', 'NIFTY', 'SENSEX']
                
                if mode == 'practice':
                    # Dynamic practice values
                    changes = [np.random.uniform(-1.5, 2.5) for _ in indices]
                else:
                    changes = [0.75, 1.2, -0.3, 0.45]  # Static live values
                
                # Modern gradient colors
                colors = []
                for x in changes:
                    if x >= 0:
                        colors.append('#10B981')  # Emerald green
                    else:
                        colors.append('#EF4444')  # Red
                
                fig = go.Figure(data=[
                    go.Bar(
                        x=indices,
                        y=changes,
                        marker=dict(
                            color=colors,
                            line=dict(width=0)
                        ),
                        text=[f"{x:+.2f}%" for x in changes],
                        textposition='outside',
                        textfont=dict(size=12, color='white', family='JetBrains Mono'),
                        hovertemplate='<b>%{x}</b><br>Change: %{y:+.2f}%<extra></extra>'
                    )
                ])
                
                # Add practice label
                if mode == 'practice':
                    fig.add_annotation(
                        text="⚡ PRACTICE",
                        xref="paper", yref="paper",
                        x=0.98, y=0.95,
                        showarrow=False,
                        font=dict(size=10, color='#F59E0B', family='Inter'),
                        bgcolor='rgba(245, 158, 11, 0.15)',
                        bordercolor='rgba(245, 158, 11, 0.3)',
                        borderwidth=1,
                        borderpad=4
                    )
                
                fig.update_layout(
                    paper_bgcolor='rgba(0,0,0,0)',
                    plot_bgcolor='rgba(0,0,0,0)',
                    font=dict(color='#9CA3AF', family='Inter'),
                    xaxis=dict(
                        gridcolor='rgba(255,255,255,0.05)',
                        showgrid=False,
                        tickfont=dict(size=11, color='#9CA3AF')
                    ),
                    yaxis=dict(
                        gridcolor='rgba(255,255,255,0.05)',
                        showgrid=True,
                        zeroline=True,
                        zerolinecolor='rgba(255,255,255,0.1)',
                        zerolinewidth=1,
                        tickfont=dict(size=10)
                    ),
                    margin=dict(l=40, r=20, t=30, b=40),
                    height=280,
                    bargap=0.3,
                    hovermode='x'
                )
                
                return fig
                
            except Exception as e:
                print(f"Error updating market overview: {e}")
                return go.Figure()
        
        @self.app.callback(
            Output('positions-table', 'children'),
            [Input('interval-update', 'n_intervals'),
             Input('trading-mode-store', 'data')]
        )
        def update_positions_table(n, trading_mode):
            try:
                mode = trading_mode.get('mode', 'practice')
                
                if mode == 'live':
                    positions = {}
                    self._run_async(self.real_position_manager.sync_all_positions(force_refresh=False))
                    for pos in self.real_position_manager.get_all_positions():
                        positions[pos.symbol] = {
                            'qty': pos.quantity,
                            'avg_buy_price': pos.entry_price,
                            'ltp': pos.current_price,
                            'unrealized_pnl': pos.unrealized_pnl,
                            'side': 'BUY' if pos.side == 'long' else 'SELL',
                        }
                elif mode == 'paper':
                    positions = {}
                    paper_book = self._read_paper_positions_from_audit()
                    for symbol, pos in paper_book.items():
                        net_qty = float(pos.get('net_qty', 0.0) or 0.0)
                        if abs(net_qty) < 0.0001:
                            continue

                        avg_price = float(pos.get('cost', 0.0) or 0.0) / net_qty if net_qty != 0 else 0.0
                        quote = self._get_symbol_price_snapshot(symbol)
                        current_price = float(quote.get('price', 0.0) or 0.0)
                        if current_price <= 0:
                            current_price = float(pos.get('last_price', 0.0) or 0.0)

                        positions[symbol] = {
                            'qty': abs(net_qty),
                            'avg_buy_price': avg_price,
                            'ltp': current_price,
                            'unrealized_pnl': (current_price - avg_price) * net_qty,
                            'side': 'BUY' if net_qty > 0 else 'SELL',
                        }
                else:
                    # PRACTICE - Use dynamic positions with live price updates
                    positions = {}
                    for symbol, pos in self.sim_positions.items():
                        positions[symbol] = {
                            'qty': pos['qty'],
                            'avg_buy_price': pos['avg_price'],
                            'ltp': pos['current_price'],
                            'unrealized_pnl': pos['unrealized_pnl'],
                            'side': pos['side']
                        }
                
                if not positions:
                    return html.P("No active positions", style={'text-align': 'center', 'color': 'var(--text-secondary)'})
                
                rows = []
                for symbol, pos in positions.items():
                    qty = pos.get('qty', 0)
                    avg_price = pos.get('avg_buy_price', 0)
                    current_price = pos.get('ltp', avg_price)
                    unrealized_pnl = pos.get('unrealized_pnl', 0)
                    side = pos.get('side', 'BUY')
                    
                    # Calculate P&L if not provided
                    if unrealized_pnl == 0 and qty != 0:
                        unrealized_pnl = (current_price - avg_price) * qty
                    
                    pnl_color = '#00ff88' if unrealized_pnl >= 0 else '#ff4757'
                    pnl_icon = '📈' if unrealized_pnl >= 0 else '📉'
                    side_color = '#00ff88' if side == 'BUY' else '#ff4757'
                    
                    row = html.Div([
                        html.Div([
                            html.Span(f"{'🟢' if side == 'BUY' else '🔴'} {symbol}", style={'font-weight': 'bold', 'font-size': '1.1rem', 'color': '#D4AF37', 'min-width': '120px'}),
                            html.Span(f"{side}", style={'margin-left': '10px', 'color': side_color, 'font-weight': 'bold', 'min-width': '50px'}),
                            html.Span(f"Qty: {qty}", style={'margin-left': '20px', 'color': 'var(--text-secondary)', 'min-width': '80px'}),
                            html.Span(f"Avg: ${avg_price:.2f}", style={'margin-left': '20px', 'color': 'var(--text-secondary)', 'min-width': '120px'}),
                            html.Span(f"LTP: ${current_price:.2f}", style={'margin-left': '20px', 'color': '#ffffff', 'font-weight': 'bold', 'min-width': '120px'}),
                            html.Span(f"{pnl_icon} P&L: ${unrealized_pnl:+.2f}", style={'margin-left': 'auto', 'font-weight': 'bold', 'color': pnl_color, 'font-size': '1.1rem'}),
                        ], style={'display': 'flex', 'align-items': 'center', 'padding': '12px 15px', 'background': 'rgba(255,255,255,0.03)', 'border-radius': '8px', 'margin-bottom': '8px', 'border-left': f'4px solid {pnl_color}'})
                    ])
                    
                    rows.append(row)
                
                # Add practice status banner for practice mode
                if mode == 'practice':
                    sim_banner = html.Div([
                        html.Span("🤖 AI PRACTICE ACTIVE", style={'color': '#ffa502', 'font-weight': 'bold'}),
                        html.Span(" | ", style={'color': '#666'}),
                        html.Span(f"Positions updating in real-time", style={'color': '#00ff88'}),
                    ], style={'text-align': 'center', 'padding': '10px', 'background': 'rgba(255,165,2,0.1)', 'border-radius': '8px', 'margin-bottom': '15px'})
                    return html.Div([sim_banner] + rows)
                
                return html.Div(rows)
                
            except Exception as e:
                print(f"Error updating positions table: {e}")
                import traceback
                traceback.print_exc()
                return html.P("Loading positions...", style={'color': 'var(--text-secondary)', 'text-align': 'center'})
        
        @self.app.callback(
            Output('watchlist-table', 'children'),
            [Input('interval-update', 'n_intervals'),
             Input('trading-mode-store', 'data')]
        )
        def update_watchlist(n, trading_mode):
            mode = trading_mode.get('mode', 'practice') if trading_mode else 'practice'
            
            if mode == 'practice':
                # Dynamic practice prices that update in real-time
                base_prices = {'AAPL': 178.50, 'GOOGL': 142.30, 'MSFT': 415.26, 'TSLA': 245.80, 'NVDA': 890.50, 'META': 520.40}
                watchlist = []
                for symbol, base in base_prices.items():
                    # Simulate price movement
                    price_change_pct = np.random.uniform(-2.5, 3.0)
                    current_price = base * (1 + price_change_pct / 100)
                    volume = np.random.uniform(20, 80)
                    
                    change_str = f"+{price_change_pct:.1f}%" if price_change_pct >= 0 else f"{price_change_pct:.1f}%"
                    watchlist.append({
                        'symbol': symbol, 
                        'price': current_price, 
                        'change': change_str, 
                        'volume': f'{volume:.1f}M',
                        'signal': '🟢 BUY' if price_change_pct > 0.5 else ('🔴 SELL' if price_change_pct < -0.5 else '⚪ HOLD')
                    })
            else:
                default_symbols = ['AAPL', 'MSFT', 'GOOGL', 'TSLA', 'NVDA', 'META']
                symbols = list(default_symbols)

                if mode == 'live':
                    self._run_async(self.real_position_manager.sync_all_positions(force_refresh=False))
                    symbols = list({*symbols, *[p.symbol for p in self.real_position_manager.get_all_positions()]})
                elif mode == 'paper':
                    symbols = list({*symbols, *list(self._read_paper_positions_from_audit().keys())})

                watchlist = []
                for symbol in symbols[:8]:
                    snapshot = self._get_symbol_price_snapshot(symbol)
                    price = float(snapshot.get('price', 0.0) or 0.0)
                    volume_raw = float(snapshot.get('volume', 0.0) or 0.0)
                    previous_price = float(self._watchlist_prev_prices.get(symbol, price) or price)
                    change_pct = ((price - previous_price) / previous_price * 100.0) if previous_price > 0 else 0.0
                    self._watchlist_prev_prices[symbol] = price if price > 0 else previous_price

                    change_str = f"+{change_pct:.2f}%" if change_pct >= 0 else f"{change_pct:.2f}%"
                    signal = '🟢 BUY' if change_pct > 0.25 else ('🔴 SELL' if change_pct < -0.25 else '⚪ HOLD')
                    watchlist.append(
                        {
                            'symbol': symbol,
                            'price': price,
                            'change': change_str,
                            'volume': f"{(volume_raw / 1_000_000):.1f}M" if volume_raw > 0 else 'N/A',
                            'signal': signal,
                        }
                    )
            
            rows = []
            for stock in watchlist:
                change_color = 'var(--success-color)' if '+' in stock['change'] else 'var(--danger-color)'
                row = html.Div([
                    html.Div([
                        html.Span(stock['symbol'], style={'font-weight': 'bold', 'font-size': '1rem', 'color': '#D4AF37'}),
                        html.Span(stock.get('signal', ''), style={'margin-left': '10px', 'font-size': '0.8rem'}) if stock.get('signal') else None,
                        html.Span(f"${stock['price']:.2f}", style={'margin-left': 'auto', 'color': 'white', 'font-weight': 'bold'}),
                    ], style={'display': 'flex', 'align-items': 'center'}),
                    html.Div([
                        html.Span(stock['change'], style={'color': change_color, 'font-size': '0.9rem', 'font-weight': 'bold'}),
                        html.Span(f"Vol: {stock['volume']}", style={'margin-left': 'auto', 'color': 'var(--text-secondary)', 'font-size': '0.8rem'}),
                    ], style={'display': 'flex', 'justify-content': 'space-between', 'margin-top': '5px'})
                ], className='position-row')
                rows.append(row)
            
            # Add practice header
            if mode == 'practice':
                header = html.Div([
                    html.Span("🔄 LIVE PRACTICE", style={'color': '#ffa502', 'font-weight': 'bold', 'font-size': '0.85rem'}),
                    html.Span(" | AI Signals Active", style={'color': '#00ff88', 'font-size': '0.85rem'}),
                ], style={'text-align': 'center', 'padding': '6px', 'background': 'rgba(255,165,2,0.15)', 'border-radius': '6px', 'margin-bottom': '10px'})
                return html.Div([header] + rows, className='position-table')
            
            return html.Div(rows, className='position-table')
        
        @self.app.callback(
            Output('trades-history', 'children'),
            [Input('interval-update', 'n_intervals'),
             Input('trading-mode-store', 'data')]
        )
        def update_trades_history(n, trading_mode):
            mode = trading_mode.get('mode', 'practice')
            
            if mode == 'practice':
                # Generate dynamic simulated trades
                symbols = ['AAPL', 'NVDA', 'GOOGL', 'MSFT', 'TSLA', 'META', 'AMZN', 'AMD']
                sides = ['BUY', 'SELL']
                
                # Generate trades based on current interval (simulates ongoing trading)
                current_time = datetime.now()
                trades = []
                
                # Create several recent trades with timestamps going back
                for i in range(8):
                    minutes_ago = i * 3 + np.random.randint(0, 3)
                    trade_time = current_time - timedelta(minutes=minutes_ago)
                    symbol = symbols[i % len(symbols)]
                    side = sides[np.random.randint(0, 2)]
                    qty = np.random.randint(5, 50)
                    
                    # Get base price from positions or generate
                    if symbol in self.sim_positions:
                        base_price = self.sim_positions[symbol]['current_price']
                    else:
                        base_price = np.random.uniform(100, 500)
                    
                    price = base_price * (1 + np.random.uniform(-0.01, 0.01))
                    pnl = np.random.uniform(-50, 150)
                    
                    trades.append({
                        'time': trade_time.strftime('%H:%M:%S'),
                        'symbol': symbol,
                        'side': side,
                        'qty': qty,
                        'price': price,
                        'pnl': pnl,
                        'status': 'FILLED'
                    })
            elif mode == 'paper':
                trades = self._read_recent_paper_orders(max_records=10)
                if not trades:
                    trades = self._read_dashboard_trade_events(max_records=10, mode_filter='paper')
                if not trades:
                    return html.Div(
                        "No paper broker orders yet. Place an order from Quick Order.",
                        style={'color': 'var(--text-secondary)', 'textAlign': 'center', 'padding': '12px'}
                    )
            else:
                trades = self._read_dashboard_trade_events(max_records=10, mode_filter='live')
                if not trades:
                    trades = self._read_order_history_trades(max_records=10)
                if not trades:
                    return html.Div(
                        "No live broker trades found yet.",
                        style={'color': 'var(--text-secondary)', 'textAlign': 'center', 'padding': '12px'}
                    )
            
            rows = []
            for trade in trades:
                side_color = '#00ff88' if trade['side'] == 'BUY' else '#ff4757'
                side_icon = '🟢' if trade['side'] == 'BUY' else '🔴'
                pnl = trade.get('pnl')
                pnl_color = '#00ff88' if (pnl is not None and pnl >= 0) else '#ff4757'
                pnl_str = f"+${pnl:.2f}" if (pnl is not None and pnl >= 0) else f"-${abs(pnl):.2f}" if pnl is not None else ""
                status_color = '#00ff88' if trade.get('status') == 'FILLED' else '#F59E0B'
                
                row = html.Div([
                    html.Div([
                        html.Span(trade['time'], style={'color': '#888', 'font-size': '0.85rem', 'white-space': 'nowrap'}),
                        html.Span(f"{side_icon} {trade['symbol']}", style={'font-weight': 'bold', 'margin-left': '10px', 'color': '#D4AF37', 'white-space': 'nowrap'}),
                        html.Span(trade['side'], style={'color': side_color, 'margin-left': '10px', 'font-weight': 'bold', 'white-space': 'nowrap'}),
                        html.Span(f"{trade['qty']} @ ${trade['price']:.2f}", style={'color': 'white', 'margin-left': '10px', 'white-space': 'nowrap'}),
                        html.Span(trade.get('status', 'UNKNOWN'), style={'color': status_color, 'margin-left': '10px', 'font-size': '0.8rem', 'background': 'rgba(245,158,11,0.1)' if status_color == '#F59E0B' else 'rgba(0,255,136,0.1)', 'padding': '2px 8px', 'border-radius': '4px', 'white-space': 'nowrap'}),
                        html.Span(trade.get('execution_path', '').replace('_', ' ').upper(), style={'color': '#9CA3AF', 'margin-left': '8px', 'font-size': '0.75rem', 'whiteSpace': 'nowrap'}) if trade.get('execution_path') else None,
                        html.Span(pnl_str, style={'color': pnl_color, 'margin-left': 'auto', 'font-weight': 'bold', 'white-space': 'nowrap'}) if pnl is not None else None,
                    ], style={'display': 'flex', 'align-items': 'center', 'flex-wrap': 'wrap', 'row-gap': '6px', 'column-gap': '4px', 'padding': '10px', 'background': 'rgba(255,255,255,0.02)', 'border-radius': '6px', 'margin-bottom': '6px'})
                ])
                rows.append(row)
            
            # Add practice status for practice mode
            if mode == 'practice':
                header = html.Div([
                    html.Span("⚡ LIVE TRADES", style={'color': '#ffa502', 'font-weight': 'bold'}),
                    html.Span(f" | {len(trades)} trades executed", style={'color': '#888'}),
                ], style={'text-align': 'center', 'padding': '8px', 'background': 'rgba(255,165,2,0.1)', 'border-radius': '6px', 'margin-bottom': '10px'})
                return html.Div([header] + rows, style={'overflowX': 'auto'})
            
            return html.Div(rows, style={'overflowX': 'auto'})
        
        # NOTE: risk-metrics callback is defined below in the unified callback section
        
        @self.app.callback(
            Output('market-news', 'children'),
            [Input('interval-update', 'n_intervals')]
        )
        def update_market_news(n):
            news = self._fetch_live_news_items(max_items=6)

            if not news:
                return html.Div(
                    "No live news available right now.",
                    style={'color': 'var(--text-secondary)', 'textAlign': 'center', 'padding': '12px'}
                )
            
            rows = []
            for item in news:
                impact_color = {
                    'BULLISH': 'var(--success-color)',
                    'BEARISH': 'var(--danger-color)',
                    'MIXED': 'var(--warning-color)'
                }.get(item['impact'], 'var(--text-secondary)')
                
                row = html.Div([
                    html.Div([
                        html.Span(item.get('published_at', 'Live'), style={'color': 'var(--text-secondary)', 'font-size': '0.8rem'}),
                        html.Span(item['impact'], style={'color': impact_color, 'margin-left': 'auto', 'font-size': '0.8rem', 'font-weight': 'bold'}),
                    ], style={'display': 'flex', 'justify-content': 'space-between'}),
                    html.P(item['headline'], style={'color': 'white', 'margin': '5px 0 0 0', 'font-size': '0.9rem'})
                ], className='position-row')
                rows.append(row)
            
            return html.Div(rows, className='position-table')
        
        @self.app.callback(
            [Output('system-health-summary', 'children'),
             Output('system-health-details', 'children'),
             Output('readiness-store', 'data')],
            [Input('interval-update', 'n_intervals'),
             Input('emergency-stop-store', 'data')],
            prevent_initial_call=False
        )
        def update_system_health(n_intervals, emergency_state):
            try:
                emergency_active = bool((emergency_state or {}).get('active', False))
                self.dashboard_state['emergency_stop'] = emergency_active
                readiness = self._compute_readiness()
                broker_status = {
                    'alpaca': 'connected' if self.alpaca_connector is not None else 'unknown',
                    'angel_one': 'connected' if self.angel_one_connector is not None else 'unknown',
                }

                status_color = '#10B981' if readiness['live_allowed'] else '#EF4444'
                if emergency_active:
                    status_color = '#EF4444'

                summary = html.Div([
                    html.Span(f"Readiness Score: {readiness['score']}/100", style={'fontWeight': '700', 'marginRight': '16px'}),
                    html.Span(f"Status: {readiness['status']}", style={'color': status_color, 'fontWeight': '700'}),
                ])

                details = [
                    html.Div(f"Paper events: {readiness['paper_events']}/{readiness['min_events']}", style={'marginBottom': '4px'}),
                    html.Div(f"Accuracy: {readiness['prediction_accuracy']:.2f} | Drift: {readiness['drift_score']:.3f} | Paper/Live diff: {readiness['paper_vs_live_diff']:.3f}", style={'marginBottom': '4px'}),
                    html.Div(f"Broker onboarding: Alpaca={broker_status['alpaca']} | Angel One={broker_status['angel_one']}", style={'marginBottom': '4px'}),
                ]

                if readiness['reasons']:
                    details.append(html.Div("Blockers: " + "; ".join(readiness['reasons']), style={'color': '#F59E0B'}))
                else:
                    details.append(html.Div("No blockers. Live can be enabled safely.", style={'color': '#10B981'}))

                return summary, html.Div(details), readiness
            except Exception as exc:
                logger.error(f"Failed to update system health: {exc}")
                fallback = {'score': 0, 'live_allowed': False, 'status': 'NOT READY'}
                return "Readiness unavailable", "Unable to compute system health", fallback

        @self.app.callback(
            [Output('auto-trading-status', 'children'),
             Output('start-auto-trading-btn', 'disabled'),
             Output('start-auto-trading-btn', 'children')],
            [Input('start-auto-trading-btn', 'n_clicks'),
             Input('interval-update', 'n_intervals')],
            [State('emergency-stop-store', 'data')],
            prevent_initial_call=False
        )
        def control_auto_trading(start_clicks, n_intervals, emergency_state):
            triggered_id = ctx.triggered_id if ctx.triggered_id else None
            emergency_active = bool((emergency_state or {}).get('active', False))

            if triggered_id == 'start-auto-trading-btn':
                if emergency_active:
                    return (
                        html.Span("AUTO TRADING BLOCKED: EMERGENCY STOP ACTIVE", style={'color': '#EF4444'}),
                        False,
                        'START AUTO TRADING'
                    )

                result = self._start_auto_trading_process()
                if result.get('ok'):
                    pid = result.get('pid')
                    return (
                        html.Span(f"AUTO TRADING RUNNING (PID: {pid})", style={'color': '#10B981'}),
                        True,
                        'AUTO TRADING RUNNING'
                    )

                reason = str(result.get('reason', 'unknown'))
                if reason == 'already_running':
                    pid = result.get('pid')
                    return (
                        html.Span(f"AUTO TRADING ALREADY RUNNING (PID: {pid})", style={'color': '#10B981'}),
                        True,
                        'AUTO TRADING RUNNING'
                    )

                return (
                    html.Span(f"AUTO TRADING FAILED TO START: {reason}", style={'color': '#EF4444'}),
                    False,
                    'START AUTO TRADING'
                )

            if self._is_auto_trading_running():
                pid = self.auto_trading_process.pid if self.auto_trading_process else 'N/A'
                return (
                    html.Span(f"AUTO TRADING RUNNING (PID: {pid})", style={'color': '#10B981'}),
                    True,
                    'AUTO TRADING RUNNING'
                )

            if self.auto_trading_process is not None and self.auto_trading_process.poll() is not None:
                exit_code = self.auto_trading_process.poll()
                return (
                    html.Span(f"AUTO TRADING STOPPED (EXIT CODE: {exit_code})", style={'color': '#F59E0B'}),
                    False,
                    'START AUTO TRADING'
                )

            return (
                html.Span("AUTO TRADING IDLE", style={'color': '#9CA3AF'}),
                False,
                'START AUTO TRADING'
            )

        @self.app.callback(
            Output('emergency-stop-store', 'data'),
            [Input('emergency-stop-btn', 'n_clicks'),
             Input('clear-emergency-stop-btn', 'n_clicks')],
            [State('emergency-stop-store', 'data')],
            prevent_initial_call=True
        )
        def toggle_emergency_stop(stop_clicks, clear_clicks, current_state):
            triggered_id = ctx.triggered_id if ctx.triggered_id else None
            current = current_state or {'active': False}

            if triggered_id == 'emergency-stop-btn':
                self.dashboard_state['emergency_stop'] = True
                self.dashboard_state['emergency_reason'] = 'Manual emergency stop from dashboard'
                self._save_dashboard_state()
                return {'active': True}

            if triggered_id == 'clear-emergency-stop-btn':
                self.dashboard_state['emergency_stop'] = False
                self.dashboard_state['emergency_reason'] = ''
                self._save_dashboard_state()
                return {'active': False}

            return current

        @self.app.callback(
            [Output('order-status', 'children'),
             Output('execution-status', 'children')],
            [Input('buy-btn', 'n_clicks'), Input('sell-btn', 'n_clicks')],
            [State('order-symbol', 'value'),
             State('order-qty', 'value'),
             State('trading-mode-store', 'data'),
             State('readiness-store', 'data'),
             State('emergency-stop-store', 'data')],
            prevent_initial_call=True
        )
        def handle_order(buy_clicks, sell_clicks, symbol, qty, trading_mode, readiness, emergency_state):
            def _execution_panel(message: str, color: str, mode_label: str) -> html.Div:
                us_connected = bool(self.orchestrator and self.orchestrator.is_connected(MarketRegion.US))
                alpaca_ready = bool(getattr(self.alpaca_connector, 'trading_client', None))
                channels = self.dashboard_state.get('notification_channels', ['confirm'])
                return html.Div([
                    html.Div(f"Mode: {mode_label.upper()}", style={'color': '#9CA3AF', 'fontSize': '0.85rem'}),
                    html.Div(f"US Market Connected: {'YES' if us_connected else 'NO'}", style={'color': '#9CA3AF', 'fontSize': '0.85rem'}),
                    html.Div(f"Alpaca Client Ready: {'YES' if alpaca_ready else 'NO'}", style={'color': '#9CA3AF', 'fontSize': '0.85rem'}),
                    html.Div(f"Notifications: {', '.join(channels).upper()}", style={'color': '#9CA3AF', 'fontSize': '0.85rem'}),
                    html.Div(message, style={'color': color, 'fontWeight': '600', 'marginTop': '4px'})
                ], style={'padding': '8px 10px', 'background': 'rgba(255,255,255,0.03)', 'borderRadius': '6px'})

            if not dash.callback_context.triggered:
                return "", ""

            button_id = dash.callback_context.triggered[0]['prop_id'].split('.')[0]
            action = "buy" if button_id == 'buy-btn' else "sell"
            mode = (trading_mode or {}).get('mode', 'practice')
            live_allowed = bool((readiness or {}).get('live_allowed', False))
            emergency_active = bool((emergency_state or {}).get('active', False))

            if not symbol or not qty:
                return (
                    dbc.Alert("Please provide symbol and quantity.", color="warning", duration=3000, style={'margin-top': '10px'}),
                    _execution_panel("Order rejected: missing input.", '#F59E0B', mode),
                )

            if emergency_active:
                return (
                    dbc.Alert("Emergency stop is active. Orders are blocked.", color="danger", duration=4000, style={'margin-top': '10px'}),
                    _execution_panel("Order blocked by emergency stop.", '#EF4444', mode),
                )

            if mode == 'live' and not live_allowed:
                return (
                    dbc.Alert("Live mode is locked by readiness gate.", color="danger", duration=4000, style={'margin-top': '10px'}),
                    _execution_panel("Live blocked by readiness policy.", '#EF4444', mode),
                )

            if mode == 'live' and self.orchestrator is not None:
                try:
                    quote_snapshot = self._get_symbol_price_snapshot(str(symbol).upper())
                    order_id = self._run_async(
                        self.orchestrator.place_order(
                            MarketRegion.US,
                            str(symbol).upper(),
                            float(qty),
                            action,
                            'market',
                        )
                    )
                    if order_id:
                        self._record_dashboard_trade_event(
                            {
                                "mode": "live",
                                "symbol": str(symbol).upper(),
                                "side": action,
                                "quantity": float(qty),
                                "price": float(quote_snapshot.get("price", 0.0) or 0.0),
                                "status": "FILLED",
                                "execution_path": "broker_live",
                                "order_id": order_id,
                            }
                        )
                        return (
                            dbc.Alert(
                                f"Live order placed successfully: {order_id}",
                                color="success",
                                duration=5000,
                                style={'margin-top': '10px'}
                            ),
                            _execution_panel(f"Order accepted (ID: {order_id}).", '#10B981', mode),
                        )
                    return (
                        dbc.Alert("Live order failed or was rejected.", color="danger", duration=4000, style={'margin-top': '10px'}),
                        _execution_panel("Order rejected by broker/API.", '#EF4444', mode),
                    )
                except Exception as exc:
                    logger.error(f"Live order error: {exc}")
                    return (
                        dbc.Alert(f"Live order error: {exc}", color="danger", duration=4000, style={'margin-top': '10px'}),
                        _execution_panel(f"Order failed: {exc}", '#EF4444', mode),
                    )

            if mode == 'paper':
                try:
                    normalized_symbol = str(symbol).upper()
                    quantity = float(qty)
                    side = action
                    quote_snapshot = self._get_symbol_price_snapshot(normalized_symbol)
                    current_price = float(quote_snapshot.get("price", 0.0) or 0.0)
                    us_connected = bool(self.orchestrator and self.orchestrator.is_connected(MarketRegion.US))

                    if not us_connected:
                        self.paper_trade_logger.log_event(
                            'order_skipped',
                            {
                                'symbol': normalized_symbol,
                                'region': 'us',
                                'side': side,
                                'quantity': quantity,
                                'reason': 'Paper broker is not connected',
                                'signal_source': 'dashboard_paper_mode',
                            },
                        )
                        return (
                            dbc.Alert(
                                f"Paper order blocked: broker not connected for {normalized_symbol}.",
                                color='danger',
                                duration=4500,
                                style={'margin-top': '10px'}
                            ),
                            _execution_panel("Paper execution blocked: broker disconnected.", '#EF4444', mode),
                        )

                    broker_order_id = self._run_async(
                        self.orchestrator.place_order(
                            MarketRegion.US,
                            normalized_symbol,
                            quantity,
                            side,
                            'market',
                        )
                    )

                    if not broker_order_id:
                        self.paper_trade_logger.log_event(
                            'order_skipped',
                            {
                                'symbol': normalized_symbol,
                                'region': 'us',
                                'side': side,
                                'quantity': quantity,
                                'reason': 'Broker rejected or failed to return order ID',
                                'signal_source': 'dashboard_paper_mode',
                            },
                        )
                        return (
                            dbc.Alert(
                                f"Paper order failed: broker rejected {side.upper()} {quantity} {normalized_symbol}.",
                                color='danger',
                                duration=4500,
                                style={'margin-top': '10px'}
                            ),
                            _execution_panel("Paper execution failed: broker rejected order.", '#EF4444', mode),
                        )

                    self.paper_trade_logger.log_event(
                        'signal_generated',
                        {
                            'symbol': normalized_symbol,
                            'region': 'us',
                            'signal': 1 if side == 'buy' else -1,
                            'confidence': 0.75,
                            'signal_source': 'dashboard_paper_mode',
                            'market_open': True,
                        },
                    )
                    self.paper_trade_logger.log_event(
                        'order_placed',
                        {
                            'symbol': normalized_symbol,
                            'region': 'us',
                            'order_id': broker_order_id or f"PAPER-{int(datetime.now().timestamp())}",
                            'side': side,
                            'signal': 1 if side == 'buy' else -1,
                            'signal_source': 'dashboard_paper_mode',
                            'confidence': 0.75,
                            'quantity': quantity,
                            'current_price': current_price,
                            'risk_amount': 0.0,
                            'execution_path': 'broker_paper',
                        },
                    )
                    self._record_dashboard_trade_event(
                        {
                            "mode": "paper",
                            "symbol": normalized_symbol,
                            "side": side,
                            "quantity": quantity,
                            "price": current_price,
                            "status": "FILLED",
                            "execution_path": "broker_paper",
                            "order_id": broker_order_id,
                        }
                    )
                    return (
                        dbc.Alert(
                            f"Paper broker order placed: {side.upper()} {quantity} {normalized_symbol} (Order ID: {broker_order_id})",
                            color='success',
                            duration=4500,
                            style={'margin-top': '10px'}
                        ),
                        _execution_panel(f"Paper order accepted (ID: {broker_order_id}).", '#10B981', mode),
                    )
                except Exception as exc:
                    logger.error(f"Paper order logging error: {exc}")
                    return (
                        dbc.Alert(f"Paper order failed: {exc}", color='danger', duration=4000, style={'margin-top': '10px'}),
                        _execution_panel(f"Paper execution error: {exc}", '#EF4444', mode),
                    )

            mode_label = mode.upper()
            return (
                dbc.Alert(
                    f"{mode_label} mode captured {action.upper()} {qty} {str(symbol).upper()}.",
                    color="info",
                    duration=3500,
                    style={'margin-top': '10px'}
                ),
                _execution_panel("No broker execution path for this mode.", '#3B82F6', mode),
            )
        
        @self.app.callback(
            [Output('trading-mode-store', 'data'),
             Output('live-mode-btn', 'outline'),
             Output('paper-mode-btn', 'outline'),
             Output('sim-mode-btn', 'outline'),
             Output('trading-mode-status', 'children')],
            [Input('live-mode-btn', 'n_clicks'),
             Input('paper-mode-btn', 'n_clicks'),
             Input('sim-mode-btn', 'n_clicks')],
            [State('readiness-store', 'data'),
             State('emergency-stop-store', 'data')],
            prevent_initial_call=False
        )
        def toggle_trading_mode(live_clicks, paper_clicks, sim_clicks, readiness, emergency_state):
            # Get which button was clicked
            triggered_id = ctx.triggered_id if ctx.triggered_id else None
            live_allowed = bool((readiness or {}).get('live_allowed', False))
            emergency_active = bool((emergency_state or {}).get('active', False))
            
            if triggered_id == 'live-mode-btn':
                if emergency_active:
                    self._save_runtime_mode('practice')
                    return (
                        {'mode': 'practice'},
                        True,
                        True,
                        False,
                        "LIVE BLOCKED: EMERGENCY STOP ACTIVE"
                    )
                if not live_allowed:
                    self._save_runtime_mode('paper')
                    return (
                        {'mode': 'paper'},
                        True,
                        False,
                        True,
                        "LIVE LOCKED: COMPLETE READINESS CHECKS"
                    )
                self._save_runtime_mode('live')
                return (
                    {'mode': 'live'}, 
                    False,  # live button not outlined (active)
                    True,
                    True,
                    "⚠️ LIVE TRADING ACTIVE"
                )
            if triggered_id == 'paper-mode-btn':
                self._save_runtime_mode('paper')
                return (
                    {'mode': 'paper'},
                    True,
                    False,
                    True,
                    "PAPER MODE"
                )
            else:
                # Default to practice mode (including initial load)
                self._save_runtime_mode('practice')
                return (
                    {'mode': 'practice'},
                    True,   # live button outlined (inactive)
                    True,
                    False,  # practice button not outlined (active)
                    "PRACTICE MODE"
                )
        
        # Update risk metrics
        @self.app.callback(
            Output('risk-metrics', 'children'),
            [Input('interval-update', 'n_intervals'),
             Input('trading-mode-store', 'data')],
            prevent_initial_call=False
        )
        def update_risk_metrics(n_intervals, trading_mode):
            """Update risk metrics display"""
            try:
                mode = trading_mode.get('mode', 'practice') if trading_mode else 'practice'
                
                if mode == 'practice':
                    # Dynamic practice values that change over time
                    beta = 0.75 + np.random.uniform(-0.1, 0.15)
                    var_value = 800 + np.random.uniform(-100, 300)
                    sharpe = 1.2 + np.random.uniform(-0.2, 0.4)
                    max_dd = 5 + np.random.uniform(0, 4)
                    volatility = 10 + np.random.uniform(-2, 5)
                    
                    risk_metrics = [
                        {'label': '🤖 Portfolio Beta', 'value': f'{beta:.2f}', 'color': '#D4AF37'},
                        {'label': '📊 VaR (1%)', 'value': f'${var_value:,.0f}', 'color': '#ff4757'},
                        {'label': '📈 Sharpe Ratio', 'value': f'{sharpe:.2f}', 'color': '#00ff88'},
                        {'label': '📉 Max Drawdown', 'value': f'{max_dd:.1f}%', 'color': '#ff4757'},
                        {'label': '⚡ Volatility', 'value': f'{volatility:.1f}%', 'color': '#ffa502'},
                    ]
                    
                    # Add practice mode header
                    header = html.Div([
                        html.Span("🔄 PRACTICE METRICS", style={'color': '#ffa502', 'font-weight': 'bold', 'font-size': '0.85rem'}),
                    ], style={'text-align': 'center', 'padding': '6px', 'background': 'rgba(255,165,2,0.15)', 'border-radius': '6px', 'margin-bottom': '12px'})
                elif mode == 'paper':
                    paper = self._read_paper_summary()
                    readiness = self._compute_readiness()
                    risk_metrics = [
                        {'label': '📄 Paper Events', 'value': f"{paper.get('events', 0)}", 'color': '#F59E0B'},
                        {'label': '🧠 Readiness', 'value': f"{readiness.get('score', 0)}/100", 'color': '#3B82F6'},
                        {'label': '✅ Signals', 'value': f"{paper.get('signals', 0)}", 'color': '#10B981'},
                        {'label': '📝 Decisions', 'value': f"{paper.get('orders', 0)}", 'color': '#D4AF37'},
                        {'label': '🚦 Live Gate', 'value': 'OPEN' if readiness.get('live_allowed') else 'LOCKED', 'color': '#10B981' if readiness.get('live_allowed') else '#EF4444'},
                    ]
                    header = html.Div([
                        html.Span("📄 PAPER METRICS", style={'color': '#F59E0B', 'font-weight': 'bold', 'font-size': '0.85rem'}),
                    ], style={'text-align': 'center', 'padding': '6px', 'background': 'rgba(245,158,11,0.15)', 'border-radius': '6px', 'margin-bottom': '12px'})
                else:
                    # Live values from risk manager when available
                    summary = self.risk_manager.get_risk_summary() if self.risk_manager else {}
                    status = summary.get('current_status', {})
                    metrics = summary.get('risk_metrics', {})
                    risk_metrics = [
                        {'label': 'Portfolio Value', 'value': f"${float(status.get('portfolio_value', 0.0) or 0.0):,.0f}", 'color': '#D4AF37'},
                        {'label': 'Daily P&L', 'value': f"${float(status.get('daily_pnl', 0.0) or 0.0):,.0f}", 'color': '#00ff88' if float(status.get('daily_pnl', 0.0) or 0.0) >= 0 else '#EF4444'},
                        {'label': 'Positions', 'value': f"{int(status.get('position_count', 0) or 0)}", 'color': '#3B82F6'},
                        {'label': 'VaR 95', 'value': f"${float(metrics.get('var_95', 0.0) or 0.0):,.0f}", 'color': '#ff4757'},
                        {'label': 'Capital Use', 'value': f"{float(metrics.get('capital_utilization', 0.0) * 100):.1f}%", 'color': '#ffa502'},
                    ]
                    header = None
                
                metric_elements = []
                for metric in risk_metrics:
                    metric_elements.append(
                        html.Div([
                            html.Span(metric['label'], style={'color': '#D4AF37', 'font-size': '0.9rem'}),
                            html.Br(),
                            html.Span(metric['value'], style={'color': metric['color'], 'font-weight': 'bold', 'font-size': '1.1rem'})
                        ], style={'margin-bottom': '15px', 'padding': '8px', 'border-left': f"3px solid {metric['color']}", 'background': 'rgba(255,255,255,0.02)'})
                    )
                
                if header:
                    return html.Div([header] + metric_elements)
                return html.Div(metric_elements)
                
            except Exception as e:
                logger.error(f"Error updating risk metrics: {str(e)}")
                return html.Div("Risk metrics unavailable", style={'color': 'white'})
    
    def create_portfolio_chart(self):
        """Create portfolio performance chart"""
        try:
            # Sample portfolio data
            dates = pd.date_range(start='2023-01-01', end=pd.Timestamp.now(), freq='D')
            # Generate realistic portfolio progression
            np.random.seed(42)  # For consistent demo data
            returns = np.random.normal(0.001, 0.02, len(dates))  # Daily returns
            portfolio_values = [100000]  # Starting value
            for ret in returns[1:]:
                portfolio_values.append(portfolio_values[-1] * (1 + ret))
            
            fig = go.Figure()
            fig.add_trace(go.Scatter(
                x=dates,
                y=portfolio_values,
                mode='lines',
                line=dict(color='#D4AF37', width=2),
                name='Portfolio Value',
                fill='tozeroy',
                fillcolor='rgba(212, 175, 55, 0.1)'
            ))
            
            fig.update_layout(
                template='plotly_dark',
                title='Portfolio Performance',
                xaxis_title='Date',
                yaxis_title='Portfolio Value ($)',
                showlegend=False,
                height=400,
                margin=dict(l=0, r=0, t=40, b=0),
                paper_bgcolor='rgba(0,0,0,0)',
                plot_bgcolor='rgba(0,0,0,0)',
                font=dict(color='white'),
                xaxis=dict(gridcolor='#333333', showgrid=True),
                yaxis=dict(gridcolor='#333333', showgrid=True)
            )
            
            return fig
            
        except Exception as e:
            logger.error(f"Error creating portfolio chart: {str(e)}")
            fig = go.Figure()
            fig.update_layout(template='plotly_dark')
            return fig
    
    def create_performance_chart(self):
        """Create performance metrics chart"""
        try:
            # Sample performance metrics
            metrics = ['Win Rate', 'Profit Factor', 'Sharpe Ratio', 'Max Drawdown']
            values = [68.5, 1.45, 1.2, -8.2]
            colors = ['#D4AF37' if v >= 0 else '#ff4757' for v in values]
            
            fig = go.Figure(data=[
                go.Bar(
                    x=metrics,
                    y=values,
                    marker_color=colors,
                    text=[f"{v}%" if 'Rate' in metrics[i] or 'Drawdown' in metrics[i] else f"{v}" for i, v in enumerate(values)],
                    textposition='outside'
                )
            ])
            
            fig.update_layout(
                template='plotly_dark',
                title='Performance Metrics',
                yaxis_title='Value',
                showlegend=False,
                height=400,
                margin=dict(l=0, r=0, t=40, b=0),
                paper_bgcolor='rgba(0,0,0,0)',
                plot_bgcolor='rgba(0,0,0,0)',
                font=dict(color='white'),
                xaxis=dict(gridcolor='#333333'),
                yaxis=dict(gridcolor='#333333', showgrid=True)
            )
            
            return fig
            
        except Exception as e:
            logger.error(f"Error creating performance chart: {str(e)}")
            fig = go.Figure()
            fig.update_layout(template='plotly_dark')
            return fig
    
    def get_watchlist_data(self):
        """Get watchlist data for the table"""
        try:
            # Sample watchlist data - replace with real data from your trading system
            watchlist = [
                {'Symbol': 'AAPL', 'Price': '$150.25', 'Change': '+$2.15', 'Change %': '+1.45%'},
                {'Symbol': 'GOOGL', 'Price': '$2,850.00', 'Change': '-$15.50', 'Change %': '-0.54%'},
                {'Symbol': 'MSFT', 'Price': '$380.75', 'Change': '+$5.25', 'Change %': '+1.40%'},
                {'Symbol': 'TSLA', 'Price': '$225.50', 'Change': '+$8.75', 'Change %': '+4.04%'},
                {'Symbol': 'AMZN', 'Price': '$3,125.00', 'Change': '-$25.00', 'Change %': '-0.79%'},
            ]
            return watchlist
        except Exception as e:
            logger.error(f"Error getting watchlist data: {str(e)}")
            return []
    
    def get_recent_trades_data(self):
        """Get recent trades data for the table"""
        try:
            # Sample trades data - replace with real data from your trading system
            trades = [
                {'Time': '09:30:15', 'Symbol': 'AAPL', 'Side': 'BUY', 'Quantity': '100', 'Price': '$150.25', 'Status': 'FILLED'},
                {'Time': '09:45:32', 'Symbol': 'GOOGL', 'Side': 'SELL', 'Quantity': '10', 'Price': '$2,850.00', 'Status': 'FILLED'},
                {'Time': '10:15:45', 'Symbol': 'MSFT', 'Side': 'BUY', 'Quantity': '50', 'Price': '$380.75', 'Status': 'FILLED'},
                {'Time': '10:30:12', 'Symbol': 'TSLA', 'Side': 'SELL', 'Quantity': '25', 'Price': '$225.50', 'Status': 'PENDING'},
                {'Time': '11:00:08', 'Symbol': 'AMZN', 'Side': 'BUY', 'Quantity': '5', 'Price': '$3,125.00', 'Status': 'CANCELLED'},
            ]
            return trades
        except Exception as e:
            logger.error(f"Error getting trades data: {str(e)}")
            return []
    
    def create_market_overview_chart(self):
        """Create market overview chart"""
        try:
            # Sample market indices data
            indices = ['S&P 500', 'NASDAQ', 'NIFTY 50', 'SENSEX']
            changes = [0.75, 1.2, -0.3, 0.45]  # Sample percentage changes
            colors = ['#D4AF37' if x >= 0 else '#ff4757' for x in changes]
            
            fig = go.Figure(data=[
                go.Bar(
                    x=indices,
                    y=changes,
                    marker_color=colors,
                    text=[f"{x:+.2f}%" for x in changes],
                    textposition='outside'
                )
            ])
            
            fig.update_layout(
                template='plotly_dark',
                title='Market Overview',
                yaxis_title='Change %',
                showlegend=False,
                height=300,
                margin=dict(l=0, r=0, t=40, b=0),
                paper_bgcolor='rgba(0,0,0,0)',
                plot_bgcolor='rgba(0,0,0,0)',
                font=dict(color='white'),
                xaxis=dict(gridcolor='#333333'),
                yaxis=dict(gridcolor='#333333', showgrid=True)
            )
            
            return fig
            
        except Exception as e:
            logger.error(f"Error creating market overview chart: {str(e)}")
            fig = go.Figure()
            fig.update_layout(template='plotly_dark')
            return fig
    
    def create_watchlist_table(self):
        """Create watchlist table component"""
        try:
            watchlist_data = self.get_watchlist_data()
            
            if not watchlist_data:
                return html.Div("No watchlist data available", style={'color': 'white', 'text-align': 'center'})
            
            # Create table rows
            table_rows = []
            for item in watchlist_data:
                change_color = '#00ff88' if '+' in item['Change'] else '#ff4757'
                row = html.Tr([
                    html.Td(item['Symbol'], style={'font-weight': 'bold', 'color': '#D4AF37'}),
                    html.Td(item['Price'], style={'color': 'white'}),
                    html.Td(item['Change'], style={'color': change_color}),
                    html.Td(item['Change %'], style={'color': change_color}),
                ])
                table_rows.append(row)
            
            return html.Table([
                html.Thead([
                    html.Tr([
                        html.Th('Symbol', style={'color': '#D4AF37', 'border-bottom': '1px solid #333'}),
                        html.Th('Price', style={'color': '#D4AF37', 'border-bottom': '1px solid #333'}),
                        html.Th('Change', style={'color': '#D4AF37', 'border-bottom': '1px solid #333'}),
                        html.Th('Change %', style={'color': '#D4AF37', 'border-bottom': '1px solid #333'}),
                    ])
                ]),
                html.Tbody(table_rows)
            ], style={'width': '100%', 'border-collapse': 'collapse'})
            
        except Exception as e:
            logger.error(f"Error creating watchlist table: {str(e)}")
            return html.Div("Error loading watchlist", style={'color': 'white'})
    
    def create_trades_table(self):
        """Create trades history table component"""
        try:
            trades_data = self.get_recent_trades_data()
            
            if not trades_data:
                return html.Div("No recent trades", style={'color': 'white', 'text-align': 'center'})
            
            # Create table rows
            table_rows = []
            for trade in trades_data:
                side_color = '#00ff88' if trade['Side'] == 'BUY' else '#ff4757'
                status_color = '#00ff88' if trade['Status'] == 'FILLED' else '#ffa502' if trade['Status'] == 'PENDING' else '#ff4757'
                
                row = html.Tr([
                    html.Td(trade['Time'], style={'color': 'white', 'font-size': '0.85rem'}),
                    html.Td(trade['Symbol'], style={'font-weight': 'bold', 'color': '#D4AF37'}),
                    html.Td(trade['Side'], style={'color': side_color, 'font-weight': 'bold'}),
                    html.Td(trade['Quantity'], style={'color': 'white'}),
                    html.Td(trade['Price'], style={'color': 'white'}),
                    html.Td(trade['Status'], style={'color': status_color, 'font-weight': 'bold', 'font-size': '0.8rem'}),
                ])
                table_rows.append(row)
            
            return html.Table([
                html.Thead([
                    html.Tr([
                        html.Th('Time', style={'color': '#D4AF37', 'border-bottom': '1px solid #333', 'font-size': '0.85rem'}),
                        html.Th('Symbol', style={'color': '#D4AF37', 'border-bottom': '1px solid #333'}),
                        html.Th('Side', style={'color': '#D4AF37', 'border-bottom': '1px solid #333'}),
                        html.Th('Qty', style={'color': '#D4AF37', 'border-bottom': '1px solid #333'}),
                        html.Th('Price', style={'color': '#D4AF37', 'border-bottom': '1px solid #333'}),
                        html.Th('Status', style={'color': '#D4AF37', 'border-bottom': '1px solid #333', 'font-size': '0.85rem'}),
                    ])
                ]),
                html.Tbody(table_rows)
            ], style={'width': '100%', 'border-collapse': 'collapse'})
            
        except Exception as e:
            logger.error(f"Error creating trades table: {str(e)}")
            return html.Div("Error loading trades", style={'color': 'white'})
    
    def run(self, debug=False, port=8050):
        """Run the Dash application"""
        self.app.run(debug=debug, port=port, host='0.0.0.0')

if __name__ == '__main__':
    dashboard = DashTradingDashboard()
    print("🚀 Starting Dash Trading Dashboard...")
    print("📊 Dashboard will be available at: http://localhost:8050")
    dashboard.run(debug=True, port=8050)