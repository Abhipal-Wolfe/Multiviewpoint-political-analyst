"""
Unit Tests for News Pipeline
Tests core functions with clear performance metrics
"""

import pytest
import time
from unittest.mock import Mock, patch, MagicMock
import sys
import os

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class TestTextProcessing:
    """Test suite for text processing utilities"""
    
    def test_clean_text(self):
        """Test text cleaning removes extra whitespace"""
        from integrated_news_pipeline import clean_text
        
        # Standard cases
        assert clean_text("  Hello   World  ") == "Hello World"
        assert clean_text("Line1\n\nLine2") == "Line1 Line2"
        assert clean_text("\t\tTabbed\t\tText\t\t") == "Tabbed Text"
        
        # Edge cases
        assert clean_text(None) == ""
        assert clean_text("") == ""
        assert clean_text("   ") == ""
        
        print("✅ test_clean_text PASSED")
    
    def test_domain_extraction(self):
        """Test domain extraction from various URLs"""
        from integrated_news_pipeline import domain_of
        
        test_cases = [
            ("https://www.nytimes.com/2024/article", "nytimes.com"),
            ("https://abcnews.go.com/Politics", "abcnews.go.com"),
            ("http://cnn.com/article?utm=123", "cnn.com"),
            ("https://www.bbc.co.uk/news", "bbc.co.uk"),
            ("https://feeds.reuters.com/reuters/topNews", "reuters.com"),
        ]
        
        for url, expected in test_cases:
            result = domain_of(url)
            assert result == expected, f"Failed for {url}: got {result}, expected {expected}"
        
        print(f"✅ test_domain_extraction PASSED ({len(test_cases)} cases)")
    
    def test_keyword_hits(self):
        """Test keyword hit counting with word boundaries"""
        from integrated_news_pipeline import keyword_hits
        
        text = "Immigration policy reform includes border security and visa changes"
        
        # Exact matches
        assert keyword_hits(text, ["immigration"]) == 1
        assert keyword_hits(text, ["immigration", "border", "visa"]) == 3
        assert keyword_hits(text, ["healthcare"]) == 0
        
        # Case insensitivity
        assert keyword_hits(text.upper(), ["immigration"]) == 1
        
        # Word boundaries (should not match partial words)
        assert keyword_hits("reimagining borders", ["immigration"]) == 0
        
        # Multiple occurrences
        text2 = "border security at the border with border patrol"
        assert keyword_hits(text2, ["border"]) == 3
        
        print("✅ test_keyword_hits PASSED")


class TestTokenManagement:
    """Test suite for Groq API token budget management"""
    
    def test_token_budget_calculation(self):
        """Test dynamic token allocation stays within limits"""
        from integrated_news_pipeline import calculate_max_chars_for_articles
        
        test_cases = [
            (5, 6000),    # Few articles = more chars each
            (15, 2000),   # Medium articles
            (30, 1000),   # Many articles = fewer chars each
            (50, 500),    # Very many = minimum chars
        ]
        
        results = []
        for num_articles, expected_min_chars in test_cases:
            result = calculate_max_chars_for_articles(num_articles)
            
            # Assertions
            assert result >= 500, f"Should never go below 500 chars, got {result}"
            assert result <= 15000, f"Should cap at 15K chars, got {result}"
            assert result >= expected_min_chars * 0.8, \
                f"Expected at least {expected_min_chars * 0.8} for {num_articles} articles, got {result}"
            
            results.append((num_articles, result))
        
        print("\n📊 Token Budget Test Results:")
        for num, chars in results:
            print(f"   {num:3} articles → {chars:5} chars/article")
        
        print("✅ test_token_budget_calculation PASSED")
    
    def test_token_budget_never_exceeds_limit(self):
        """Stress test: Verify token limit is never exceeded"""
        from integrated_news_pipeline import (
            calculate_max_chars_for_articles,
            GROQ_INPUT_TOKEN_LIMIT,
            CHARS_PER_TOKEN
        )
        
        scenarios = [5, 10, 15, 20, 30, 50, 100]
        
        print("\n🔬 Token Limit Stress Test:")
        for num_articles in scenarios:
            chars_per_article = calculate_max_chars_for_articles(num_articles)
            
            # Simulate total usage
            total_article_chars = num_articles * chars_per_article
            prompt_overhead = 2000 + (num_articles * 100)
            total_chars = total_article_chars + prompt_overhead
            estimated_tokens = total_chars / CHARS_PER_TOKEN
            
            # Critical assertion
            assert estimated_tokens < GROQ_INPUT_TOKEN_LIMIT, \
                f"Token limit exceeded for {num_articles} articles: {estimated_tokens} tokens"
            
            usage_pct = (estimated_tokens / GROQ_INPUT_TOKEN_LIMIT) * 100
            print(f"   {num_articles:3} articles: {estimated_tokens:7.0f} tokens ({usage_pct:5.1f}% of limit)")
        
        print("✅ test_token_budget_never_exceeds_limit PASSED")


