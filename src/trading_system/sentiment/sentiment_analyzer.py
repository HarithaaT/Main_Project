"""
Sentiment Analysis Module
Real-time sentiment scoring from news and social media
"""

from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
import asyncio
import time
import requests
import xml.etree.ElementTree as ET
from urllib.parse import quote_plus
from loguru import logger

try:
    from newsapi import NewsApiClient
    NEWSAPI_AVAILABLE = True
except ImportError:
    logger.warning("NewsAPI not installed. Install with: pip install newsapi-python")
    NEWSAPI_AVAILABLE = False
    NewsApiClient = None

try:
    from textblob import TextBlob
    TEXTBLOB_AVAILABLE = True
except ImportError:
    logger.warning("TextBlob not installed. Install with: pip install textblob")
    TEXTBLOB_AVAILABLE = False
    TextBlob = None


class SentimentAnalyzer:
    """
    Analyze sentiment from news articles and social media
    """
    
    def __init__(
        self,
        news_api_key: Optional[str] = None,
        include_rss: bool = True,
        rss_cache_ttl_seconds: int = 300,
    ):
        """
        Initialize sentiment analyzer
        
        Args:
            news_api_key: NewsAPI key (get free at https://newsapi.org/)
            include_rss: Whether to include Yahoo Finance RSS sentiment
            rss_cache_ttl_seconds: Cache TTL for RSS results
        """
        self.news_api_key = news_api_key
        self.include_rss = include_rss
        self.rss_cache_ttl_seconds = max(30, int(rss_cache_ttl_seconds))
        self.news_client = None
        self._rss_cache: Dict[str, Dict[str, Any]] = {}
        
        if news_api_key and NEWSAPI_AVAILABLE:
            try:
                self.news_client = NewsApiClient(api_key=news_api_key)
                logger.info("✅ NewsAPI client initialized")
            except Exception as e:
                logger.error(f"Failed to initialize NewsAPI: {e}")
        else:
            logger.warning("⚠️ NewsAPI not configured - using simulated sentiment")

        if self.include_rss:
            logger.info(
                f"✅ Free RSS sources enabled (Yahoo Finance + Google News), cache TTL={self.rss_cache_ttl_seconds}s"
            )
    
    async def get_news_sentiment(
        self,
        symbol: str,
        company_name: Optional[str] = None,
        lookback_days: int = 7
    ) -> Dict[str, Any]:
        """
        Get sentiment score from recent news articles
        
        Args:
            symbol: Stock symbol (e.g., "AAPL", "INFY")
            company_name: Company name for better search results
            lookback_days: Number of days to look back
            
        Returns:
            Dictionary with sentiment score and articles
        """
        try:
            if not self.news_client and not self.include_rss:
                # Return simulated sentiment
                return self._simulated_sentiment(symbol)
            
            # Build search query
            query = company_name if company_name else symbol

            # Analyze sentiment from both sources when available.
            sentiments = []
            analyzed_articles = []
            analyzed_headlines = []

            if self.news_client:
                from_date = (datetime.now() - timedelta(days=lookback_days)).strftime('%Y-%m-%d')
                articles = self.news_client.get_everything(
                    q=query,
                    from_param=from_date,
                    language='en',
                    sort_by='relevancy',
                    page_size=50,
                )

                if articles and 'articles' in articles:
                    for article in articles['articles']:
                        if not article.get('title') or not article.get('description'):
                            continue

                        text = f"{article['title']}. {article['description']}"
                        sentiment_score = self._analyze_text_sentiment(text)

                        sentiments.append(sentiment_score)
                        analyzed_articles.append(
                            {
                                'title': article['title'],
                                'source': article['source']['name'],
                                'published_at': article['publishedAt'],
                                'sentiment': sentiment_score,
                                'url': article['url'],
                            }
                        )
                else:
                    logger.warning(f"No news articles found for {symbol}")

            if self.include_rss:
                headlines = self._fetch_free_rss_headlines(symbol=symbol, query=query)
                for post in headlines:
                    text = post.get('title', '')
                    if not text:
                        continue

                    sentiment_score = self._analyze_text_sentiment(text)
                    sentiments.append(sentiment_score)
                    analyzed_headlines.append(
                        {
                            'title': text,
                            'published_at': post.get('published_at'),
                            'source': post.get('source', 'Yahoo Finance RSS'),
                            'url': post.get('url'),
                            'sentiment': sentiment_score,
                        }
                    )
            
            # Calculate aggregate sentiment
            if sentiments:
                avg_sentiment = sum(sentiments) / len(sentiments)
                positive_count = sum(1 for s in sentiments if s > 0.1)
                negative_count = sum(1 for s in sentiments if s < -0.1)
                neutral_count = len(sentiments) - positive_count - negative_count
                
                result = {
                    'symbol': symbol,
                    'sentiment_score': avg_sentiment,
                    'sentiment_label': self._get_sentiment_label(avg_sentiment),
                    'confidence': self._calculate_confidence(sentiments),
                    'article_count': len(sentiments),
                    'positive_count': positive_count,
                    'negative_count': negative_count,
                    'neutral_count': neutral_count,
                    'recent_articles': analyzed_articles[:5],  # Top 5 articles
                    'recent_headlines': analyzed_headlines[:5],
                    'source_breakdown': {
                        'news_api_count': len(analyzed_articles),
                        'rss_count': len(analyzed_headlines),
                    },
                    'analyzed_at': datetime.now().isoformat()
                }
                
                logger.info(f"Sentiment for {symbol}: {avg_sentiment:.3f} ({result['sentiment_label']})")
                return result
            else:
                return self._simulated_sentiment(symbol)
                
        except Exception as e:
            logger.error(f"Error getting news sentiment for {symbol}: {e}")
            return self._simulated_sentiment(symbol)

    def _fetch_free_rss_headlines(self, symbol: str, query: str) -> List[Dict[str, Any]]:
        """Combine multiple free RSS feeds and de-duplicate headlines by title."""
        combined = self._fetch_yahoo_rss_headlines(symbol=symbol) + self._fetch_google_news_rss_headlines(query=query)
        deduped: List[Dict[str, Any]] = []
        seen_titles = set()

        for item in combined:
            title = str(item.get('title', '')).strip().lower()
            if not title or title in seen_titles:
                continue
            seen_titles.add(title)
            deduped.append(item)

        return deduped

    def _get_cached_rss(self, cache_key: str) -> Optional[List[Dict[str, Any]]]:
        entry = self._rss_cache.get(cache_key)
        if not entry:
            return None

        age = time.time() - float(entry.get('ts', 0.0))
        if age > self.rss_cache_ttl_seconds:
            self._rss_cache.pop(cache_key, None)
            return None

        data = entry.get('data')
        if isinstance(data, list):
            return data
        return None

    def _set_cached_rss(self, cache_key: str, data: List[Dict[str, Any]]) -> None:
        self._rss_cache[cache_key] = {'ts': time.time(), 'data': data}

    def _fetch_yahoo_rss_headlines(self, symbol: str) -> List[Dict[str, Any]]:
        """Fetch recent finance headlines from Yahoo RSS for a given symbol (free source)."""
        cache_key = f"yahoo::{symbol.upper()}"
        cached = self._get_cached_rss(cache_key)
        if cached is not None:
            return cached

        try:
            url = f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={symbol}&region=US&lang=en-US"
            resp = requests.get(url, timeout=20)
            if resp.status_code == 429:
                logger.info(f"Yahoo RSS rate limit reached for {symbol}; continuing with other sources")
                self._set_cached_rss(cache_key, [])
                return []
            resp.raise_for_status()

            root = ET.fromstring(resp.text)
            items: List[Dict[str, Any]] = []

            for item in root.findall("./channel/item")[:25]:
                title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                pub_date = (item.findtext("pubDate") or "").strip()
                if not title:
                    continue
                items.append(
                    {
                        'title': title,
                        'url': link,
                        'published_at': pub_date,
                        'source': 'Yahoo Finance RSS',
                    }
                )

            self._set_cached_rss(cache_key, items)
            return items
        except Exception as e:
            logger.warning(f"Yahoo RSS sentiment fetch failed for {symbol}: {e}")
            return []

    def _fetch_google_news_rss_headlines(self, query: str) -> List[Dict[str, Any]]:
        """Fetch recent Google News RSS headlines for the symbol/company query (free source)."""
        cache_key = f"google::{query.strip().lower()}"
        cached = self._get_cached_rss(cache_key)
        if cached is not None:
            return cached

        try:
            q = quote_plus(f"{query} stock")
            url = f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
            resp = requests.get(url, timeout=20)
            if resp.status_code == 429:
                logger.info(f"Google News RSS rate limit reached for {query}; continuing with other sources")
                self._set_cached_rss(cache_key, [])
                return []
            resp.raise_for_status()

            root = ET.fromstring(resp.text)
            items: List[Dict[str, Any]] = []

            for item in root.findall("./channel/item")[:25]:
                title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                pub_date = (item.findtext("pubDate") or "").strip()
                if not title:
                    continue
                items.append(
                    {
                        'title': title,
                        'url': link,
                        'published_at': pub_date,
                        'source': 'Google News RSS',
                    }
                )

            self._set_cached_rss(cache_key, items)
            return items
        except Exception as e:
            logger.warning(f"Google News RSS sentiment fetch failed for {query}: {e}")
            return []
    
    def _analyze_text_sentiment(self, text: str) -> float:
        """
        Analyze sentiment of text using TextBlob
        
        Args:
            text: Text to analyze
            
        Returns:
            Sentiment score from -1 (very negative) to +1 (very positive)
        """
        try:
            if not TEXTBLOB_AVAILABLE:
                # Simple keyword-based sentiment
                return self._keyword_sentiment(text)
            
            blob = TextBlob(text)
            # TextBlob returns polarity from -1 to 1
            return blob.sentiment.polarity
            
        except Exception as e:
            logger.debug(f"Error analyzing text sentiment: {e}")
            return 0.0
    
    def _keyword_sentiment(self, text: str) -> float:
        """
        Simple keyword-based sentiment analysis (fallback)
        """
        text_lower = text.lower()
        
        positive_keywords = [
            'bullish', 'growth', 'profit', 'gain', 'up', 'rise', 'surge',
            'strong', 'outperform', 'beat', 'exceed', 'positive', 'rally',
            'breakthrough', 'innovation', 'success', 'boost', 'upgrade'
        ]
        
        negative_keywords = [
            'bearish', 'loss', 'decline', 'fall', 'drop', 'crash', 'weak',
            'underperform', 'miss', 'negative', 'risk', 'concern', 'warning',
            'downgrade', 'cut', 'layoff', 'lawsuit', 'probe', 'investigation'
        ]
        
        positive_count = sum(1 for keyword in positive_keywords if keyword in text_lower)
        negative_count = sum(1 for keyword in negative_keywords if keyword in text_lower)
        
        total = positive_count + negative_count
        if total == 0:
            return 0.0
        
        # Normalize to -1 to 1 range
        return (positive_count - negative_count) / total
    
    def _get_sentiment_label(self, score: float) -> str:
        """Convert sentiment score to label"""
        if score > 0.3:
            return "Very Positive"
        elif score > 0.1:
            return "Positive"
        elif score > -0.1:
            return "Neutral"
        elif score > -0.3:
            return "Negative"
        else:
            return "Very Negative"
    
    def _calculate_confidence(self, sentiments: List[float]) -> float:
        """
        Calculate confidence based on sentiment consistency
        
        Higher confidence when sentiments agree
        """
        if len(sentiments) < 2:
            return 0.5
        
        # Calculate standard deviation
        import numpy as np
        std = np.std(sentiments)
        
        # Lower std = higher confidence
        # Map std to 0-1 range (assuming std ranges from 0 to 1)
        confidence = 1.0 - min(std, 1.0)
        
        return confidence
    
    def _simulated_sentiment(self, symbol: str) -> Dict[str, Any]:
        """
        Return simulated sentiment (when API not available)
        """
        import random
        
        # Generate semi-random but consistent sentiment for symbol
        random.seed(hash(symbol) % 1000)
        sentiment_score = random.uniform(-0.3, 0.5)  # Slight positive bias
        
        return {
            'symbol': symbol,
            'sentiment_score': sentiment_score,
            'sentiment_label': self._get_sentiment_label(sentiment_score),
            'confidence': 0.5,
            'article_count': 0,
            'positive_count': 0,
            'negative_count': 0,
            'neutral_count': 0,
            'recent_articles': [],
            'recent_headlines': [],
            'source_breakdown': {
                'news_api_count': 0,
                'rss_count': 0,
            },
            'analyzed_at': datetime.now().isoformat(),
            'simulated': True
        }
    
    async def get_batch_sentiment(
        self,
        symbols: List[str],
        company_names: Optional[Dict[str, str]] = None
    ) -> Dict[str, Dict[str, Any]]:
        """
        Get sentiment for multiple symbols in parallel
        
        Args:
            symbols: List of stock symbols
            company_names: Optional dict mapping symbols to company names
            
        Returns:
            Dictionary mapping symbols to sentiment data
        """
        company_names = company_names or {}
        
        tasks = [
            self.get_news_sentiment(symbol, company_names.get(symbol))
            for symbol in symbols
        ]
        
        results = await asyncio.gather(*tasks)
        
        return {
            symbol: result
            for symbol, result in zip(symbols, results)
        }
    
    def get_sentiment_signal(self, sentiment_score: float, confidence: float) -> Dict[str, Any]:
        """
        Convert sentiment to trading signal
        
        Args:
            sentiment_score: Sentiment score (-1 to 1)
            confidence: Confidence level (0 to 1)
            
        Returns:
            Trading signal with recommendation
        """
        # Only act on strong sentiment with high confidence
        if confidence < 0.6:
            return {
                'signal': 'HOLD',
                'confidence': confidence,
                'reason': 'Low confidence in sentiment'
            }
        
        if sentiment_score > 0.3:
            return {
                'signal': 'BUY',
                'strength': min(sentiment_score * confidence, 1.0),
                'confidence': confidence,
                'reason': f'Positive sentiment ({sentiment_score:.2f})'
            }
        elif sentiment_score < -0.3:
            return {
                'signal': 'SELL',
                'strength': min(abs(sentiment_score) * confidence, 1.0),
                'confidence': confidence,
                'reason': f'Negative sentiment ({sentiment_score:.2f})'
            }
        else:
            return {
                'signal': 'HOLD',
                'confidence': confidence,
                'reason': 'Neutral sentiment'
            }


