# Digital Twin Module - Comprehensive Guide

## Overview

The **Digital Twin** is a virtual replica of your trading system that operates in parallel with live trading. It provides:

- **Real-time Monitoring**: Track model predictions vs actual market outcomes
- **Performance Validation**: Compare paper trading vs live trading performance
- **Model Drift Detection**: Automatically detect when models degrade
- **Stress Testing**: Test model robustness under extreme market scenarios
- **Risk Prevention**: Identify issues before they impact live trading

## Architecture

### Core Components

#### 1. **DigitalTwin** (`digital_twin.py`)
Main engine that tracks:
- Prediction accuracy and confidence
- Paper vs live trading divergence
- Model drift over time
- Real-time performance metrics

```python
from src.trading_system.analytics.digital_twin import DigitalTwin

twin = DigitalTwin(
    window_size=100,           # Track last 100 predictions
    drift_threshold=0.05,      # Alert if accuracy drops >5%
    artifacts_dir="artifacts/digital_twin"
)

# Record predictions
twin.record_prediction(
    symbol="AAPL",
    prediction=1,              # Buy signal
    confidence=0.75,
    actual=1                   # Actual outcome
)

# Get metrics
metrics = twin.get_real_time_metrics()
print(f"Accuracy: {metrics['prediction_accuracy']:.2%}")
print(f"Drift Score: {metrics['drift_score']:.4f}")
```

#### 2. **StressTestSimulator** (`digital_twin.py`)
Simulate trading under extreme conditions:
- Market crashes (-20% to -30%)
- High volatility regimes (2-3x normal)
- Black swan events
- Flash crashes
- Rapid recovery scenarios

```python
from src.trading_system.analytics.digital_twin import StressTestSimulator

simulator = StressTestSimulator(model=ensemble_model)

# Add custom scenarios
simulator.add_scenario(
    name="market_crash",
    data=historical_data,
    volatility_multiplier=2.0,
    price_shock=-0.20
)

# Run all scenarios
results = simulator.run_scenarios(feature_engineer)
```

#### 3. **DriftDetector** (`digital_twin.py`)
Monitor model degradation:
- Tracks prediction accuracy over time
- Detects confidence calibration issues
- Identifies regime changes
- Provides retraining recommendations

```python
from src.trading_system.analytics.digital_twin import DriftDetector

detector = DriftDetector(
    baseline_accuracy=0.53,    # Your baseline from training
    window_size=100
)

# Update with each prediction
analysis = detector.update(
    prediction=1,
    actual=1,
    confidence=0.75
)

if analysis["drift_detected"]:
    print(analysis["recommendation"])
```

#### 4. **DigitalTwinOrchestrator** (`digital_twin_orchestrator.py`)
Coordinates all digital twin operations:
- Centralized monitoring and reporting
- System health status
- Stress test management
- Recommendation engine

```python
from src.trading_system.analytics.digital_twin_orchestrator import (
    DigitalTwinOrchestrator
)

orchestrator = DigitalTwinOrchestrator(
    model=ensemble_model,
    feature_engineer=feature_engineer,
    window_size=100,
    drift_threshold=0.05
)

# Start monitoring
await orchestrator.start_monitoring(check_interval=60)

# Record predictions
result = orchestrator.record_live_prediction(
    symbol="AAPL",
    prediction=1,
    confidence=0.75,
    actual=1
)

# Get system health
health = orchestrator.get_health_report()
print(health["system_status"])
for rec in health["recommendations"]:
    print(f"  • {rec}")

# Run stress tests
orchestrator.setup_stress_tests(historical_data)
stress_results = orchestrator.run_stress_tests()
```

## Key Features

### 1. Real-time Performance Monitoring

```
┌─────────────────────────────────────────┐
│       Digital Twin Real-time Metrics    │
├─────────────────────────────────────────┤
│ Total Predictions:          245          │
│ Correct Predictions:        130          │
│ Prediction Accuracy:        53.06%       │
│ Average Confidence:         0.7234       │
│ Drift Score:                0.0215       │
│ Paper vs Live Diff:         $125.42      │
└─────────────────────────────────────────┘
```

### 2. Model Drift Detection

```
Historical Accuracy:    53.2%
Recent Accuracy:        51.8%
Drift Score:            0.0140 ✓ STABLE

Confidence Calibration:
  - Average Confidence:  0.724
  - Actual Accuracy:     0.518
  - Calibration Error:   0.206 ⚠️ WARNING
```

### 3. Paper vs Live Comparison

```
Symbol: AAPL
  Paper PnL:        +$250.32
  Live PnL:         +$180.15
  Divergence:       28.1% (MODERATE)
  
Symbol: MSFT
  Paper PnL:        +$420.50
  Live PnL:         +$415.30
  Divergence:       1.2% (MINIMAL)
```

### 4. Stress Test Results

```
Scenario                Vol. Multi    Price Shock    Buy Signals    Avg Conf
─────────────────────────────────────────────────────────────────────────
Base Case               1.0x          0%            45             0.7234
Increased Volatility    1.5x          0%            52             0.6895
High Volatility         2.0x          0%            61             0.6412
Market Crash            2.0x         -20%           38             0.5823
Black Swan              3.0x         -30%           18             0.4921
Flash Crash             3.0x         -10%           42             0.5634
Rapid Recovery          1.5x         +15%           56             0.7156
```

## Integration with Your Trading System

### Adding to Main Trading Loop

