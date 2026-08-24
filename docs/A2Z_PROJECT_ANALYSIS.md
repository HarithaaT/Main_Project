# A-to-Z Project Analysis (Current State)

## A. Architecture

- Core runtime is in `main.py` with orchestration, risk management, ML inference, audit logging, and digital twin hooks.
- Multi-market connectivity is abstracted through `src/trading_system/core/orchestrator.py`.
- Data connectors include Alpaca and Angel One in `src/trading_system/data/`.
- Dashboard is Dash-based in `src/trading_system/dashboard/dash_trading_dashboard.py`.

## B. Modes and Execution Paths

- Simulation exists as a separate script: `scripts/run_simulation_test.py`.
- Live/AI launchers (`scripts/start_live_trading.py` and `scripts/start_ai_trading.py`) both run `main.py`.
- In `main.py`, order execution is gated by `live_trading_enabled`.
- Paper-trade audit logging is active through `PaperTradeLogger` when enabled.

## C. Risk and Safety

- Risk controls exist in `src/trading_system/execution/risk_manager.py`:
- Position sizing, order validation, daily loss checks, stop-loss handling, and emergency close functions.
- Live trading credential validation exists in `src/trading_system/core/config.py`.

## D. Digital Twin and Monitoring

- Digital twin subsystem exists and is integrated in runtime:
- `src/trading_system/analytics/digital_twin.py`
- `src/trading_system/analytics/digital_twin_orchestrator.py`
- Runtime records paper-vs-live comparisons and model drift-related health signals.

## E. Dashboard Reality Check

- Dashboard has UI mode toggle and advanced visuals.
- Large parts of displayed values are currently demo/sample/static/randomized data.
- Order buttons currently return demo alerts instead of placing real/paper orders.
- Settings save is currently UI-only and not persisted.
- No dedicated end-user flow for:
- Practice/Paper/Real progression.
- Readiness unlock gate for live mode.
- Digital twin health/readiness card for non-technical users.
- Emergency stop workflow in dashboard.

## F. Non-Developer Readiness Gaps

- Missing simplified user journey and language mapping (Practice/Real/Health).
- Missing hard live unlock rules in dashboard UX.
- Missing persistent user-level settings and safety state.

## G. Priority Implementation Plan

1. Introduce explicit user-facing mode model in dashboard (Practice, Paper, Live).
2. Add readiness scoring and live unlock gate.
3. Add digital twin/system health panel with plain-language status.
4. Add emergency stop control and enforce it on mode switching.
5. Persist settings and safety state to local data file.
6. Replace demo-only behavior with real data where available (positions/PnL) and safe fallbacks.

## H. Risks and Constraints

- Broker-dependent operations may fail in environments without credentials/market connectivity.
- Dash callbacks are synchronous; async broker calls must be bridged carefully.
- Existing architecture uses both simulation/demo and runtime flows; some UX states need safe fallback logic.

## I. Implementation Scope for This Iteration

This iteration will implement the above dashboard gaps without breaking existing runtime behavior.