class SentimentFeatures:
    """
    Generate sentiment-based features for ML models
    """
    
    def __init__(self, sentiment_analyzer: SentimentAnalyzer):
        self.analyzer = sentiment_analyzer
    
    async def create_sentiment_features(
        self,
        symbol: str,
        company_name: Optional[str] = None
    ) -> Dict[str, float]:
        """
        Create sentiment features for a symbol
        
        Returns feature dict that can be added to ML model input
        """
        try:
            sentiment_data = await self.analyzer.get_news_sentiment(symbol, company_name)
            
            features = {
                'sentiment_score': sentiment_data['sentiment_score'],
                'sentiment_confidence': sentiment_data['confidence'],
                'sentiment_positive_ratio': (
                    sentiment_data['positive_count'] / sentiment_data['article_count']
                    if sentiment_data['article_count'] > 0 else 0
                ),
                'sentiment_negative_ratio': (
                    sentiment_data['negative_count'] / sentiment_data['article_count']
                    if sentiment_data['article_count'] > 0 else 0
                ),
                'sentiment_article_count': min(sentiment_data['article_count'] / 50.0, 1.0),  # Normalize
            }
            
            return features
            
        except Exception as e:
            logger.error(f"Error creating sentiment features: {e}")
            return {
                'sentiment_score': 0.0,
                'sentiment_confidence': 0.0,
                'sentiment_positive_ratio': 0.0,
                'sentiment_negative_ratio': 0.0,
                'sentiment_article_count': 0.0
            }


