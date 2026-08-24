"""Runtime loading and inference for trained trading models."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any, Optional

import joblib
import numpy as np
import pandas as pd
from loguru import logger
from sklearn.exceptions import NotFittedError
from sklearn.utils.validation import check_is_fitted


@dataclass
class PredictionResult:
    """Prediction payload used by the runtime trading loop."""

    signal: int
    confidence: float
    model_name: str


class RuntimeWeightedEnsemble:
    """Lightweight ensemble wrapper for runtime inference from fitted base models."""

    def __init__(self, models: list[tuple[str, Any, float]]) -> None:
        self.models = models
        self.feature_names_in_ = getattr(models[0][1], "feature_names_in_", None) if models else None

    def predict_proba(self, X: pd.DataFrame) -> np.ndarray:
        weighted_up = np.zeros(len(X), dtype=float)
        total_weight = 0.0

        for _, model, weight in self.models:
            raw = model.predict_proba(X)
            probs = np.asarray(raw)
            if probs.ndim == 1:
                up = probs
            else:
                up = probs[:, 1]

            weighted_up += weight * up
            total_weight += weight

        if total_weight <= 0:
            up = np.full(len(X), 0.5, dtype=float)
        else:
            up = weighted_up / total_weight

        down = 1.0 - up
        return np.column_stack([down, up])


class RuntimeModelPredictor:
    """Loads the most recent trained model artifact and produces signals."""

    MODEL_FILE_MAP = {
        "ensemble": "ensemble_model.joblib",
        "xgboost": "xgboost_model.joblib",
        "lightgbm": "lightgbm_model.joblib",
        "catboost": "catboost_model.joblib",
    }
    MODEL_PRIORITY = ["ensemble", "lightgbm", "xgboost", "catboost"]

    def __init__(
        self,
        artifacts_dir: str = "artifacts/models",
        explicit_model_path: Optional[str] = None,
        confidence_threshold: float = 0.60,
        use_trained_threshold: bool = True,
    ):
        self.artifacts_dir = Path(artifacts_dir)
        self.explicit_model_path = Path(explicit_model_path) if explicit_model_path else None
        self.confidence_threshold = confidence_threshold
        self._default_threshold = confidence_threshold
        self.use_trained_threshold = use_trained_threshold
        self._regime_thresholds: dict[str, float] = {}
        self._volatility_split: Optional[float] = None
        self.model: Any = None
        self.model_name: Optional[str] = None
        self.model_path: Optional[Path] = None
        self._load_error: Optional[str] = None

        self._load_model()

    @property
    def load_error(self) -> Optional[str]:
        return self._load_error

    def is_ready(self) -> bool:
        return self.model is not None and self.model_name is not None

    def predict(self, features: pd.Series) -> Optional[PredictionResult]:
        """Predict buy/sell/hold from a single feature row."""
        if not self.is_ready():
            return None

        feature_frame = self._prepare_feature_frame(features)

        try:
            probability_up = self._predict_probability(feature_frame)
        except NotFittedError as exc:
            if not self._recover_from_inference_error(exc):
                raise
            probability_up = self._predict_probability(feature_frame)
        dynamic_threshold = self._resolve_confidence_threshold(features)
        signal = self._probability_to_signal(probability_up, dynamic_threshold)
        confidence = max(probability_up, 1.0 - probability_up)

        return PredictionResult(
            signal=signal,
            confidence=confidence,
            model_name=self.model_name or "unknown",
        )

    def _load_model(self) -> None:
        try:
            resolved = self._resolve_model_path()
            if resolved is None:
                self._load_error = "No trained model artifacts were found."
                return

            model_name, model_path = resolved
            if self._activate_model(model_name, model_path):
                self._load_threshold_from_metadata(model_path.parent)
                logger.info(f"Loaded runtime ML model: {self.model_name} from {self.model_path}")
                return

            runtime_ensemble = self._build_runtime_ensemble(model_path.parent)
            if runtime_ensemble is not None:
                self.model = runtime_ensemble
                self.model_name = "runtime_ensemble"
                self.model_path = model_path.parent / "runtime_ensemble"
                self._load_error = None
                logger.warning(
                    f"Primary model was unusable. Built runtime ensemble from fitted base models in {model_path.parent}"
                )
                return

            fallback = self._find_fallback_model(model_path.parent, excluded_paths={model_path})
            if fallback and self._activate_model(*fallback):
                self._load_threshold_from_metadata(model_path.parent)
                logger.warning(
                    f"Primary model was unusable. Falling back to {self.model_name} from {self.model_path}"
                )
                return

            self._load_error = f"Unable to load a usable model from run directory: {model_path.parent}"
        except Exception as exc:
            self._load_error = str(exc)
            logger.warning(f"Unable to load runtime ML model: {exc}")

    def _resolve_model_path(self) -> Optional[tuple[str, Path]]:
        if self.explicit_model_path:
            if self.explicit_model_path.exists():
                return self._infer_model_name(self.explicit_model_path), self.explicit_model_path
            raise FileNotFoundError(f"Configured model file not found: {self.explicit_model_path}")

        if not self.artifacts_dir.exists():
            return None

        candidate_dirs = sorted(
            [path for path in self.artifacts_dir.iterdir() if path.is_dir()],
            key=lambda path: path.name,
            reverse=True,
        )
        for run_dir in candidate_dirs:
            resolved = self._resolve_model_from_run_dir(run_dir)
            if resolved is not None:
                return resolved

        return None

    def _resolve_model_from_run_dir(self, run_dir: Path) -> Optional[tuple[str, Path]]:
        comparison_path = run_dir / "model_comparison.csv"
        if comparison_path.exists():
            try:
                comparison = pd.read_csv(comparison_path)
                if not comparison.empty and "model_name" in comparison.columns:
                    model_name = str(comparison.iloc[0]["model_name"]).strip().lower()
                    model_file = self.MODEL_FILE_MAP.get(model_name)
                    if model_file:
                        candidate = run_dir / model_file
                        if candidate.exists():
                            return model_name, candidate
            except (pd.errors.EmptyDataError, ValueError) as exc:
                logger.warning(
                    f"Skipping invalid comparison file at {comparison_path}: {exc}"
                )

        for model_name in self.MODEL_PRIORITY:
            filename = self.MODEL_FILE_MAP[model_name]
            candidate = run_dir / filename
            if candidate.exists():
                return model_name, candidate

        return None

    def _prepare_feature_frame(self, features: pd.Series) -> pd.DataFrame:
        expected_columns = self._get_expected_columns(features)
        row = {}
        for column in expected_columns:
            value = features.get(column, np.nan)
            row[column] = self._coerce_numeric(value)
        return pd.DataFrame([row], columns=expected_columns)

    def _get_expected_columns(self, features: pd.Series) -> list[str]:
        feature_names = getattr(self.model, "feature_names_in_", None)
        if feature_names is not None:
            return [str(column) for column in feature_names]

        return [str(column) for column in features.index]

    def _predict_probability(self, feature_frame: pd.DataFrame) -> float:
        if hasattr(self.model, "predict_proba"):
            raw_probabilities = self.model.predict_proba(feature_frame)
            probabilities = np.asarray(raw_probabilities)

            if probabilities.ndim == 0:
                return float(probabilities)

            if probabilities.ndim == 1:
                if probabilities.size == 1:
                    return float(probabilities[0])
                return float(probabilities[1])

            first_row = probabilities[0]
            if first_row.size == 1:
                return float(first_row[0])
            return float(first_row[1])

        prediction = self.model.predict(feature_frame)[0]
        return float(prediction)

    def _probability_to_signal(self, probability_up: float, threshold: Optional[float] = None) -> int:
        decision_threshold = threshold if threshold is not None else self.confidence_threshold

        if probability_up >= decision_threshold:
            return 1
        if probability_up <= 1.0 - decision_threshold:
            return -1
        return 0

    def _infer_model_name(self, model_path: Path) -> str:
        stem = model_path.stem.lower()
        for model_name in self.MODEL_FILE_MAP:
            if model_name in stem:
                return model_name
        return stem

    def _coerce_numeric(self, value: Any) -> float:
        if value is None:
            return np.nan
        try:
            return float(value)
        except (TypeError, ValueError):
            return np.nan

    def _load_threshold_from_metadata(self, run_dir: Path) -> None:
        if not self.use_trained_threshold:
            return

        metadata_path = run_dir / "training_metadata.json"
        if not metadata_path.exists():
            return

        try:
            payload = json.loads(metadata_path.read_text(encoding="utf-8"))
            tuned = payload.get("threshold_tuning", {})
            threshold = tuned.get("threshold")
            if threshold is None:
                threshold = None

            if threshold is not None:
                tuned_value = float(threshold)
            else:
                tuned_value = self.confidence_threshold

            if 0.5 <= tuned_value <= 0.95:
                # Auto-apply tuned threshold only when caller is using default threshold.
                if np.isclose(self.confidence_threshold, self._default_threshold):
                    self.confidence_threshold = tuned_value
                    logger.info(
                        f"Applied tuned confidence threshold {tuned_value:.2f} from {metadata_path}"
                    )

            regime_payload = payload.get("regime_thresholds", {})
            if isinstance(regime_payload, dict):
                self._regime_thresholds = {}
                for key in ["high_volatility", "low_volatility", "trending", "ranging"]:
                    value = regime_payload.get(key)
                    if value is None:
                        continue
                    numeric = float(value)
                    if 0.5 <= numeric <= 0.95:
                        self._regime_thresholds[key] = numeric

                split_value = regime_payload.get("volatility_split")
                if split_value is not None:
                    split = float(split_value)
                    if np.isfinite(split):
                        self._volatility_split = split
        except Exception as exc:
            logger.warning(f"Unable to load trained threshold from {metadata_path}: {exc}")

    def _resolve_confidence_threshold(self, features: pd.Series) -> float:
        threshold = self.confidence_threshold

        # Volatility regime adjustment
        if self._volatility_split is not None:
            vol = self._coerce_numeric(features.get("volatility_20d"))
            if np.isfinite(vol):
                if vol >= self._volatility_split and "high_volatility" in self._regime_thresholds:
                    threshold = self._regime_thresholds["high_volatility"]
                elif vol < self._volatility_split and "low_volatility" in self._regime_thresholds:
                    threshold = self._regime_thresholds["low_volatility"]

        # Trend regime adjustment (blend to avoid sharp flips)
        trend = self._coerce_numeric(features.get("ema_cross_12_26"))
        if np.isfinite(trend):
            if trend >= 0.5 and "trending" in self._regime_thresholds:
                threshold = 0.5 * threshold + 0.5 * self._regime_thresholds["trending"]
            elif trend < 0.5 and "ranging" in self._regime_thresholds:
                threshold = 0.5 * threshold + 0.5 * self._regime_thresholds["ranging"]

        # Keep threshold bounded for stable behavior.
        return float(min(0.95, max(0.5, threshold)))

    def _activate_model(self, model_name: str, model_path: Path) -> bool:
        model = joblib.load(model_path)
        if not self._is_model_usable(model):
            logger.warning(f"Skipping unusable model artifact: {model_name} at {model_path}")
            return False

        self.model = model
        self.model_name = model_name
        self.model_path = model_path
        self._load_error = None
        return True

    def _is_model_usable(self, model: Any) -> bool:
        if hasattr(model, "fit") and hasattr(model, "predict"):
            try:
                check_is_fitted(model)
            except TypeError:
                return True
            except NotFittedError:
                return False
            except Exception:
                return True
        return True

    def _find_fallback_model(
        self,
        run_dir: Path,
        excluded_paths: Optional[set[Path]] = None,
    ) -> Optional[tuple[str, Path]]:
        excluded = excluded_paths or set()
        for model_name in self.MODEL_PRIORITY:
            filename = self.MODEL_FILE_MAP[model_name]
            candidate = run_dir / filename
            if candidate in excluded or not candidate.exists():
                continue
            try:
                model = joblib.load(candidate)
            except Exception:
                continue
            if self._is_model_usable(model):
                return model_name, candidate
        return None

    def _build_runtime_ensemble(self, run_dir: Path) -> Optional[RuntimeWeightedEnsemble]:
        base_models: list[tuple[str, Any]] = []
        for model_name in ["xgboost", "lightgbm", "catboost"]:
            filename = self.MODEL_FILE_MAP[model_name]
            candidate = run_dir / filename
            if not candidate.exists():
                continue
            try:
                model = joblib.load(candidate)
            except Exception:
                continue
            if self._is_model_usable(model):
                base_models.append((model_name, model))

        if len(base_models) < 2:
            return None

        weight = 1.0 / len(base_models)
        weighted_models = [(name, model, weight) for name, model in base_models]
        return RuntimeWeightedEnsemble(weighted_models)

    def _recover_from_inference_error(self, exc: Exception) -> bool:
        if self.model_path is None:
            return False

        fallback = self._find_fallback_model(self.model_path.parent, excluded_paths={self.model_path})
        if fallback is None:
            return False

        if self._activate_model(*fallback):
            logger.warning(
                f"Inference failed ({exc}). Switched to fallback model: {self.model_name}"
            )
            return True

        return False