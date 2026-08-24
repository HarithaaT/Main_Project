"""
Deep Learning Models for Trading
LSTM for price prediction and pattern recognition
"""

from typing import Dict, List, Tuple, Optional, Any
import numpy as np
import pandas as pd
from loguru import logger

try:
    import torch
    import torch.nn as nn
    import torch.optim as optim
    from torch.utils.data import Dataset, DataLoader
    PYTORCH_AVAILABLE = True
except ImportError:
    logger.warning("PyTorch not installed. Install with: pip install torch")
    PYTORCH_AVAILABLE = False
    nn = None


class LSTMPricePredictor(nn.Module if PYTORCH_AVAILABLE else object):
    """
    LSTM Neural Network for Price Prediction
    
    Predicts next-day price movement based on historical sequences
    """
    
    def __init__(
        self,
        input_size: int = 10,
        hidden_size: int = 64,
        num_layers: int = 2,
        dropout: float = 0.2
    ):
        """
        Initialize LSTM model
        
        Args:
            input_size: Number of input features
            hidden_size: LSTM hidden state size
            num_layers: Number of LSTM layers
            dropout: Dropout rate for regularization
        """
        if not PYTORCH_AVAILABLE:
            logger.error("PyTorch not available - cannot initialize LSTM")
            return
        
        super(LSTMPricePredictor, self).__init__()
        
        self.input_size = input_size
        self.hidden_size = hidden_size
        self.num_layers = num_layers
        
        # LSTM layers
        self.lstm = nn.LSTM(
            input_size=input_size,
            hidden_size=hidden_size,
            num_layers=num_layers,
            dropout=dropout if num_layers > 1 else 0,
            batch_first=True
        )
        
        # Fully connected layers
        self.fc1 = nn.Linear(hidden_size, 32)
        self.relu = nn.ReLU()
        self.dropout = nn.Dropout(dropout)
        self.fc2 = nn.Linear(32, 1)
        self.sigmoid = nn.Sigmoid()
        
        logger.info(f"✅ LSTM initialized - Input: {input_size}, Hidden: {hidden_size}, Layers: {num_layers}")
    
    def forward(self, x):
        """Forward pass"""
        if not PYTORCH_AVAILABLE:
            return None
        
        # x shape: (batch, sequence_length, input_size)
        
        # LSTM forward
        lstm_out, (hidden, cell) = self.lstm(x)
        
        # Take the last output
        last_output = lstm_out[:, -1, :]
        
        # Fully connected layers
        out = self.fc1(last_output)
        out = self.relu(out)
        out = self.dropout(out)
        out = self.fc2(out)
        out = self.sigmoid(out)  # Output between 0 and 1 (probability)
        
        return out


class TimeSeriesDataset(Dataset if PYTORCH_AVAILABLE else object):
    """
    PyTorch Dataset for time series data
    """
    
    def __init__(
        self,
        data: np.ndarray,
        labels: np.ndarray,
        sequence_length: int = 20
    ):
        """
        Initialize dataset
        
        Args:
            data: Feature data (n_samples, n_features)
            labels: Target labels (n_samples,)
            sequence_length: Length of input sequences
        """
        if not PYTORCH_AVAILABLE:
            return
        
        self.data = torch.FloatTensor(data)
        self.labels = torch.FloatTensor(labels)
        self.sequence_length = sequence_length
    
    def __len__(self):
        return len(self.data) - self.sequence_length
    
    def __getitem__(self, idx):
        # Get sequence of length sequence_length
        x = self.data[idx:idx + self.sequence_length]
        # Get label for the next time step
        y = self.labels[idx + self.sequence_length]
        return x, y