if __name__ == "__main__":
    """Example usage"""
    
    async def main():
        # Load API key from environment
        from dotenv import load_dotenv
        load_dotenv()
        
        import os
        api_key = os.getenv('NEWS_API_KEY')
        
        # Initialize analyzer with API key
        analyzer = SentimentAnalyzer(
            news_api_key=api_key,
            include_rss=True,
        )
        
        # Test symbols
        symbols = ['AAPL', 'GOOGL', 'TSLA']
        
        logger.info("Testing Sentiment Analysis")
        logger.info("="*50)
        
        # Get sentiment for single symbol
        result = await analyzer.get_news_sentiment('AAPL', 'Apple Inc')
        logger.info(f"\nApple Sentiment: {result['sentiment_label']} ({result['sentiment_score']:.3f})")
        
        # Get batch sentiment
        batch_results = await analyzer.get_batch_sentiment(symbols)
        
        logger.info("\n" + "="*50)
        logger.info("Batch Sentiment Results")
        logger.info("="*50)
        
        for symbol, data in batch_results.items():
            signal = analyzer.get_sentiment_signal(data['sentiment_score'], data['confidence'])
            logger.info(f"\n{symbol}:")
            logger.info(f"  Sentiment: {data['sentiment_label']} ({data['sentiment_score']:.3f})")
            logger.info(f"  Signal: {signal['signal']} - {signal['reason']}")
        
        # Create sentiment features
        feature_gen = SentimentFeatures(analyzer)
        features = await feature_gen.create_sentiment_features('AAPL')
        
        logger.info("\n" + "="*50)
        logger.info("Sentiment Features for ML")
        logger.info("="*50)
        for feature, value in features.items():
            logger.info(f"{feature}: {value:.4f}")
    
    # Run example
    asyncio.run(main())