class TestCacheOperations:
    """Test suite for Redis cache functionality"""
    
    @pytest.mark.skipif(
        not os.environ.get("REDIS_AVAILABLE"),
        reason="Redis not available in test environment"
    )
    def test_redis_connection(self):
        """Test Redis connection"""
        try:
            import redis
            r = redis.Redis(host='localhost', port=6379, socket_connect_timeout=2)
            r.ping()
            print("✅ Redis connection successful")
        except Exception as e:
            pytest.skip(f"Redis not available: {e}")
    
    @pytest.mark.skipif(
        not os.environ.get("REDIS_AVAILABLE"),
        reason="Redis not available in test environment"
    )
    def test_bias_cache_operations(self):
        """Test bias cache set/get operations"""
        from integrated_news_pipeline import (
            get_cached_bias,
            set_cached_bias,
            redis_client,
            REDIS_KEY_PREFIX
        )
        
        if not redis_client:
            pytest.skip("Redis client not initialized")
        
        domain = "test-cache-domain.com"
        bias_data = {
            "bias_label": "Left",
            "bias_score": -0.5,
            "confidence": "High",
            "reasoning": "Test reasoning"
        }
        
        # Clear any existing data
        redis_client.delete(f"{REDIS_KEY_PREFIX}{domain}")
        
        # Test SET
        start = time.time()
        set_cached_bias(domain, bias_data)
        write_time = (time.time() - start) * 1000  # Convert to ms
        
        # Test GET
        start = time.time()
        cached = get_cached_bias(domain)
        read_time = (time.time() - start) * 1000
        
        # Assertions
        assert cached is not None, "Should retrieve cached data"
        assert cached["bias_label"] == "Left"
        assert cached["bias_score"] == -0.5
        assert cached["confidence"] == "High"
        
        # Performance assertions
        assert write_time < 50, f"Cache write too slow: {write_time:.2f}ms"
        assert read_time < 50, f"Cache read too slow: {read_time:.2f}ms"
        
        # Test TTL
        ttl = redis_client.ttl(f"{REDIS_KEY_PREFIX}{domain}")
        assert ttl > 0, "Should have TTL set"
        
        print(f"\n📊 Cache Performance:")
        print(f"   Write time: {write_time:.2f}ms")
        print(f"   Read time: {read_time:.2f}ms")
        print(f"   TTL: {ttl} seconds ({ttl/86400:.1f} days)")
        print("✅ test_bias_cache_operations PASSED")