class LSTMTrainer:
    """
    Trainer for LSTM models
    """
    
    def __init__(
        self,
        model: Any,
        learning_rate: float = 0.001,
        device: str = 'cpu'
    ):
        """
        Initialize trainer
        
        Args:
            model: LSTM model
            learning_rate: Learning rate for optimizer
            device: 'cpu' or 'cuda'
        """
        if not PYTORCH_AVAILABLE:
            logger.error("PyTorch not available")
            return
        
        self.model = model
        self.device = torch.device(device)
        self.model.to(self.device)
        
        self.criterion = nn.BCELoss()  # Binary cross-entropy for classification
        self.optimizer = optim.Adam(model.parameters(), lr=learning_rate)
        
        self.train_losses = []
        self.val_losses = []
        
        logger.info(f"✅ Trainer initialized on {device}")
    
    def train_epoch(self, train_loader: DataLoader) -> float:
        """Train for one epoch"""
        if not PYTORCH_AVAILABLE:
            return 0.0
        
        self.model.train()
        total_loss = 0.0
        
        for batch_x, batch_y in train_loader:
            batch_x = batch_x.to(self.device)
            batch_y = batch_y.to(self.device).unsqueeze(1)
            
            # Forward pass
            outputs = self.model(batch_x)
            loss = self.criterion(outputs, batch_y)
            
            # Backward pass
            self.optimizer.zero_grad()
            loss.backward()
            self.optimizer.step()
            
            total_loss += loss.item()
        
        avg_loss = total_loss / len(train_loader)
        return avg_loss
    
    def evaluate(self, val_loader: DataLoader) -> Tuple[float, float]:
        """Evaluate model"""
        if not PYTORCH_AVAILABLE:
            return 0.0, 0.0
        
        self.model.eval()
        total_loss = 0.0
        correct = 0
        total = 0
        
        with torch.no_grad():
            for batch_x, batch_y in val_loader:
                batch_x = batch_x.to(self.device)
                batch_y = batch_y.to(self.device).unsqueeze(1)
                
                outputs = self.model(batch_x)
                loss = self.criterion(outputs, batch_y)
                total_loss += loss.item()
                
                # Calculate accuracy
                predicted = (outputs > 0.5).float()
                correct += (predicted == batch_y).sum().item()
                total += batch_y.size(0)
        
        avg_loss = total_loss / len(val_loader)
        accuracy = correct / total if total > 0 else 0
        
        return avg_loss, accuracy
    
    def train(
        self,
        train_loader: DataLoader,
        val_loader: DataLoader,
        epochs: int = 50,
        early_stopping_patience: int = 10
    ) -> Dict[str, Any]:
        """
        Train model with early stopping
        
        Args:
            train_loader: Training data loader
            val_loader: Validation data loader
            epochs: Maximum number of epochs
            early_stopping_patience: Stop if no improvement for N epochs
            
        Returns:
            Training history
        """
        if not PYTORCH_AVAILABLE:
            return {}
        
        logger.info(f"🚀 Starting training for {epochs} epochs")
        
        best_val_loss = float('inf')
        patience_counter = 0
        
        for epoch in range(epochs):
            # Train
            train_loss = self.train_epoch(train_loader)
            self.train_losses.append(train_loss)
            
            # Validate
            val_loss, val_accuracy = self.evaluate(val_loader)
            self.val_losses.append(val_loss)
            
            # Log progress
            if (epoch + 1) % 10 == 0:
                logger.info(
                    f"Epoch {epoch+1}/{epochs} - "
                    f"Train Loss: {train_loss:.4f}, "
                    f"Val Loss: {val_loss:.4f}, "
                    f"Val Accuracy: {val_accuracy:.4f}"
                )
            
            # Early stopping
            if val_loss < best_val_loss:
                best_val_loss = val_loss
                patience_counter = 0
                # Save best model
                self.save_checkpoint('best_model.pth')
            else:
                patience_counter += 1
                
                if patience_counter >= early_stopping_patience:
                    logger.info(f"⏹️ Early stopping at epoch {epoch+1}")
                    break
        
        logger.info(f"✅ Training complete - Best Val Loss: {best_val_loss:.4f}")
        
        return {
            'train_losses': self.train_losses,
            'val_losses': self.val_losses,
            'best_val_loss': best_val_loss,
            'epochs_trained': epoch + 1
        }
    
    def predict(self, data: np.ndarray) -> np.ndarray:
        """Make predictions"""
        if not PYTORCH_AVAILABLE:
            return np.array([])
        
        self.model.eval()
        
        with torch.no_grad():
            x = torch.FloatTensor(data).to(self.device)
            if len(x.shape) == 2:
                x = x.unsqueeze(0)  # Add batch dimension
            
            predictions = self.model(x)
            return predictions.cpu().numpy()
    
    def save_checkpoint(self, filepath: str):
        """Save model checkpoint"""
        if not PYTORCH_AVAILABLE:
            return
        
        torch.save({
            'model_state_dict': self.model.state_dict(),
            'optimizer_state_dict': self.optimizer.state_dict(),
            'train_losses': self.train_losses,
            'val_losses': self.val_losses
        }, filepath)
    
    def load_checkpoint(self, filepath: str):
        """Load model checkpoint"""
        if not PYTORCH_AVAILABLE:
            return
        
        checkpoint = torch.load(filepath)
        self.model.load_state_dict(checkpoint['model_state_dict'])
        self.optimizer.load_state_dict(checkpoint['optimizer_state_dict'])
        self.train_losses = checkpoint['train_losses']
        self.val_losses = checkpoint['val_losses']


