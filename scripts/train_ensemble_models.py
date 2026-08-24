"""
Train an ensemble model combining XGBoost, LightGBM, and CatBoost for improved accuracy.
Averages predictions from all three models to balance their strengths.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from loguru import logger
from sklearn.model_selection import TimeSeriesSplit

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.trading_system.models.model_validator import ModelValidator

# Import after adding to path
try:
    from catboost import CatBoostClassifier  # type: ignore[import-not-found]
    catboost_available = True
except ImportError:
    logger.warning("CatBoost not available - will train without it")
    catboost_available = False
    CatBoostClassifier = None  # type: ignore


class EnsembleModel:
    """Weighted ensemble combining XGBoost, LightGBM, and CatBoost."""

    def __init__(
        self,
        xgb_model: Any | None = None,
        lgb_model: Any | None = None,
        cb_model: Any | None = None,
        weights: dict[str, float] | None = None,
    ) -> None:
        self.xgb_model = xgb_model
        self.lgb_model = lgb_model
        self.cb_model = cb_model

        # Default equal weights for all available models
        model_count = sum([xgb_model is not None, lgb_model is not None, cb_model is not None])
        default_weight = 1.0 / max(model_count, 1)

        self.weights = weights or {
            "xgboost": default_weight if xgb_model else 0,
            "lightgbm": default_weight if lgb_model else 0,
            "catboost": default_weight if cb_model else 0,
        }

        # Normalize weights
        total = sum(self.weights.values())
        if total > 0:
            self.weights = {k: v / total for k, v in self.weights.items()}

    def predict(self, X: pd.DataFrame | np.ndarray) -> np.ndarray:
        """Predict using averaged ensemble probabilities."""
        proba = self.predict_proba(X)
        return (proba >= 0.5).astype(int)

    def predict_proba(self, X: pd.DataFrame | np.ndarray) -> np.ndarray:
        """Get ensemble probability by averaging individual model probabilities."""
        probas: list[np.ndarray] = []

        if self.xgb_model is not None and self.weights.get("xgboost", 0) > 0:
            xgb_proba = self.xgb_model.predict_proba(X)[:, 1]
            probas.append(self.weights["xgboost"] * xgb_proba)

        if self.lgb_model is not None and self.weights.get("lightgbm", 0) > 0:
            lgb_proba = self.lgb_model.predict_proba(X)[:, 1]
            probas.append(self.weights["lightgbm"] * lgb_proba)

        if self.cb_model is not None and self.weights.get("catboost", 0) > 0:
            cb_proba = self.cb_model.predict_proba(X)[:, 1]
            probas.append(self.weights["catboost"] * cb_proba)

        return np.sum(probas, axis=0)

    @property
    def feature_importances_(self) -> np.ndarray:
        """Return averaged feature importances."""
        importances: list[np.ndarray] = []

        if self.xgb_model is not None:
            importances.append(self.xgb_model.feature_importances_ * self.weights["xgboost"])

        if self.lgb_model is not None:
            importances.append(self.lgb_model.feature_importances_ * self.weights["lightgbm"])

        if self.cb_model is not None:
            importances.append(self.cb_model.feature_importances_ * self.weights["catboost"])

        return np.sum(importances, axis=0)


def train_ensemble(
    X_train: pd.DataFrame,
    y_train: pd.Series,
    X_test: pd.DataFrame,
    y_test: pd.Series,
) -> dict[str, Any]:
    """Train all three models and create an ensemble."""

    print("\n" + "=" * 80)
    print("ENSEMBLE MODEL TRAINING - XGBoost + LightGBM + CatBoost")
    print("=" * 80 + "\n")

    validator = ModelValidator()

    # Train XGBoost
    print("Training XGBoost...")
    xgb_result: dict[str, Any] = validator.train_and_validate_xgboost(X_train, y_train, X_test, y_test)  # type: ignore
    xgb_model = xgb_result.get("model")
    xgb_accuracy: float = float(xgb_result.get("metrics", {}).get("accuracy", 0))
    print(f"  XGBoost Accuracy: {xgb_accuracy:.4f}\n")

    # Train LightGBM
    print("Training LightGBM...")
    lgb_result: dict[str, Any] = validator.train_and_validate_lightgbm(X_train, y_train, X_test, y_test)  # type: ignore
    lgb_model = lgb_result.get("model")
    lgb_accuracy: float = float(lgb_result.get("metrics", {}).get("accuracy", 0))
    print(f"  LightGBM Accuracy: {lgb_accuracy:.4f}\n")

    # Train CatBoost if available
    cb_model = None
    cb_accuracy = 0
    if catboost_available:
        print("Training CatBoost...")
        try:
            params: dict[str, Any] = {
                "iterations": 200,
                "learning_rate": 0.1,
                "depth": 6,
                "loss_function": "Logloss",
                "eval_metric": "Accuracy",
                "verbose": False,
                "random_state": 42,
            }

            cb_model = CatBoostClassifier(**params)  # type: ignore[operator]
            cb_model.fit(X_train, y_train, eval_set=[(X_test, y_test)], verbose=False)  # type: ignore

            y_pred = cb_model.predict(X_test)  # type: ignore
            from sklearn.metrics import accuracy_score

            cb_accuracy = float(accuracy_score(y_test, y_pred))  # type: ignore[arg-type]
            print(f"  CatBoost Accuracy: {cb_accuracy:.4f}\n")
        except Exception as e:
            logger.warning(f"CatBoost training failed: {e}")
            cb_model = None
    else:
        print("  CatBoost not available - skipping\n")

    # Create ensemble
    print("Creating ensemble...")
    ensemble = EnsembleModel(
        xgb_model=xgb_model,
        lgb_model=lgb_model,
        cb_model=cb_model,  # type: ignore
    )

    y_pred_ensemble = ensemble.predict(X_test)
    ensemble.predict_proba(X_test)  # Verify probabilities are working

    from sklearn.metrics import accuracy_score

    ensemble_accuracy = float(accuracy_score(y_test, y_pred_ensemble))
    print(f"  Ensemble Accuracy: {ensemble_accuracy:.4f}\n")

    # Detailed comparison
    print("=" * 80)
    print("ACCURACY COMPARISON")
    print("=" * 80)
    print(f"  XGBoost       : {xgb_accuracy:.4f}")
    print(f"  LightGBM      : {lgb_accuracy:.4f}")
    if cb_model:
        print(f"  CatBoost      : {cb_accuracy:.4f}")
    print(f"  Ensemble      : {ensemble_accuracy:.4f}")
    print(f"\n  Improvement   : +{ensemble_accuracy - max(xgb_accuracy, lgb_accuracy, cb_accuracy):.4f}")
    print("=" * 80 + "\n")

    return {
        "ensemble": ensemble,
        "xgboost": xgb_model,
        "lightgbm": lgb_model,
        "catboost": cb_model,
        "xgb_accuracy": float(xgb_accuracy),
        "lgb_accuracy": float(lgb_accuracy),
        "cb_accuracy": float(cb_accuracy) if cb_model else 0.0,
        "ensemble_accuracy": float(ensemble_accuracy),
    }


def evaluate_ensemble_walks(
    X: pd.DataFrame,
    y: pd.Series,
    n_splits: int = 5,
) -> dict[str, Any]:
    """Evaluate ensemble using walk-forward validation."""

    print("\n" + "=" * 80)
    print(f"WALK-FORWARD VALIDATION ({n_splits} Folds)")
    print("=" * 80 + "\n")

    tscv = TimeSeriesSplit(n_splits=n_splits)
    fold_results: list[dict[str, Any]] = []

    for fold_idx, (train_idx, test_idx) in enumerate(tscv.split(X)):
        print(f"Fold {fold_idx + 1}/{n_splits}...", end=" ", flush=True)

        X_train_fold, y_train_fold = X.iloc[train_idx], y.iloc[train_idx]
        X_test_fold, y_test_fold = X.iloc[test_idx], y.iloc[test_idx]

        result: dict[str, Any] = train_ensemble(X_train_fold, y_train_fold, X_test_fold, y_test_fold)  # type: ignore

        fold_results.append(
            {
                "fold": fold_idx + 1,
                "xgboost": result["xgb_accuracy"],
                "lightgbm": result["lgb_accuracy"],
                "catboost": result["cb_accuracy"],
                "ensemble": result["ensemble_accuracy"],
            }
        )

        print(f"Ensemble: {result['ensemble_accuracy']:.4f}")

    # Summary
    df_results: pd.DataFrame = pd.DataFrame(fold_results)  # type: ignore
    print("\n" + "=" * 80)
    print("WALK-FORWARD SUMMARY")
    print("=" * 80)
    print(
        f"\nXGBoost  - Mean: {df_results['xgboost'].mean():.4f}, Std: {df_results['xgboost'].std():.4f}"
    )
    print(
        f"LightGBM - Mean: {df_results['lightgbm'].mean():.4f}, Std: {df_results['lightgbm'].std():.4f}"
    )
    if df_results["catboost"].sum() > 0:
        print(
            f"CatBoost - Mean: {df_results['catboost'].mean():.4f}, Std: {df_results['catboost'].std():.4f}"
        )
    print(
        f"Ensemble - Mean: {df_results['ensemble'].mean():.4f}, Std: {df_results['ensemble'].std():.4f}"
    )
    print("=" * 80 + "\n")

    return {
        "fold_results": df_results,
        "mean_ensemble_accuracy": float(df_results["ensemble"].mean()),
        "std_ensemble_accuracy": float(df_results["ensemble"].std()),
    }


if __name__ == "__main__":
    # Quick test with generated data
    print("Ensemble Model Training Script")
    print("This script trains and evaluates an ensemble of XGBoost, LightGBM, and CatBoost")
    print("Usage: python scripts/train_ensemble_models.py [--data-file <path>]\n")

    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--data-file", help="Path to pre-prepared training data (CSV with features and target)")
    args = parser.parse_args()

    if args.data_file:
        print(f"Loading data from {args.data_file}...")
        df = pd.read_csv(args.data_file)
        X = df.drop(columns=["target"])
        y = df["target"]

        evaluate_ensemble_walks(X, y, n_splits=5)
    else:
        print("\nNo data file provided. Use --data-file to train on your dataset.")
        print("Example:")
        print("  python scripts/train_ensemble_models.py --data-file artifacts/training_data.csv")