class TestScoringFunctions:
    """Test suite for article scoring and ranking"""
    
    @pytest.mark.slow
    def test_keyword_expansion(self):
        """Test keyword expansion generates relevant terms"""
        from integrated_news_pipeline import expand_keywords
        
        query = "immigration policy"
        max_terms = 20
        
        start = time.time()
        keywords = expand_keywords(query, max_terms=max_terms)
        elapsed = time.time() - start
        
        # Basic validation
        assert len(keywords) > 0, "Should generate at least 1 keyword"
        assert len(keywords) <= max_terms, f"Should respect max_terms limit, got {len(keywords)}"
        assert all(isinstance(k, str) for k in keywords), "All keywords should be strings"
        assert all(len(k) > 0 for k in keywords), "No empty keywords"
        
        # Deduplication
        assert len(keywords) == len(set(keywords)), "Should not have duplicates"
        
        # Stopword filtering
        stopwords = {'the', 'a', 'an', 'of', 'to', 'in', 'on', 'for', 'with'}
        assert not any(k in stopwords for k in keywords), "Should filter stopwords"
        
        # Performance
        assert elapsed < 3.0, f"Keyword expansion too slow: {elapsed:.2f}s"
        
        print(f"\n📊 Keyword Expansion Results:")
        print(f"   Generated: {len(keywords)} keywords")
        print(f"   Time: {elapsed:.2f}s")
        print(f"   Sample: {keywords[:5]}")
        print("✅ test_keyword_expansion PASSED")
    
    @pytest.mark.slow
    def test_relevance_ranking(self):
        """Test article ranking by relevance score"""
        from integrated_news_pipeline import initial_rank_articles
        
        query = "climate change"
        raw_items = [
            {
                "url": "https://example.com/1",
                "title": "Climate Change Impacts on Agriculture",
                "summary": "Global warming affects crop yields worldwide with rising temperatures",
                "published": "2024-01-01"
            },
            {
                "url": "https://example.com/2",
                "title": "Unrelated Political News Story",
                "summary": "Congress debates infrastructure bill with bipartisan support",
                "published": "2024-01-02"
            },
            {
                "url": "https://example.com/3",
                "title": "Climate Scientists Warn of Rising Sea Levels",
                "summary": "New research shows accelerating climate trends and temperature increases",
                "published": "2024-01-03"
            },
            {
                "url": "https://example.com/4",
                "title": "Weather Report for This Week",
                "summary": "Sunny skies expected with mild temperatures across the region",
                "published": "2024-01-04"
            }
        ]
        
        keywords = ["climate", "change", "warming", "temperature", "global"]
        
        start = time.time()
        ranked = initial_rank_articles(query, raw_items, keywords, limit=10)
        elapsed = time.time() - start
        
        # Basic validation
        assert len(ranked) <= 10, "Should respect limit"
        assert len(ranked) >= 2, "Should return relevant articles"
        
        # Verify sorting
        for i in range(len(ranked) - 1):
            assert ranked[i]["relevance_score"] >= ranked[i+1]["relevance_score"], \
                "Should be sorted descending by relevance"
        
        # Verify score range
        for article in ranked:
            assert 0 <= article["relevance_score"] <= 1, \
                f"Score out of bounds: {article['relevance_score']}"
        
        # Verify top articles are actually relevant
        top_titles = [a["title"].lower() for a in ranked[:2]]
        assert any("climate" in title for title in top_titles), \
            f"Top articles should mention climate. Got: {top_titles}"
        
        # Performance
        assert elapsed < 1.0, f"Ranking too slow: {elapsed:.2f}s for {len(raw_items)} articles"
        
        print(f"\n📊 Ranking Results:")
        print(f"   Input articles: {len(raw_items)}")
        print(f"   Ranked articles: {len(ranked)}")
        print(f"   Top score: {ranked[0]['relevance_score']:.3f}")
        print(f"   Bottom score: {ranked[-1]['relevance_score']:.3f}")
        print(f"   Time: {elapsed:.3f}s")
        print("\n   Top 3 articles:")
        for i, art in enumerate(ranked[:3], 1):
            print(f"   {i}. [{art['relevance_score']:.3f}] {art['title'][:50]}")
        
        print("✅ test_relevance_ranking PASSED")


class TestPerformanceMetrics:
    """Performance benchmarks for critical functions"""
    
    def test_clean_text_performance(self):
        """Benchmark text cleaning performance"""
        from integrated_news_pipeline import clean_text
        
        # Generate test data
        test_text = "  " + "  ".join(["word"] * 1000) + "  "
        
        start = time.time()
        for _ in range(100):
            clean_text(test_text)
        elapsed = time.time() - start
        
        avg_time_ms = (elapsed / 100) * 1000
        
        assert avg_time_ms < 5, f"clean_text too slow: {avg_time_ms:.2f}ms"
        
        print(f"\n⚡ Performance: clean_text")
        print(f"   100 iterations: {elapsed:.3f}s")
        print(f"   Avg per call: {avg_time_ms:.2f}ms")
        print("✅ Performance target met")
    
    def test_domain_extraction_performance(self):
        """Benchmark domain extraction performance"""
        from integrated_news_pipeline import domain_of
        
        test_urls = [
            f"https://example{i}.com/article/{i}?param=value"
            for i in range(100)
        ]
        
        start = time.time()
        for url in test_urls:
            domain_of(url)
        elapsed = time.time() - start
        
        avg_time_ms = (elapsed / len(test_urls)) * 1000
        
        assert avg_time_ms < 1, f"domain_of too slow: {avg_time_ms:.2f}ms"
        
        print(f"\n⚡ Performance: domain_of")
        print(f"   100 URLs: {elapsed:.3f}s")
        print(f"   Avg per call: {avg_time_ms:.2f}ms")
        print("✅ Performance target met")


# Pytest configuration
def pytest_configure(config):
    """Configure pytest with custom markers"""
    config.addinivalue_line("markers", "slow: marks tests as slow (deselect with '-m \"not slow\"')")
    config.addinivalue_line("markers", "integration: integration tests")
    config.addinivalue_line("markers", "performance: performance benchmarks")


if __name__ == "__main__":
    # Run with: python test_unit.py
    pytest.main([__file__, "-v", "-s"])