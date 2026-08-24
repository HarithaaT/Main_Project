"""
ML Model Validator and Backtesting Engine
Validates XGBoost, LightGBM, CatBoost models and ensemble against historical data
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Optional, Any
from datetime import datetime, timedelta
import json
from pathlib import Path
from loguru import logger

try:
    import xgboost as xgb
    import lightgbm as lgb
    from catboost import CatBoostClassifier
    from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score
    from sklearn.model_selection import train_test_split, TimeSeriesSplit
    ML_AVAILABLE = True
except ImportError as e:
    logger.warning(f"ML libraries not available: {e}")
    ML_AVAILABLE = False


class WeightedEnsemble:
    """Simple weighted ensemble wrapper for pre-trained models."""

    def __init__(self, models: dict[str, Any], weights: dict[str, float]) -> None:
        self.models = models
        self.weights = weights

    def predict_proba(self, X: pd.DataFrame) -> np.ndarray:
        # Average probabilities from each model according to weights
        weighted = None
        total_weight = 0.0

        for name, model in self.models.items():
            if model is None or self.weights.get(name, 0) <= 0:
                continue
            proba = model.predict_proba(X)[:, 1]
            w = float(self.weights.get(name, 0))
            if weighted is None:
                weighted = w * proba
            else:
                weighted += w * proba
            total_weight += w

        if weighted is None or total_weight == 0:
            # fallback to 0.5 probability when no model is available
            return np.stack([np.full(len(X), 0.5), np.full(len(X), 0.5)], axis=1)

        up = weighted / total_weight
        return np.vstack([1.0 - up, up]).T

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        proba = self.predict_proba(X)
        return (proba[:, 1] >= 0.5).astype(int)


class ModelValidator:
    """
    Comprehensive ML model validation and backtesting
    
    Trains and validates XGBoost, LightGBM, and CatBoost models,
    creates ensemble models, and performs backtesting against historical data.
    """
    
    def __init__(self, models_dir: str = "models/saved"):
        self.models_dir = Path(models_dir)
        self.models_dir.mkdir(parents=True, exist_ok=True)
        
        self.validation_results = {}
        self.backtest_results = {}
        
    def train_and_validate_xgboost(
        self, 
        X_train: pd.DataFrame, 
        y_train: pd.Series,
        X_test: pd.DataFrame,
        y_test: pd.Series,
        params: Optional[Dict] = None
    ) -> Dict[str, Any]:
        """
        Train and validate XGBoost model
        
        Args:
            X_train: Training features
            y_train: Training labels (1 for buy, 0 for sell/hold)
            X_test: Test features
            y_test: Test labels
            params: XGBoost parameters
            
        Returns:
            Dictionary with model and metrics
        """
        if not ML_AVAILABLE:
            logger.error("ML libraries not available")
            return {}
        
        try:
            # Default parameters optimized for trading
            if params is None:
                params = {
                    'objective': 'binary:logistic',
                    'eval_metric': 'logloss',
                    'max_depth': 6,
                    'learning_rate': 0.1,
                    'n_estimators': 200,
                    'subsample': 0.8,
                    'colsample_bytree': 0.8,
                    'min_child_weight': 3,
                    'gamma': 0.1,
                    'reg_alpha': 0.1,
                    'reg_lambda': 1.0,
                    'random_state': 42
                }
            
            logger.info("Training XGBoost model...")
            
            # Train model
            model = xgb.XGBClassifier(**params)
            model.fit(
                X_train, 
                y_train,
                eval_set=[(X_test, y_test)],
                verbose=False
            )
            
            # Make predictions
            y_pred = model.predict(X_test)
            y_pred_proba = model.predict_proba(X_test)[:, 1]
            
            # Calculate metrics
            metrics = self._calculate_metrics(y_test, y_pred, y_pred_proba)
            
            # Feature importance
            feature_importance = pd.DataFrame({
                'feature': X_train.columns,
                'importance': model.feature_importances_
            }).sort_values('importance', ascending=False).head(20)
            
            logger.info(f"XGBoost Validation - Accuracy: {metrics['accuracy']:.4f}, Win Rate: {metrics['win_rate']:.4f}")
            
            result = {
                'model': model,
                'model_type': 'xgboost',
                'metrics': metrics,
                'feature_importance': feature_importance.to_dict('records'),
                'params': params,
                'trained_at': datetime.now().isoformat()
            }
            
            self.validation_results['xgboost'] = result
            
            return result
            
        except Exception as e:
            logger.error(f"Error training XGBoost: {e}")
            return {}
    
    def train_and_validate_lightgbm(
        self,
        X_train: pd.DataFrame,
        y_train: pd.Series,
        X_test: pd.DataFrame,
        y_test: pd.Series,
        params: Optional[Dict] = None
    ) -> Dict[str, Any]:
        """
        Train and validate LightGBM model
        
        Args:
            X_train: Training features
            y_train: Training labels
            X_test: Test features
            y_test: Test labels
            params: LightGBM parameters
            
        Returns:
            Dictionary with model and metrics
        """
        if not ML_AVAILABLE:
            logger.error("ML libraries not available")
            return {}
        
        try:
            # Default parameters
            if params is None:
                params = {
                    'objective': 'binary',
                    'metric': 'binary_logloss',
                    'boosting_type': 'gbdt',
                    'num_leaves': 31,
                    'learning_rate': 0.05,
                    'n_estimators': 200,
                    'feature_fraction': 0.8,
                    'bagging_fraction': 0.8,
                    'bagging_freq': 5,
                    'min_child_samples': 20,
                    'random_state': 42,
                    'verbose': -1
                }
            
            logger.info("Training LightGBM model...")
            
            # Train model
            model = lgb.LGBMClassifier(**params)
            model.fit(
                X_train,
                y_train,
                eval_set=[(X_test, y_test)],
                eval_metric='binary_logloss',
                callbacks=[lgb.early_stopping(50), lgb.log_evaluation(0)]
            )
            
            # Make predictions
            y_pred = model.predict(X_test)
            y_pred_proba = model.predict_proba(X_test)[:, 1]
            
            # Calculate metrics
            metrics = self._calculate_metrics(y_test, y_pred, y_pred_proba)
            
            # Feature importance
            feature_importance = pd.DataFrame({
                'feature': X_train.columns,
                'importance': model.feature_importances_
            }).sort_values('importance', ascending=False).head(20)
            
            logger.info(f"LightGBM Validation - Accuracy: {metrics['accuracy']:.4f}, Win Rate: {metrics['win_rate']:.4f}")
            
            result = {
                'model': model,
                'model_type': 'lightgbm',
                'metrics': metrics,
                'feature_importance': feature_importance.to_dict('records'),
                'params': params,
                'trained_at': datetime.now().isoformat()
            }
            
            self.validation_results['lightgbm'] = result
            
            return result
            
        except Exception as e:
            logger.error(f"Error training LightGBM: {e}")
            return {}
    
    def train_and_validate_catboost(
        self,
        X_train: pd.DataFrame,
        y_train: pd.Series,
        X_test: pd.DataFrame,
        y_test: pd.Series,
        params: Optional[Dict] = None
    ) -> Dict[str, Any]:
        """
        Train and validate CatBoost model
        
        Args:
            X_train: Training features
            y_train: Training labels
            X_test: Test features
            y_test: Test labels
            params: CatBoost parameters
            
        Returns:
            Dictionary with model and metrics
        """
        if not ML_AVAILABLE:
            logger.error("ML libraries not available")
            return {}
        
        try:
            # Default parameters
            if params is None:
                params = {
                    'iterations': 200,
                    'learning_rate': 0.05,
                    'depth': 6,
                    'loss_function': 'Logloss',
                    'eval_metric': 'AUC',
                    'random_state': 42,
                    'verbose': False,
                    'use_best_model': True,
                }
            
            logger.info("Training CatBoost model...")
            
            # Train model
            model = CatBoostClassifier(**params)
            model.fit(
                X_train,
                y_train,
                eval_set=(X_test, y_test),
                early_stopping_rounds=50,
                verbose=False
            )
            
            # Make predictions
            y_pred = model.predict(X_test)
            y_pred_proba = model.predict_proba(X_test)[:, 1]
            
            # Calculate metrics
            metrics = self._calculate_metrics(y_test, y_pred, y_pred_proba)
            
            # Feature importance
            feature_importance = pd.DataFrame({
                'feature': X_train.columns,
                'importance': model.get_feature_importance()
            }).sort_values('importance', ascending=False).head(20)
            
            logger.info(f"CatBoost Validation - Accuracy: {metrics['accuracy']:.4f}, Win Rate: {metrics['win_rate']:.4f}")
            
            result = {
                'model': model,
                'model_type': 'catboost',
                'metrics': metrics,
                'feature_importance': feature_importance.to_dict('records'),
                'params': params,
                'trained_at': datetime.now().isoformat()
            }
            
            self.validation_results['catboost'] = result
            
            return result
            
        except Exception as e:
            logger.error(f"Error training CatBoost: {e}")
            return {}
    
    def _calculate_metrics(
        self,
        y_true: np.ndarray,
        y_pred: np.ndarray,
        y_pred_proba: np.ndarray
    ) -> Dict[str, float]:
        """Calculate comprehensive metrics"""
        
        try:
            metrics = {
                'accuracy': float(accuracy_score(y_true, y_pred)),
                'precision': float(precision_score(y_true, y_pred, zero_division=0)),
                'recall': float(recall_score(y_true, y_pred, zero_division=0)),
                'f1_score': float(f1_score(y_true, y_pred, zero_division=0)),
                'win_rate': float(np.mean(y_pred == 1)),  # Percentage of buy signals
            }
            
            # Trading-specific metrics
            if len(y_true) > 0:
                # Assuming y_true=1 means price went up
                correct_buys = np.sum((y_pred == 1) & (y_true == 1))
                total_buys = np.sum(y_pred == 1)
                
                if total_buys > 0:
                    metrics['buy_accuracy'] = float(correct_buys / total_buys)
                else:
                    metrics['buy_accuracy'] = 0.0
                
                # Signal quality (higher probability for correct predictions)
                correct_mask = y_pred == y_true
                metrics['avg_confidence_correct'] = float(np.mean(y_pred_proba[correct_mask])) if np.any(correct_mask) else 0.0
                metrics['avg_confidence_incorrect'] = float(np.mean(y_pred_proba[~correct_mask])) if np.any(~correct_mask) else 0.0
            
            return metrics
            
        except Exception as e:
            logger.error(f"Error calculating metrics: {e}")
            return {}
    
    def backtest_strategy(
        self,
        model: Any,
        X_test: pd.DataFrame,
        y_test: pd.Series,
        prices: pd.Series,
        initial_capital: float = 100000.0,
        position_size: float = 0.1  # 10% of capital per trade
    ) -> Dict[str, Any]:
        """
        Backtest trading strategy using model predictions
        
        Args:
            model: Trained ML model
            X_test: Test features
            y_test: Actual outcomes
            prices: Actual prices for the test period
            initial_capital: Starting capital
            position_size: Fraction of capital per trade
            
        Returns:
            Backtest results with P&L, trades, etc.
        """
        try:
            # Make predictions
            predictions = model.predict(X_test)
            probabilities = model.predict_proba(X_test)[:, 1]
            
            # Initialize backtest variables
            capital = initial_capital
            position = None
            trades = []
            equity_curve = [capital]
            
            for i in range(len(predictions)):
                current_price = prices.iloc[i]
                pred = predictions[i]
                prob = probabilities[i]
                
                # Entry signal: Buy if model predicts up and confidence > 0.6
                if pred == 1 and prob > 0.6 and position is None:
                    # Enter position
                    position_value = capital * position_size
                    shares = position_value / current_price
                    position = {
                        'entry_price': current_price,
                        'shares': shares,
                        'entry_idx': i,
                        'confidence': prob
                    }
                
                # Exit signal: Sell if model predicts down or we're in profit
                elif position is not None:
                    current_value = position['shares'] * current_price
                    entry_value = position['shares'] * position['entry_price']
                    pnl_pct = (current_value - entry_value) / entry_value
                    
                    # Exit conditions
                    should_exit = (
                        pred == 0 or  # Model says sell
                        pnl_pct > 0.05 or  # Take profit at 5%
                        pnl_pct < -0.03 or  # Stop loss at -3%
                        i == len(predictions) - 1  # End of test period
                    )
                    
                    if should_exit:
                        # Exit position
                        pnl = current_value - entry_value
                        capital += pnl
                        
                        trades.append({
                            'entry_price': position['entry_price'],
                            'exit_price': current_price,
                            'shares': position['shares'],
                            'pnl': pnl,
                            'pnl_pct': pnl_pct,
                            'holding_period': i - position['entry_idx'],
                            'confidence': position['confidence']
                        })
                        
                        position = None
                
                # Track equity
                current_equity = capital
                if position is not None:
                    current_equity += position['shares'] * current_price - position['shares'] * position['entry_price']
                equity_curve.append(current_equity)
            
            # Calculate backtest metrics
            if len(trades) > 0:
                trades_df = pd.DataFrame(trades)
                winning_trades = trades_df[trades_df['pnl'] > 0]
                losing_trades = trades_df[trades_df['pnl'] < 0]
                
                total_return = (capital - initial_capital) / initial_capital
                win_rate = len(winning_trades) / len(trades_df) if len(trades_df) > 0 else 0
                avg_win = winning_trades['pnl'].mean() if len(winning_trades) > 0 else 0
                avg_loss = losing_trades['pnl'].mean() if len(losing_trades) > 0 else 0
                profit_factor = abs(winning_trades['pnl'].sum() / losing_trades['pnl'].sum()) if len(losing_trades) > 0 and losing_trades['pnl'].sum() != 0 else float('inf')
                
                # Calculate Sharpe ratio
                returns = pd.Series(equity_curve).pct_change().dropna()
                sharpe_ratio = (returns.mean() / returns.std() * np.sqrt(252)) if returns.std() > 0 else 0
                
                # Max drawdown
                equity_series = pd.Series(equity_curve)
                running_max = equity_series.expanding().max()
                drawdown = (equity_series - running_max) / running_max
                max_drawdown = drawdown.min()
                
                results = {
                    'total_trades': len(trades_df),
                    'winning_trades': len(winning_trades),
                    'losing_trades': len(losing_trades),
                    'win_rate': float(win_rate),
                    'total_return': float(total_return),
                    'total_return_pct': float(total_return * 100),
                    'final_capital': float(capital),
                    'profit_loss': float(capital - initial_capital),
                    'avg_win': float(avg_win),
                    'avg_loss': float(avg_loss),
                    'profit_factor': float(profit_factor) if profit_factor != float('inf') else 999.99,
                    'sharpe_ratio': float(sharpe_ratio),
                    'max_drawdown': float(max_drawdown),
                    'max_drawdown_pct': float(max_drawdown * 100),
                    'avg_holding_period': float(trades_df['holding_period'].mean()),
                    'trades': trades[:10]  # Store first 10 trades as examples
                }
                
                logger.info(f"Backtest Complete - Win Rate: {win_rate:.2%}, Total Return: {total_return:.2%}, Sharpe: {sharpe_ratio:.2f}")
                
                return results
            else:
                logger.warning("No trades executed during backtest")
                return {'total_trades': 0, 'message': 'No trades executed'}
                
        except Exception as e:
            logger.error(f"Error in backtest: {e}")
            return {'error': str(e)}
    
    def create_ensemble_model(
        self,
        xgb_model: Any,
        lgb_model: Any,
        catb_model: Any,
        X_train: pd.DataFrame,
        y_train: pd.Series,
        weights: Optional[List[float]] = None
    ) -> Any:
        """
        Create an ensemble model using voting from XGBoost, LightGBM, and CatBoost
        
        Args:
            xgb_model: Trained XGBoost model
            lgb_model: Trained LightGBM model
            catb_model: Trained CatBoost model
            X_train: Training features (for optional training)
            y_train: Training labels (for optional training)
            weights: Weights for voting ensemble (default equal weights)
            
        Returns:
            Ensemble model (VotingClassifier)
        """
        if not ML_AVAILABLE:
            logger.error("ML libraries not available")
            return None
        
        try:
            logger.info("Creating weighted ensemble from XGBoost, LightGBM, and CatBoost")

            # Use equal weights if not specified
            if weights is None:
                weights = [1, 1, 1]  # Equal weight to all three models

            ensemble_weights = {
                "xgboost": float(weights[0]) if len(weights) > 0 else 0.0,
                "lightgbm": float(weights[1]) if len(weights) > 1 else 0.0,
                "catboost": float(weights[2]) if len(weights) > 2 else 0.0,
            }

            ensemble = WeightedEnsemble(
                models={
                    "xgboost": xgb_model,
                    "lightgbm": lgb_model,
                    "catboost": catb_model,
                },
                weights=ensemble_weights,
            )

            logger.info(f"Ensemble created with weights: {ensemble_weights}")
            return ensemble
            
        except Exception as e:
            logger.error(f"Error creating ensemble: {e}")
            return None
    
    def compare_models(
        self,
        models: Dict[str, Any],
        X_test: pd.DataFrame,
        y_test: pd.Series
    ) -> pd.DataFrame:
        """
        Compare multiple models side-by-side
        
        Args:
            models: Dictionary of model_name -> model
            X_test: Test features
            y_test: Test labels
            
        Returns:
            DataFrame with comparison metrics
        """
        try:
            comparison = []
            
            for name, model in models.items():
                y_pred = model.predict(X_test)
                y_pred_proba = model.predict_proba(X_test)[:, 1]
                
                metrics = self._calculate_metrics(y_test, y_pred, y_pred_proba)
                metrics['model_name'] = name
                
                comparison.append(metrics)
            
            comparison_df = pd.DataFrame(comparison)
            comparison_df = comparison_df.sort_values('accuracy', ascending=False)
            
            logger.info("Model Comparison:")
            logger.info(f"\n{comparison_df.to_string()}")
            
            return comparison_df
            
        except Exception as e:
            logger.error(f"Error comparing models: {e}")
            return pd.DataFrame()
    
    def save_validation_results(self, filepath: Optional[str] = None):
        """Save validation results to JSON"""
        if filepath is None:
            filepath = self.models_dir / f"validation_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        
        try:
            # Convert results to JSON-serializable format
            results_to_save = {}
            for model_name, result in self.validation_results.items():
                results_to_save[model_name] = {
                    'model_type': result.get('model_type'),
                    'metrics': result.get('metrics', {}),
                    'feature_importance': result.get('feature_importance', []),
                    'params': result.get('params', {}),
                    'trained_at': result.get('trained_at')
                }
            
            with open(filepath, 'w') as f:
                json.dump(results_to_save, f, indent=2)
            
            logger.info(f"Validation results saved to {filepath}")
            
        except Exception as e:
            logger.error(f"Error saving validation results: {e}")
    
    def load_validation_results(self, filepath: str) -> Dict:
        """Load validation results from JSON"""
        try:
            with open(filepath, 'r') as f:
                results = json.load(f)
            
            logger.info(f"Validation results loaded from {filepath}")
            return results
            
        except Exception as e:
            logger.error(f"Error loading validation results: {e}")
            return {}


def create_sample_training_data(n_samples: int = 1000, n_features: int = 10) -> Tuple[pd.DataFrame, pd.Series, pd.Series]:
    """
    Create sample training data for testing
    (Replace with real historical data in production)
    
    Args:
        n_samples: Number of samples to generate
        n_features: Number of features (minimum 10, will expand if more requested)
    
    Returns:
        X: Features dataframe
        y: Labels (1 for price up, 0 for price down)
        prices: Price series for backtesting
    """
    np.random.seed(42)
    
    # Base features
    features_dict = {
        'sma_5': np.random.randn(n_samples),
        'sma_20': np.random.randn(n_samples),
        'rsi': np.random.uniform(0, 100, n_samples),
        'macd': np.random.randn(n_samples),
        'volume_ratio': np.random.uniform(0.5, 2.0, n_samples),
        'volatility': np.random.uniform(0, 0.05, n_samples),
        'momentum': np.random.randn(n_samples),
        'obv': np.random.randn(n_samples),
        'atr': np.random.uniform(0, 5, n_samples),
        'bb_width': np.random.uniform(0, 0.1, n_samples)
    }
    
    # Add additional features if requested
    if n_features > 10:
        for i in range(10, n_features):
            features_dict[f'feature_{i}'] = np.random.randn(n_samples)
    
    X = pd.DataFrame(features_dict)
    
    # Generate labels (with some predictable pattern)
    y = ((X['sma_5'] > X['sma_20']) & (X['rsi'] < 70) & (X['rsi'] > 30)).astype(int)
    
    # Add noise
    noise = np.random.choice([0, 1], size=n_samples, p=[0.7, 0.3])
    y = np.where(np.random.rand(n_samples) < 0.2, noise, y)
    
    # Generate price series
    prices = pd.Series(100 + np.cumsum(np.random.randn(n_samples) * 2))
    
    return X, pd.Series(y), prices


if __name__ == "__main__":
    """Example usage"""
    
    logger.info("Starting ML Model Validation")
    
    # Create sample data
    logger.info("Creating sample training data...")
    X, y, prices = create_sample_training_data(n_samples=5000)
    
    # Split data
    split_idx = int(len(X) * 0.8)
    X_train, X_test = X[:split_idx], X[split_idx:]
    y_train, y_test = y[:split_idx], y[split_idx:]
    prices_test = prices[split_idx:]
    
    # Initialize validator
    validator = ModelValidator()
    
    # Train and validate XGBoost
    logger.info("\n" + "="*50)
    logger.info("Training XGBoost Model")
    logger.info("="*50)
    xgb_result = validator.train_and_validate_xgboost(X_train, y_train, X_test, y_test)
    
    # Train and validate LightGBM
    logger.info("\n" + "="*50)
    logger.info("Training LightGBM Model")
    logger.info("="*50)
    lgb_result = validator.train_and_validate_lightgbm(X_train, y_train, X_test, y_test)
    
    # Compare models
    if xgb_result and lgb_result:
        logger.info("\n" + "="*50)
        logger.info("Model Comparison")
        logger.info("="*50)
        models = {
            'XGBoost': xgb_result['model'],
            'LightGBM': lgb_result['model']
        }
        comparison = validator.compare_models(models, X_test, y_test)
        
        # Backtest best model
        best_model_name = comparison.iloc[0]['model_name']
        best_model = models[best_model_name]
        
        logger.info("\n" + "="*50)
        logger.info(f"Backtesting {best_model_name}")
        logger.info("="*50)
        backtest_results = validator.backtest_strategy(
            best_model,
            X_test,
            y_test,
            prices_test,
            initial_capital=100000.0
        )
        
        logger.info("\n" + "="*50)
        logger.info("Backtest Results")
        logger.info("="*50)
        for key, value in backtest_results.items():
            if key != 'trades':
                logger.info(f"{key}: {value}")
        
        # Save results
        validator.save_validation_results()
        
    logger.info("\n✅ Model validation complete!")
