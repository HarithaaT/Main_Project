"""
Quick test to check what dependencies are available
"""

import sys
print(f"Python: {sys.version}")
print(f"Python Path: {sys.executable}")
print("\nChecking dependencies...")

dependencies = [
    ('pandas', 'pandas'),
    ('numpy', 'numpy'),
    ('sklearn', 'scikit-learn'),  # Note: scikit-learn imports as 'sklearn'
    ('xgboost', 'xgboost'),
    ('lightgbm', 'lightgbm'),
    ('loguru', 'loguru'),
    ('newsapi', 'newsapi-python'),
    ('textblob', 'textblob'),
    ('pytest', 'pytest'),
]

for module_name, display_name in dependencies:
    try:
        __import__(module_name)
        print(f"✅ {display_name}")
    except ImportError:
        print(f"❌ {display_name} - NOT INSTALLED")

print("\nChecking new files...")
import os
files_to_check = [
    'models/model_validator.py',
    'sentiment/sentiment_analyzer.py',
    'models/deep_learning/lstm_predictor.py',
    'tests/test_trading_system.py'
]

for file in files_to_check:
    if os.path.exists(file):
        print(f"✅ {file}")
    else:
        print(f"❌ {file} - NOT FOUND")

print("\nChecking .env configuration...")
from dotenv import load_dotenv
load_dotenv()

import os
news_key = os.getenv('NEWS_API_KEY')
if news_key:
    print(f"✅ NEWS_API_KEY configured: {news_key[:10]}...")
else:
    print("❌ NEWS_API_KEY not found")