def prepare_lstm_data(
    df: pd.DataFrame,
    target_col: str = 'target',
    feature_cols: Optional[List[str]] = None,
    sequence_length: int = 20,
    train_split: float = 0.8
) -> Tuple[DataLoader, DataLoader]:
    """
    Prepare data for LSTM training
    
    Args:
        df: DataFrame with features and target
        target_col: Name of target column
        feature_cols: List of feature column names (None = all except target)
        sequence_length: Length of input sequences
        train_split: Fraction for training set
        
    Returns:
        train_loader, val_loader
    """
    if not PYTORCH_AVAILABLE:
        return None, None
    
    # Select features
    if feature_cols is None:
        feature_cols = [col for col in df.columns if col != target_col]
    
    # Extract data
    features = df[feature_cols].values
    labels = df[target_col].values
    
    # Normalize features
    from sklearn.preprocessing import StandardScaler
    scaler = StandardScaler()
    features = scaler.fit_transform(features)
    
    # Split data
    split_idx = int(len(features) * train_split)
    train_features = features[:split_idx]
    train_labels = labels[:split_idx]
    val_features = features[split_idx:]
    val_labels = labels[split_idx:]
    
    # Create datasets
    train_dataset = TimeSeriesDataset(train_features, train_labels, sequence_length)
    val_dataset = TimeSeriesDataset(val_features, val_labels, sequence_length)
    
    # Create data loaders
    train_loader = DataLoader(train_dataset, batch_size=32, shuffle=False)
    val_loader = DataLoader(val_dataset, batch_size=32, shuffle=False)
    
    logger.info(f"📊 Data prepared - Train: {len(train_dataset)}, Val: {len(val_dataset)}")
    
    return train_loader, val_loader


if __name__ == "__main__":
    """Example usage"""
    
    if PYTORCH_AVAILABLE:
        logger.info("🧠 Testing LSTM Price Predictor")
        logger.info("=" * 50)
        
        # Create sample data
        n_samples = 1000
        n_features = 10
        
        # Generate synthetic price data with trend
        np.random.seed(42)
        trend = np.linspace(0, 10, n_samples)
        noise = np.random.randn(n_samples) * 2
        prices = 100 + trend + noise
        
        # Create features (e.g., moving averages, RSI, etc.)
        data = np.random.randn(n_samples, n_features)
        
        # Create labels (1 if price goes up, 0 if down)
        labels = (np.diff(prices, prepend=prices[0]) > 0).astype(float)
        
        # Create DataFrame
        df = pd.DataFrame(data, columns=[f'feature_{i}' for i in range(n_features)])
        df['target'] = labels
        
        # Prepare data
        train_loader, val_loader = prepare_lstm_data(
            df,
            target_col='target',
            sequence_length=20,
            train_split=0.8
        )
        
        # Initialize model
        model = LSTMPricePredictor(
            input_size=n_features,
            hidden_size=64,
            num_layers=2,
            dropout=0.2
        )
        
        # Initialize trainer
        trainer = LSTMTrainer(model, learning_rate=0.001)
        
        # Train model
        history = trainer.train(
            train_loader,
            val_loader,
            epochs=50,
            early_stopping_patience=10
        )
        
        logger.info("\n✅ LSTM training complete!")
        logger.info(f"Final training loss: {history['train_losses'][-1]:.4f}")
        logger.info(f"Best validation loss: {history['best_val_loss']:.4f}")
        
    else:
        logger.error("❌ PyTorch not available - cannot run LSTM example")
        logger.info("Install PyTorch with: pip install torch")
