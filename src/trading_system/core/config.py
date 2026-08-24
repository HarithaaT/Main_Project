"""
Configuration Management for Intelligent Trading System
Handles environment variables and system settings
"""
import os
from typing import Optional, Dict, ClassVar
try:
    from pydantic_settings import BaseSettings, SettingsConfigDict  # type: ignore
    PYDANTIC_AVAILABLE = True
except ImportError:
    print("pydantic-settings not installed. Install with: pip install pydantic-settings")
    PYDANTIC_AVAILABLE = False
    SettingsConfigDict = dict  # type: ignore
    # Fallback BaseSettings
    class BaseSettings:  # type: ignore
        def __init__(self, **kwargs):
            for key, value in kwargs.items():
                setattr(self, key, value)
        
        @classmethod
        def from_env(cls):
            return cls()
            
from pydantic import Field
from enum import Enum


class Environment(str, Enum):
    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"


class TradingConfig(BaseSettings):  # type: ignore
    """Main configuration class for the trading system"""

    env_file_path: ClassVar[str] = os.getenv("TRADING_ENV_FILE", ".env")

    # pydantic-settings v2-style config.
    model_config = SettingsConfigDict(  # type: ignore
        env_file=env_file_path,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )
    
    # Environment
    environment: Environment = Field(default=Environment.DEVELOPMENT)
    log_level: str = Field(default="INFO")
    live_trading_enabled: bool = Field(default=False)
    log_redaction_enabled: bool = Field(default=True)
    file_logging_enabled: bool = Field(default=True)
    log_retention_days: int = Field(default=7)
    
    # Alpaca Configuration
    alpaca_api_key: str = Field(default="")
    alpaca_secret_key: str = Field(default="")
    alpaca_base_url: str = Field(default="https://paper-api.alpaca.markets")
    alpaca_data_url: str = Field(default="https://data.alpaca.markets")
    
    # Angel One Configuration
    angel_one_api_key: Optional[str] = Field(default=None)
    angel_one_secret_key: Optional[str] = Field(default=None)
    angel_one_client_id: Optional[str] = Field(default=None)
    angel_one_password: Optional[str] = Field(default=None)
    angel_one_totp_secret: Optional[str] = Field(default=None)
    
    # Database Configuration
    database_url: str = Field(default="postgresql://trading_user:trading_password@localhost:5432/trading_db")
    
    # Risk Management
    max_capital_allocation: float = Field(default=0.05)  # 5%
    daily_loss_limit: float = Field(default=0.01)  # 1%
    position_risk_limit: float = Field(default=0.005)  # 0.5%
    
    # Timezone Settings
    ist_timezone: str = Field(default="Asia/Kolkata")
    est_timezone: str = Field(default="America/New_York")
    
    # Monitoring
    prometheus_port: int = Field(default=8000)
    dashboard_port: int = Field(default=8050)

    # Runtime ML inference
    ml_models_enabled: bool = Field(default=True)
    ml_model_artifacts_dir: str = Field(default="artifacts/models")
    ml_model_file: Optional[str] = Field(default=None)
    ml_signal_confidence_threshold: float = Field(default=0.60)
    paper_trade_audit_enabled: bool = Field(default=True)
    paper_trade_audit_dir: str = Field(default="artifacts/paper_trading")
    
    # News & Sentiment APIs
    news_api_key: Optional[str] = Field(default=None)
    twitter_bearer_token: Optional[str] = Field(default=None)
    fred_api_key: Optional[str] = Field(default=None)
    
    # Real-time Market Data APIs (Free Tiers)
    finnhub_api_key: Optional[str] = Field(default=None)
    twelve_data_api_key: Optional[str] = Field(default=None)
    iex_cloud_token: Optional[str] = Field(default=None)
    
# Global configuration instance
config = TradingConfig()


def get_config() -> TradingConfig:
    """Get the global configuration instance"""
    return config


def is_production() -> bool:
    """Check if running in production environment"""
    return config.environment == Environment.PRODUCTION


def is_development() -> bool:
    """Check if running in development environment"""
    return config.environment == Environment.DEVELOPMENT


def get_credential_readiness() -> Dict[str, bool]:
    """Return credential readiness as set/missing flags only."""
    return {
        "alpaca_api_key": bool(config.alpaca_api_key),
        "alpaca_secret_key": bool(config.alpaca_secret_key),
        "angel_one_api_key": bool(config.angel_one_api_key),
        "angel_one_secret_key": bool(config.angel_one_secret_key),
        "angel_one_client_id": bool(config.angel_one_client_id),
        "angel_one_password": bool(config.angel_one_password),
        "angel_one_totp_secret": bool(config.angel_one_totp_secret),
    }


def validate_live_trading_requirements() -> None:
    """Validate required credentials before allowing live order execution."""
    if not config.live_trading_enabled:
        return

    readiness = get_credential_readiness()
    alpaca_ready = readiness["alpaca_api_key"] and readiness["alpaca_secret_key"]
    angel_ready = (
        readiness["angel_one_api_key"]
        and readiness["angel_one_secret_key"]
        and readiness["angel_one_client_id"]
        and readiness["angel_one_password"]
        and readiness["angel_one_totp_secret"]
    )

    if not (alpaca_ready or angel_ready):
        raise ValueError(
            "LIVE_TRADING_ENABLED is true, but no broker has a complete credential set. "
            "Provide credentials for Alpaca and/or Angel One or disable live trading."
        )