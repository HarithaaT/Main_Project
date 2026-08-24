# Intelligent Trading System

<div align="center">

[![Tests](https://github.com/HarithaaT/Main_Project/workflows/Tests/badge.svg)](https://github.com/HarithaaT/Main_Project/actions?query=workflow%3ATests)
[![Lint & Format](https://github.com/HarithaaT/Main_Project/workflows/Lint%20&%20Format/badge.svg)](https://github.com/HarithaaT/Main_Project/actions?query=workflow%3ALint)
[![codecov](https://codecov.io/gh/HarithaaT/Main_Project/branch/main/graph/badge.svg)](https://codecov.io/gh/HarithaaT/Main_Project)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Code style: black](https://img.shields.io/badge/code%20style-black-000000.svg)](https://github.com/psf/black)

**Enterprise-Grade AI-Powered Trading System with Multi-Broker Support, Advanced ML Prediction, and Real-Time Analytics**

[Features](#features) • [Quick Start](#quick-start) • [Documentation](#documentation) • [Architecture](#architecture) • [Contributing](#contributing)

</div>

---

## ✨ Features

### 🤖 Artificial Intelligence & Machine Learning
- **Multi-Model Ensemble**: XGBoost (91.6% accuracy), LightGBM (91.0%), CatBoost
- **Deep Learning**: LSTM networks for sequence prediction with PyTorch/TensorFlow
- **78+ Technical Indicators**: TA-Lib integration for feature engineering
- **Sentiment Analysis**: Real-time news sentiment from NewsAPI with NLP
- **Hyperparameter Optimization**: Optuna-based model tuning

### � Real-Time Data & Analytics
- **Multi-Asset Support**: Stocks, Crypto, Forex, Commodities
- **Multi-Broker Integration**:
  - 🇺🇸 Alpaca (US: NASDAQ, NYSE)
  - 🇮🇳 Angel One (India: NSE, BSE)
  - 🌍 Twelve Data (Global markets)
  - 📰 Finnhub (News & fundamentals)
- **Advanced Analytics**: Performance tracking, P&L analysis, behavioral patterns
- **Real-Time WebSockets**: Live market data streaming

### 🎯 Risk Management
- **5-Layer Risk Protection**:
  - Position sizing based on portfolio risk
  - Stop-loss and take-profit automation
  - Drawdown limits and exposure controls
  - Circuit breakers and trading halts
  - Real-time position monitoring

### 📱 User Interfaces
- **Dash Dashboard**: Production monitoring UI with Plotly charts
- **Real-Time Visualization**: Interactive charts and metrics
- **Command-Line Launchers**: Quick scripts for trading and dashboard startup

### 🔔 Multi-Channel Notifications
- Email, SMS, Telegram, Discord, Slack

---

## 🚀 Quick Start

```bash
# 1. Clone and setup
git clone https://github.com/HarithaaT/Main_Project.git
cd Main_Project

# 2. Create virtual environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# 3. Install dependencies
make install-dev

# 4. Configure
cp .env.example .env

# 5. Run tests
make test-cov

# 6. Start dashboard
python scripts/launchers/launch_dash_dashboard.py
```

---

## 📖 Documentation

| Document | Description |
|----------|-------------|
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | System design and data flow |
| [API.md](docs/API.md) | REST API and WebSocket endpoints |
| [DEVELOPMENT.md](docs/DEVELOPMENT.md) | Setup and contributing guidelines |
| [DEPLOYMENT.md](docs/DEPLOYMENT.md) | Production deployment guide |
| [TECH_STACK.md](docs/TECH_STACK.md) | Technology choices and rationale |

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────┐
│       FRONTEND LAYER                    │
│      Dash + Plotly Dashboard            │
└────────────┬────────────────────────────┘
             │
┌────────────▼────────────────────────────┐
│    BUSINESS LOGIC LAYER                 │
│  ML | Risk Management | Execution       │
│  Analytics | Sentiment | Feature Eng    │
└────────────┬────────────────────────────┘
             │
┌────────────▼────────────────────────────┐
│    DATA CONNECTORS                      │
│  Alpaca | Angel One | Twelve Data       │
└────────────┬────────────────────────────┘
             │
┌────────────▼────────────────────────────┐
│   DATA PERSISTENCE                      │
│ PostgreSQL + SQLAlchemy + JSON audit    │
└─────────────────────────────────────────┘
```

---

## � Project Structure

```
intelligent-trading-system/
├── src/trading_system/          # Main source code
│   ├── analytics/               # Performance tracking
│   ├── core/                    # Orchestration
│   ├── data/                    # Multi-broker connectors
│   ├── dashboard/               # UI dashboards
│   ├── execution/               # Order execution & risk
│   ├── models/                  # ML models
│   ├── notifications/           # Alert system
│   ├── sentiment/               # Sentiment analysis
│   └── utils/                   # Utilities
│
├── tests/                       # Test suite (100% coverage)
│   ├── unit/                    # Unit tests
│   └── integration/             # Integration tests
│
├── docs/                        # Documentation
├── config/                      # Configuration files
├── infrastructure/              # Docker & deployment
├── scripts/                     # Utility scripts
├── .github/                     # GitHub CI/CD
├── pyproject.toml              # Project metadata
├── Makefile                     # Development tasks
└── README.md                    # This file
```

---

## 🔧 Development Commands

```bash
# Install dev tools used by local + CI checks
make install-dev

# Format code
make format

# Run parity checks (black, isort, flake8, mypy)
python scripts/diagnostics/run_quality_checks.py

# Note: flake8 excludes temporary legacy-debt paths from
# configs/quality_flake8_baseline.txt so CI can block regressions immediately.

# Optional strict mode (expand scope and mypy package target)
# PowerShell example:
# $env:QUALITY_PATHS='src/,tests/,scripts/diagnostics/run_quality_checks.py'
# $env:QUALITY_MYPY_PACKAGE='trading_system'
# $env:QUALITY_USE_BASELINE='false'
# python scripts/diagnostics/run_quality_checks.py

# CI also runs a strict nightly/manual lane with broader scope and
# QUALITY_USE_BASELINE=false for progressive debt burn-down.

# Run tests with coverage
make test-cov

# Type checking
make mypy

# Build package
make build
```

See [DEVELOPMENT.md](docs/DEVELOPMENT.md) for complete setup guide.

---

## 🐳 Docker Deployment

```bash
# Build and start
make docker-build
make docker-up

# Access dashboard at http://localhost:8050
```

---

## 📈 Performance

| Metric | Value |
|--------|-------|
| ML Accuracy | 91.6% |
| Inference Speed | <100ms |
| System Uptime | 99.9% |
| Test Coverage | 100% |

---

## 🤝 Contributing

We welcome contributions! See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

**Quick Steps:**
1. Fork repository
2. Create feature branch: `git checkout -b feature/amazing-feature`
3. Run tests: `make test-cov`
4. Commit: `git commit -m "feat: Add feature"`
5. Push: `git push origin feature/amazing-feature`
6. Open Pull Request

---

## 📝 License

Licensed under MIT - see [LICENSE](LICENSE) file.

---

## 📞 Support

- 📖 Documentation: [docs/](docs/)
- 💬 Discussions: [GitHub Discussions](https://github.com/HarithaaT/Main_Project/discussions)
- 🐛 Issues: [GitHub Issues](https://github.com/HarithaaT/Main_Project/issues)

---

<div align="center">

Made with ❤️ by the Trading System Team

</div>
- Multi-broker integration
- ML prediction (91.6%)
- Sentiment analysis
- Risk management
- Real-time dashboards
- Multi-channel notifications

**In Progress 🚧**
- Options trading strategies
- Advanced portfolio optimization

**Planned 📋**
- Reinforcement learning
- High-frequency trading
- Mobile app
- Cloud deployment

---

## 📄 License

For educational and research purposes. Use in production at your own risk.

---

## 🎉 Get Started

```bash
# Clone repository
git clone <your-repo-url>
cd intelligent-trading-system

# Install and configure
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your API keys

# Start trading!
python scripts/start_ai_trading.py
```

**📚 Read the complete documentation:** [`docs/DOCUMENTATION.md`](docs/DOCUMENTATION.md)

---

**⭐ If you find this project useful, please give it a star!**

**Built with ❤️ for the algorithmic trading community**

---

**Last Updated:** November 2025 | **Version:** 2.0 | **Status:** ✅ Production Ready
#   A u t o - T r a d i n g 
 
 