```python
from src.trading_system.analytics.digital_twin_orchestrator import (
    DigitalTwinOrchestrator
)

# Initialize
twin_orchestrator = DigitalTwinOrchestrator(
    model=ensemble_model,
    feature_engineer=feature_engineer
)

# In your main trading loop
async def execute_trade(symbol, price):
    # Generate prediction
    prediction = ensemble_model.predict(features)
    confidence = ensemble_model.predict_proba(features)[0, 1]
    
    # Record in digital twin
    twin_orchestrator.record_live_prediction(
        symbol=symbol,
        prediction=prediction,
        confidence=confidence
    )
    
    # Execute trade
    if prediction == 1:
        # Buy logic
        paper_pnl = await paper_trading.open_position(symbol)
        live_pnl = await live_broker.open_position(symbol)
        
        # Compare strategies
        twin_orchestrator.compare_trading_strategies(
            paper_pnl=paper_pnl,
            live_pnl=live_pnl,
            symbol=symbol
        )
    
    # Check system health
    health = twin_orchestrator.get_health_report()
    if "CRITICAL" in health["system_status"]:
        logger.critical("System health compromised!")
        # Pause trading, alert user
```

## System Health Status Guide

### 🟢 HEALTHY - Normal Operation
- Prediction accuracy: >50%
- Drift score: <0.05
- No drift detected by detector
- System is operating normally

### 🟡 CAUTION - Below Baseline
- Prediction accuracy: 45-50%
- Minor drift detected
- Investigate trading conditions
- Monitor closely

### 🟠 WARNING - Drift Detected
- Drift threshold exceeded
- Accuracy declining noticeably
- Consider retraining
- Increase monitoring frequency

### 🔴 CRITICAL - Low Accuracy
- Prediction accuracy: <45%
- Major drift detected
- Immediate retraining required
- Consider pausing live trading

## Actionable Recommendations

The system automatically generates recommendations:

| Condition | Recommendation |
|-----------|-----------------|
| Drift threshold exceeded | Model retraining recommended |
| Accuracy decline >15% | ALERT: Retrain model immediately |
| Accuracy decline >10% | WARNING: Monitor closely, prepare retraining |
| Calibration error >20% | Recalibrate confidence thresholds |
| Paper vs Live divergence >20% | Investigate trading strategy differences |
| Accuracy <50% | Consider parameter tuning or refinement |

## Performance Monitoring Reports

Digital Twin generates JSON reports saved to `artifacts/digital_twin/`:

```json
{
  "timestamp": "2026-03-16T14:30:45.123456",
  "summary": {
    "total_predictions": 245,
    "correct_predictions": 130,
    "accuracy": 0.5306,
    "avg_confidence": 0.7234,
    "drift_score": 0.0215
  },
  "prediction_distribution": {
    "buy_signals": 98,
    "sell_signals": 76,
    "hold_signals": 71
  },
  "drift_analysis": {
    "status": "stable",
    "drift_detected": false,
    "recent_accuracy": 0.528,
    "accuracy_decline": 0.002
  }
}
```

## Demo Script

Run the demonstration:

```bash
python scripts/demo_digital_twin.py
```

Expected output shows:
- Real-time prediction recording
- Performance metrics
- Drift analysis
- Paper vs Live comparison
- Stress test scenarios
- System health report

## Best Practices

1. **Start monitoring early** - Initialize digital twin at system startup
2. **Regular stress tests** - Run stress tests weekly to validate robustness
3. **Set appropriate thresholds** - Calibrate drift_threshold for your models
4. **Review metrics daily** - Check system health reports in morning
5. **Act on recommendations** - Follow system recommendations for retraining
6. **Monitor paper vs live** - Investigate divergence to identify issues
7. **Archive reports** - Keep historical reports for analysis
8. **Communicate alerts** - Alert team when system status changes

## Advanced Usage

### Custom Stress Scenarios

```python
# Create scenario for specific market event
orchestrator.stress_simulator.add_scenario(
    name="fed_rate_hike",
    data=historical_data,
    volatility_multiplier=1.8,
    price_shock=-0.12
)
```

### Monitoring Integration

```python
# Log health status to monitoring service
health = orchestrator.get_health_report()

monitoring_service.send_metric(
    name="twin.system_status",
    value=health["system_status"],
    timestamp=datetime.now()
)

for metric_name, value in health["real_time_metrics"].items():
    monitoring_service.send_metric(
        name=f"twin.{metric_name}",
        value=value,
        timestamp=datetime.now()
    )
```

### Automated Retraining

```python
# Trigger retraining if drift detected
health = orchestrator.get_health_report()

if "CRITICAL" in health["system_status"]:
    logger.critical("Triggering model retraining...")
    
    # Pause trading
    await trading_system.pause()
    
    # Retrain models
    await retrain_ensemble_models()
    
    # Resume trading
    await trading_system.resume()
```

## Troubleshooting

### High Drift Score
- **Cause**: Model predictions diverging from reality
- **Solution**: Check for market regime changes, retrain model

### Low Prediction Accuracy
- **Cause**: Model not capturing market patterns
- **Solution**: Review feature engineering, add new features

### Paper vs Live Divergence
- **Cause**: Slippage, commission, or execution differences
- **Solution**: Adjust paper trading simulation parameters

### Stress Test Failures
- **Cause**: Model unstable under extreme conditions
- **Solution**: Increase feature robustness, add regularization

## Files Generated

```
artifacts/digital_twin/
├── metrics_20260316_143045.json    # Timestamped metrics
├── metrics_20260316_140530.json
├── metrics_20260316_135015.json
└── ...
```

## Performance Impact

- **Memory**: ~500KB per 1000 predictions (with window_size=100)
- **CPU**: <1% overhead for monitoring
- **I/O**: ~10KB per metrics dump (once per minute)

## Version Info

- **Version**: 1.0.0
- **Python**: 3.11+
- **Dependencies**: pandas, numpy, loguru
- **Status**: Production Ready
