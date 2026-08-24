"""Train ML models using live market/news API data configured in .env."""

from __future__ import annotations

import argparse
import asyncio
import importlib
import json
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, cast

import numpy as np
import pandas as pd
import requests
from loguru import logger
from sklearn.model_selection import TimeSeriesSplit
from sklearn.metrics import accuracy_score, f1_score

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.trading_system.core.config import get_config
from src.trading_system.data.angel_one_connector import AngelOneConnector
from src.trading_system.data.alpaca_connector import AlpacaConnector
from src.trading_system.data.finnhub_connector import FinnhubConnector
from src.trading_system.models.feature_engineering import FeatureEngineer
from src.trading_system.models.model_validator import ModelValidator

joblib = cast(Any, importlib.import_module("joblib"))

def _json_default(obj: Any) -> Any:
    """Convert numpy scalar/array types into JSON-serializable primitives."""
    if isinstance(obj, (np.integer, np.floating)):
        return obj.item()
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def _fetch_twelve_data(api_key: str, symbol: str = "AAPL", outputsize: int = 800) -> pd.DataFrame:
    url = "https://api.twelvedata.com/time_series"
    params: dict[str, str | int] = {
        "symbol": symbol,
        "interval": "1day",
        "outputsize": outputsize,
        "apikey": api_key,
    }
    resp = requests.get(url, params=params, timeout=20)
    resp.raise_for_status()
    payload = cast(dict[str, Any], resp.json())
    if payload.get("status") == "error":
        raise RuntimeError(f"Twelve Data error: {payload.get('message', 'unknown')}")

    values = payload.get("values", [])
    if not values:
        raise RuntimeError("Twelve Data returned no time-series values")

    df = pd.DataFrame(values)
    df = df.rename(columns={"datetime": "timestamp"})
    for col in ["open", "high", "low", "close", "volume"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    df = df.sort_values("timestamp").set_index("timestamp")
    return df[["open", "high", "low", "close", "volume"]].dropna()


def _fetch_twelve_data_with_fallbacks(
    api_key: str,
    symbol: str,
    preferred_outputsize: int,
) -> pd.DataFrame:
    """Fetch as much history as possible while gracefully handling plan/limit restrictions."""
    attempts = [preferred_outputsize, 5000, 3000, 2000, 1200, 1000, 800, 500]
    tried_sizes: list[int] = []

    for size in attempts:
        if size in tried_sizes or size <= 0:
            continue
        tried_sizes.append(size)
        try:
            data = _fetch_twelve_data(api_key=api_key, symbol=symbol, outputsize=size)
            if len(data) >= 250:
                logger.info(f"Fetched {len(data)} rows for {symbol} (requested outputsize={size})")
                return data
        except Exception as exc:
            logger.warning(f"Twelve Data fetch attempt failed for {symbol} with outputsize={size}: {exc}")

    raise RuntimeError(
        f"Unable to fetch enough historical rows for {symbol}. Tried outputsize values: {tried_sizes}"
    )


def _fetch_alpaca_data(symbol: str, days: int = 365 * 4) -> pd.DataFrame:
    """Fetch historical OHLCV from Alpaca."""
    try:
        connector = AlpacaConnector()
        return asyncio.run(connector.get_historical_data(symbol, days=days, timeframe='1Day'))
    except Exception as e:
        logger.warning(f"Alpaca historical fetch error for {symbol}: {e}")
        return pd.DataFrame()


def _fetch_angelone_data(symbol: str, years: float = 4.0) -> pd.DataFrame:
    """Fetch historical OHLCV from Angel One (Indian market)."""
    try:
        connector = AngelOneConnector()
        to_date = datetime.now()
        from_date = to_date - timedelta(days=int(years * 365))
        return asyncio.run(connector.get_historical_data(symbol, from_date=from_date, to_date=to_date))
    except Exception as e:
        logger.warning(f"Angel One historical fetch error for {symbol}: {e}")
        return pd.DataFrame()


def _fetch_finnhub_historical(api_key: str, symbol: str, days_back: int = 365 * 4) -> pd.DataFrame:
    """Fetch historical OHLCV from Finnhub."""
    try:
        connector = FinnhubConnector(api_key)
        df = connector.get_candles(symbol, resolution='D', days_back=days_back)
        return df if df is not None else pd.DataFrame()
    except Exception as e:
        logger.warning(f"Finnhub historical fetch error for {symbol}: {e}")
        return pd.DataFrame()


def _fetch_finnhub_quote(api_key: str, symbol: str = "AAPL") -> dict[str, Any]:
    url = "https://finnhub.io/api/v1/quote"
    params: dict[str, str] = {"symbol": symbol, "token": api_key}
    resp = requests.get(url, params=params, timeout=20)
    resp.raise_for_status()
    return cast(dict[str, Any], resp.json())


def _fetch_news_sample(api_key: str) -> dict[str, Any]:
    url = "https://newsapi.org/v2/top-headlines"
    params: dict[str, str | int] = {"country": "us", "pageSize": 5, "apiKey": api_key}
    resp = requests.get(url, params=params, timeout=20)
    resp.raise_for_status()
    payload = cast(dict[str, Any], resp.json())
    if payload.get("status") != "ok":
        raise RuntimeError(f"NewsAPI error: {payload.get('message', 'unknown')}")
    return {
        "status": payload.get("status"),
        "totalResults": payload.get("totalResults", 0),
        "articles": [
            {
                "source": a.get("source", {}).get("name"),
                "title": a.get("title"),
                "publishedAt": a.get("publishedAt"),
            }
            for a in payload.get("articles", [])
        ],
    }


def _build_training_matrix(
    market_data_by_symbol: dict[str, pd.DataFrame],
    min_rows: int,
    label_horizon: int,
    label_min_return: float,
) -> tuple[pd.DataFrame, pd.Series[Any], int]:
    """Create a single training matrix by engineering features independently per symbol."""
    fe = FeatureEngineer()
    feature_frames: list[pd.DataFrame] = []
    total_raw_rows = 0

    for symbol, market_df in market_data_by_symbol.items():
        total_raw_rows += len(market_df)
        features_df = fe.create_technical_features(market_df)

        # Build less noisy labels: ignore tiny moves within +/-label_min_return
        future_return = (features_df["close"].shift(-label_horizon) / features_df["close"]) - 1.0
        features_df["target"] = np.where(
            future_return > label_min_return,
            1,
            np.where(future_return < -label_min_return, 0, np.nan),
        )
        features_df["source_symbol"] = symbol

        cleaned = features_df.replace([np.inf, -np.inf], np.nan).dropna()
        if len(cleaned) == 0:
            logger.warning(f"No clean rows after feature engineering for {symbol}; skipping this symbol")
            continue

        feature_frames.append(cleaned)
        logger.info(f"{symbol}: raw_rows={len(market_df)} cleaned_rows={len(cleaned)}")

    if not feature_frames:
        raise RuntimeError("No usable rows after feature engineering across all symbols")

    full_df = pd.concat(feature_frames, axis=0, ignore_index=False)
    if len(full_df) < min_rows:
        raise RuntimeError(
            f"Insufficient cleaned rows for robust training: {len(full_df)} < required minimum {min_rows}"
        )

    y = full_df["target"].astype(int)
    feature_matrix = full_df.drop(columns=["target", "source_symbol"], errors="ignore")
    numeric_cols = [
        col for col in feature_matrix.columns if pd.api.types.is_numeric_dtype(feature_matrix[col])
    ]
    feature_matrix = feature_matrix[numeric_cols]

    return feature_matrix, y, total_raw_rows


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Train trading models using real API data")
    parser.add_argument(
        "--symbols",
        type=str,
        default="AAPL,MSFT,GOOGL,AMZN,NVDA,TSLA,META,SPY,RELIANCE,TCS,INFY,HDFCBANK,ICICIBANK,SBIN",
        help="Comma-separated symbols to fetch (supports US + IN tickers)",
    )
    parser.add_argument(
        "--years",
        type=float,
        default=4.0,
        help="Years of historical data to fetch (approx; used to compute outputsize)",
    )
    parser.add_argument(
        "--outputsize",
        type=int,
        default=0,
        help="Preferred Twelve Data outputsize per symbol (script falls back if unsupported). Overrides --years when >0.",
    )
    parser.add_argument(
        "--min-clean-rows",
        type=int,
        default=1000,
        help="Minimum cleaned rows required to continue training",
    )
    parser.add_argument(
        "--walk-forward-folds",
        type=int,
        default=5,
        help="Number of TimeSeriesSplit folds for strict benchmark validation (set 0 to skip)",
    )
    parser.add_argument(
        "--label-horizon",
        type=int,
        default=3,
        help="Prediction horizon in bars for target labeling",
    )
    parser.add_argument(
        "--label-min-return",
        type=float,
        default=0.0025,
        help="Minimum absolute return used for label generation (e.g. 0.0025 = 0.25%%)",
    )
    parser.add_argument(
        "--use-angelone",
        action="store_true",
        help="Include Angel One historical data (Indian market) when available",
    )
    parser.add_argument(
        "--use-alpaca",
        action="store_true",
        help="Include Alpaca historical data as a fallback source",
    )
    parser.add_argument(
        "--use-finnhub",
        action="store_true",
        help="Include Finnhub historical data as a fallback source",
    )
    return parser.parse_args()


def _run_walk_forward_validation(
    feature_matrix: pd.DataFrame,
    y: pd.Series[Any],
    model_dir: Path,
    folds: int,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run strict time-series walk-forward benchmark for both models."""
    tscv = TimeSeriesSplit(n_splits=folds)
    fold_rows: list[dict[str, Any]] = []

    for fold_idx, (train_idx, test_idx) in enumerate(tscv.split(feature_matrix), start=1):
        X_train = feature_matrix.iloc[train_idx]
        X_test = feature_matrix.iloc[test_idx]
        y_train = y.iloc[train_idx]
        y_test = y.iloc[test_idx]

        fold_validator: Any = ModelValidator(models_dir=str(model_dir / f"walk_forward_fold_{fold_idx}"))
        xgb_result = fold_validator.train_and_validate_xgboost(X_train, y_train, X_test, y_test)
        lgb_result = fold_validator.train_and_validate_lightgbm(X_train, y_train, X_test, y_test)

        if xgb_result:
            fold_rows.append(
                {
                    "fold": fold_idx,
                    "model": "xgboost",
                    "train_rows": len(X_train),
                    "test_rows": len(X_test),
                    "accuracy": float(xgb_result["metrics"].get("accuracy", 0.0)),
                    "precision": float(xgb_result["metrics"].get("precision", 0.0)),
                    "recall": float(xgb_result["metrics"].get("recall", 0.0)),
                    "f1_score": float(xgb_result["metrics"].get("f1_score", 0.0)),
                    "buy_accuracy": float(xgb_result["metrics"].get("buy_accuracy", 0.0)),
                }
            )

        if lgb_result:
            fold_rows.append(
                {
                    "fold": fold_idx,
                    "model": "lightgbm",
                    "train_rows": len(X_train),
                    "test_rows": len(X_test),
                    "accuracy": float(lgb_result["metrics"].get("accuracy", 0.0)),
                    "precision": float(lgb_result["metrics"].get("precision", 0.0)),
                    "recall": float(lgb_result["metrics"].get("recall", 0.0)),
                    "f1_score": float(lgb_result["metrics"].get("f1_score", 0.0)),
                    "buy_accuracy": float(lgb_result["metrics"].get("buy_accuracy", 0.0)),
                }
            )

    fold_df = pd.DataFrame(fold_rows)
    if fold_df.empty:
        return fold_df, pd.DataFrame()

    summary_df = (
        fold_df.groupby("model", as_index=False)
        .agg(
            folds=("fold", "count"),
            accuracy_mean=("accuracy", "mean"),
            accuracy_std=("accuracy", "std"),
            precision_mean=("precision", "mean"),
            recall_mean=("recall", "mean"),
            f1_mean=("f1_score", "mean"),
            buy_accuracy_mean=("buy_accuracy", "mean"),
        )
        .sort_values("accuracy_mean", ascending=False)
    )

    return fold_df, summary_df


def _extract_up_probability(model: Any, X: pd.DataFrame) -> np.ndarray:
    """Return P(class=1) from any classifier-like model."""
    raw = model.predict_proba(X)
    probs = np.asarray(raw)

    if probs.ndim == 1:
        return probs.astype(float)
    if probs.ndim == 2 and probs.shape[1] >= 2:
        return probs[:, 1].astype(float)
    if probs.ndim == 2 and probs.shape[1] == 1:
        return probs[:, 0].astype(float)

    return np.asarray(probs).reshape(-1).astype(float)


def _tune_decision_threshold(y_true: pd.Series[Any], y_up_prob: np.ndarray) -> dict[str, float]:
    """Tune binary decision threshold for best validation accuracy (with F1 tie-break)."""
    y = y_true.astype(int).to_numpy()
    candidates = np.arange(0.50, 0.751, 0.01)

    best = {
        "threshold": 0.50,
        "accuracy": 0.0,
        "f1_score": 0.0,
        "positive_rate": 0.0,
    }

    for threshold in candidates:
        pred = (y_up_prob >= threshold).astype(int)
        acc = float(accuracy_score(y, pred))
        f1 = float(f1_score(y, pred, zero_division=0))
        pos_rate = float(np.mean(pred == 1))

        if (
            acc > best["accuracy"]
            or (np.isclose(acc, best["accuracy"]) and f1 > best["f1_score"])
        ):
            best = {
                "threshold": float(round(float(threshold), 4)),
                "accuracy": acc,
                "f1_score": f1,
                "positive_rate": pos_rate,
            }

    return best


def _tune_regime_thresholds(
    X_test: pd.DataFrame,
    y_test: pd.Series[Any],
    y_up_prob: np.ndarray,
    default_threshold: float,
) -> dict[str, Any]:
    """Tune decision thresholds per regime when enough samples are available."""
    regime_thresholds: dict[str, Any] = {
        "default": float(default_threshold),
    }

    min_samples = 120

    def _apply_subset(name: str, mask: pd.Series) -> None:
        if int(mask.sum()) < min_samples:
            return
        tuned = _tune_decision_threshold(y_test[mask], y_up_prob[mask.to_numpy()])
        regime_thresholds[name] = float(tuned["threshold"])

    if "volatility_20d" in X_test.columns:
        vol_series = pd.to_numeric(X_test["volatility_20d"], errors="coerce")
        vol_median = float(vol_series.median(skipna=True))
        if np.isfinite(vol_median):
            regime_thresholds["volatility_split"] = vol_median
            _apply_subset("high_volatility", vol_series >= vol_median)
            _apply_subset("low_volatility", vol_series < vol_median)

    if "ema_cross_12_26" in X_test.columns:
        trend_flag = pd.to_numeric(X_test["ema_cross_12_26"], errors="coerce")
        _apply_subset("trending", trend_flag >= 0.5)
        _apply_subset("ranging", trend_flag < 0.5)

    return regime_thresholds


def main() -> int:
    args = _parse_args()
    cfg = get_config()

    # Determine required API keys based on requested sources
    required_keys: dict[str, bool] = {
        "news_api_key": bool(cfg.news_api_key),
        "finnhub_api_key": bool(cfg.finnhub_api_key),
    }

    # Primary historical data source (Twelve Data) is preferred
    required_keys["twelve_data_api_key"] = bool(cfg.twelve_data_api_key)

    # Optional sources requested by flags
    if args.use_angelone:
        required_keys["angel_one_api_key"] = bool(cfg.angel_one_api_key)
        required_keys["angel_one_client_id"] = bool(cfg.angel_one_client_id)
        required_keys["angel_one_password"] = bool(cfg.angel_one_password)
        required_keys["angel_one_totp_secret"] = bool(cfg.angel_one_totp_secret)

    if args.use_alpaca:
        required_keys["alpaca_api_key"] = bool(cfg.alpaca_api_key)
        required_keys["alpaca_secret_key"] = bool(cfg.alpaca_secret_key)

    missing = [name for name, present in required_keys.items() if not present]
    if missing:
        logger.error(f"Missing required API keys/config values: {', '.join(missing)}")
        return 1

    run_ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    artifacts_root = Path("artifacts")
    data_dir = artifacts_root / "data" / run_ts
    model_dir = artifacts_root / "models" / run_ts
    data_dir.mkdir(parents=True, exist_ok=True)
    model_dir.mkdir(parents=True, exist_ok=True)

    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    if not symbols:
        raise RuntimeError("No symbols provided. Pass --symbols like AAPL,MSFT,GOOGL")

    # Determine how much history to fetch (approximate trading days)
    preferred_outputsize = args.outputsize if args.outputsize and args.outputsize > 0 else int(args.years * 252 * 1.1)

    logger.info(
        "Fetching large real-market data from Twelve Data, plus optional Alpaca/AngelOne/Finnhub sources"
    )

    market_data_by_symbol: dict[str, pd.DataFrame] = {}
    for symbol in symbols:
        candidates: list[tuple[str, pd.DataFrame]] = []

        # Primary source: Twelve Data (high coverage)
        if cfg.twelve_data_api_key:
            try:
                df = _fetch_twelve_data_with_fallbacks(
                    cfg.twelve_data_api_key,  # type: ignore[arg-type]
                    symbol=symbol,
                    preferred_outputsize=preferred_outputsize,
                )
                candidates.append(("twelve_data", df))
            except Exception as e:
                logger.warning(f"Twelve Data historical fetch failed for {symbol}: {e}")

        # Optional Indian market history via Angel One
        if args.use_angelone and cfg.angel_one_api_key:
            df = _fetch_angelone_data(symbol, years=args.years)
            if not df.empty:
                candidates.append(("angel_one", df))

        # Optional Alpaca historical data fallback
        if args.use_alpaca:
            df = _fetch_alpaca_data(symbol, days=int(args.years * 365))
            if not df.empty:
                candidates.append(("alpaca", df))

        # Optional Finnhub history fallback
        if args.use_finnhub and cfg.finnhub_api_key:
            df = _fetch_finnhub_historical(cfg.finnhub_api_key, symbol, days_back=int(args.years * 365))
            if not df.empty:
                candidates.append(("finnhub", df))

        if not candidates:
            raise RuntimeError(
                f"Unable to fetch any historical data for {symbol}. Make sure API keys are set and limits are not exceeded."
            )

        # Choose the dataset with the most rows (best coverage)
        source, best_df = max(candidates, key=lambda x: len(x[1]) if x[1] is not None else 0)
        logger.info(f"Selected {source} data for {symbol} ({len(best_df)} rows)")

        market_data_by_symbol[symbol] = best_df

        # Save snapshot for debugging
        best_df.to_csv(data_dir / f"{source}_ohlcv_{symbol}.csv")

    try:
        finnhub_quote = _fetch_finnhub_quote(cfg.finnhub_api_key)  # type: ignore[arg-type]
    except Exception as e:
        logger.warning(f"Finnhub quote fetch failed: {e}")
        finnhub_quote = {}

    try:
        news_sample = _fetch_news_sample(cfg.news_api_key)  # type: ignore[arg-type]
    except Exception as e:
        logger.warning(f"NewsAPI fetch failed: {e}")
        news_sample = {}

    combined_market = pd.concat(
        [df.assign(symbol=symbol) for symbol, df in market_data_by_symbol.items()],
        axis=0,
    )
    combined_market.to_csv(data_dir / "combined_ohlcv.csv")

    (data_dir / "finnhub_quote.json").write_text(json.dumps(finnhub_quote, indent=2), encoding="utf-8")
    (data_dir / "newsapi_sample.json").write_text(json.dumps(news_sample, indent=2), encoding="utf-8")

    logger.info(f"Raw data snapshots saved under {data_dir}")

    feature_matrix, y, total_raw_rows = _build_training_matrix(
        market_data_by_symbol,
        min_rows=args.min_clean_rows,
        label_horizon=args.label_horizon,
        label_min_return=args.label_min_return,
    )

    split_idx = int(len(feature_matrix) * 0.8)
    X_train, X_test = feature_matrix.iloc[:split_idx], feature_matrix.iloc[split_idx:]
    y_train, y_test = y.iloc[:split_idx], y.iloc[split_idx:]
    prices_test = feature_matrix["close"].iloc[split_idx:]

    logger.info(
        f"Total raw rows: {total_raw_rows} | Cleaned rows: {len(feature_matrix)} | "
        f"Training rows: {len(X_train)} | Test rows: {len(X_test)} | Features: {X_train.shape[1]}"
    )

    train_pos = int((y_train == 1).sum())
    train_neg = int((y_train == 0).sum())
    if train_pos == 0 or train_neg == 0:
        raise RuntimeError(
            f"Labeling produced a single class only (pos={train_pos}, neg={train_neg}). "
            "Lower --label-min-return or increase symbol/data coverage."
        )

    scale_pos_weight = train_neg / max(train_pos, 1)
    logger.info(
        f"Training class balance: pos={train_pos}, neg={train_neg}, "
        f"scale_pos_weight={scale_pos_weight:.3f}"
    )

    xgb_params = {
        "objective": "binary:logistic",
        "eval_metric": "logloss",
        "max_depth": 5,
        "learning_rate": 0.05,
        "n_estimators": 400,
        "subsample": 0.85,
        "colsample_bytree": 0.85,
        "min_child_weight": 3,
        "gamma": 0.1,
        "reg_alpha": 0.2,
        "reg_lambda": 1.5,
        "scale_pos_weight": scale_pos_weight,
        "random_state": 42,
    }

    lgb_params = {
        "objective": "binary",
        "metric": "binary_logloss",
        "boosting_type": "gbdt",
        "num_leaves": 31,
        "learning_rate": 0.03,
        "n_estimators": 500,
        "feature_fraction": 0.85,
        "bagging_fraction": 0.85,
        "bagging_freq": 5,
        "min_child_samples": 20,
        "class_weight": "balanced",
        "random_state": 42,
        "verbose": -1,
    }

    cat_pos_weight = float(max(1.0, scale_pos_weight))
    catb_params = {
        "iterations": 500,
        "learning_rate": 0.03,
        "depth": 6,
        "loss_function": "Logloss",
        "eval_metric": "AUC",
        "random_state": 42,
        "verbose": False,
        "use_best_model": True,
        "class_weights": [1.0, cat_pos_weight],
    }

    validator: Any = ModelValidator(models_dir=str(model_dir))

    xgb_result = validator.train_and_validate_xgboost(X_train, y_train, X_test, y_test, params=xgb_params)
    lgb_result = validator.train_and_validate_lightgbm(X_train, y_train, X_test, y_test, params=lgb_params)
    catb_result = validator.train_and_validate_catboost(X_train, y_train, X_test, y_test, params=catb_params)

    if not xgb_result or not lgb_result or not catb_result:
        raise RuntimeError("Model training failed; check logs for details")

    # Save trained models.
    joblib.dump(xgb_result["model"], model_dir / "xgboost_model.joblib")
    joblib.dump(lgb_result["model"], model_dir / "lightgbm_model.joblib")
    joblib.dump(catb_result["model"], model_dir / "catboost_model.joblib")

    # Create and train ensemble model
    logger.info("Creating ensemble model from XGBoost, LightGBM, and CatBoost")
    xgb_acc = float(xgb_result["metrics"].get("accuracy", 0.0))
    lgb_acc = float(lgb_result["metrics"].get("accuracy", 0.0))
    catb_acc = float(catb_result["metrics"].get("accuracy", 0.0))
    ensemble_weights = [max(0.01, xgb_acc), max(0.01, lgb_acc), max(0.01, catb_acc)]

    ensemble = validator.create_ensemble_model(
        xgb_result["model"],
        lgb_result["model"],
        catb_result["model"],
        X_train,
        y_train,
        weights=ensemble_weights,
    )
    joblib.dump(ensemble, model_dir / "ensemble_model.joblib")

    comparison = validator.compare_models(
        {
            "xgboost": xgb_result["model"],
            "lightgbm": lgb_result["model"],
            "catboost": catb_result["model"],
            "ensemble": ensemble,
        },
        X_test,
        y_test,
    )
    comparison.to_csv(model_dir / "model_comparison.csv", index=False)

    best_name = str(comparison.iloc[0]["model_name"]).lower()
    if "ensemble" in best_name:
        best_model = ensemble
    elif "xgboost" in best_name:
        best_model = xgb_result["model"]
    elif "catboost" in best_name:
        best_model = catb_result["model"]
    else:
        best_model = lgb_result["model"]
    backtest = validator.backtest_strategy(best_model, X_test, y_test, prices_test)
    (model_dir / "backtest_results.json").write_text(
        json.dumps(backtest, indent=2, default=_json_default),
        encoding="utf-8",
    )

    validator.save_validation_results(str(model_dir / "validation_results.json"))

    # Tune decision threshold using best model's test-set probabilities
    best_probs = _extract_up_probability(best_model, X_test)
    threshold_tuning = _tune_decision_threshold(y_test, best_probs)
    regime_thresholds = _tune_regime_thresholds(
        X_test=X_test,
        y_test=y_test,
        y_up_prob=best_probs,
        default_threshold=float(threshold_tuning["threshold"]),
    )
    logger.info(
        "Tuned decision threshold: "
        f"{threshold_tuning['threshold']:.2f} "
        f"(accuracy={threshold_tuning['accuracy']:.4f}, "
        f"f1={threshold_tuning['f1_score']:.4f}, "
        f"buy_rate={threshold_tuning['positive_rate']:.4f})"
    )
    logger.info(f"Regime thresholds: {regime_thresholds}")

    training_metadata = {
        "label_horizon": args.label_horizon,
        "label_min_return": args.label_min_return,
        "best_model_name": best_name,
        "threshold_tuning": threshold_tuning,
        "regime_thresholds": regime_thresholds,
        "class_balance": {
            "train_positive": train_pos,
            "train_negative": train_neg,
            "scale_pos_weight": scale_pos_weight,
        },
        "ensemble_weights": {
            "xgboost": ensemble_weights[0],
            "lightgbm": ensemble_weights[1],
            "catboost": ensemble_weights[2],
        },
    }
    (model_dir / "training_metadata.json").write_text(
        json.dumps(training_metadata, indent=2, default=_json_default),
        encoding="utf-8",
    )

    if args.walk_forward_folds > 1:
        logger.info(f"Running strict walk-forward benchmark with {args.walk_forward_folds} folds")
        wf_folds_df, wf_summary_df = _run_walk_forward_validation(
            feature_matrix=feature_matrix,
            y=y,
            model_dir=model_dir,
            folds=args.walk_forward_folds,
        )

        if not wf_folds_df.empty and not wf_summary_df.empty:
            wf_folds_df.to_csv(model_dir / "walk_forward_fold_metrics.csv", index=False)
            wf_summary_df.to_csv(model_dir / "walk_forward_summary.csv", index=False)
            logger.info("Walk-forward benchmark saved")
            logger.info(f"Walk-forward summary:\n{wf_summary_df.to_string(index=False)}")
        else:
            logger.warning("Walk-forward benchmark did not produce usable results")

    logger.info("Training completed successfully")
    logger.info(f"Artifacts saved in {model_dir}")
    logger.info(
        f"Top model: {comparison.iloc[0]['model_name']} | "
        f"Accuracy: {comparison.iloc[0]['accuracy']:.4f}"
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
