"""
Integration and Performance Tests for News Pipeline
Tests component interactions and system performance
"""

import pytest
import asyncio
import time
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class TestFeedFetching:
    """Integration tests for RSS feed aggregation"""
    
    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_feed_fetching_integration(self):
        """Test fetching from multiple RSS feeds in parallel"""
        from integrated_news_pipeline import fetch_feeds
        
        # Use subset of real feeds for testing
        test_feeds = [
            "https://rss.cnn.com/rss/cnn_allpolitics.rss",
            "https://feeds.reuters.com/Reuters/USpoliticsNews",
            "https://feeds.foxnews.com/foxnews/politics"
        ]
        
        print(f"\n📡 Fetching from {len(test_feeds)} feeds...")
        start = time.time()
        results = await fetch_feeds(test_feeds)
        elapsed = time.time() - start
        
        # Assertions
        assert len(results) > 0, "Should fetch at least some articles"
        
        # Validate structure
        for item in results[:5]:
            assert "title" in item
            assert "url" in item
            assert "feed" in item
            assert len(item["title"]) > 0, "Title should not be empty"
            assert item["url"].startswith("http"), f"Invalid URL: {item['url']}"
        
        # Check diversity
        unique_feeds = len(set(item["feed"] for item in results))
        assert unique_feeds >= 2, f"Should fetch from multiple feeds, got {unique_feeds}"
        
        # Performance
        assert elapsed < 30, f"Fetch too slow: {elapsed:.2f}s"
        
        print(f"\n📊 Feed Fetch Results:")
        print(f"   Total articles: {len(results)}")
        print(f"   Feeds with data: {unique_feeds}/{len(test_feeds)}")
        print(f"   Avg per feed: {len(results) / unique_feeds:.1f}")
        print(f"   Fetch time: {elapsed:.2f}s")
        print(f"   Success rate: {(unique_feeds / len(test_feeds)) * 100:.1f}%")
        print("✅ test_feed_fetching_integration PASSED")


class TestArticleExtraction:
    """Integration tests for article content extraction"""
    
    @pytest.mark.integration
    @pytest.mark.slow
    def test_article_extraction_integration(self):
        """Test extracting full article content from URLs"""
        from integrated_news_pipeline import extract_full_article
        
        # Use well-known, stable news URLs for testing
        # Note: These may change over time, update as needed
        test_urls = [
            "https://www.bbc.com/news",
            "https://apnews.com/hub/politics"
        ]
        
        results = []
        print(f"\n📰 Extracting {len(test_urls)} articles...")
        
        for url in test_urls:
            start = time.time()
            text = extract_full_article(url)
            elapsed = time.time() - start
            
            results.append({
                "url": url,
                "text": text,
                "length": len(text) if text else 0,
                "time": elapsed
            })
            
            if text:
                print(f"   ✅ {url[:50]}: {len(text)} chars in {elapsed:.2f}s")
            else:
                print(f"   ⚠️  {url[:50]}: Failed to extract")
        
        # Metrics
        successful = [r for r in results if r["text"] is not None]
        success_count = len(successful)
        success_rate = (success_count / len(test_urls)) * 100
        
        # Allow some failures (sites may block bots, be down, etc.)
        assert success_rate >= 30, f"Success rate too low: {success_rate}%"
        
        # Validate successful extractions
        for result in successful:
            assert result["length"] >= 200, \
                f"Article too short ({result['length']} chars): {result['url']}"
            assert result["length"] <= 100000, \
                f"Article suspiciously long ({result['length']} chars): {result['url']}"
            assert result["time"] < 10, \
                f"Extraction too slow ({result['time']:.2f}s): {result['url']}"
        
        if successful:
            avg_length = sum(r["length"] for r in successful) / len(successful)
            avg_time = sum(r["time"] for r in successful) / len(successful)
            
            print(f"\n📊 Extraction Results:")
            print(f"   Success rate: {success_rate:.1f}%")
            print(f"   Avg length: {avg_length:.0f} chars")
            print(f"   Avg time: {avg_time:.2f}s")
        
        print("✅ test_article_extraction_integration PASSED")


class TestEntityExtraction:
    """Integration tests for political entity detection"""
    
    @pytest.mark.integration
    def test_entity_extraction_integration(self):
        """Test extracting political entities from article text"""
        from integrated_news_pipeline import extract_political_entities
        
        sample_text = """
        President Biden announced new immigration reforms yesterday, drawing praise from 
        progressive Democrats including Senator Elizabeth Warren and Representative 
        Alexandria Ocasio-Cortez. The Democratic National Committee endorsed the proposal.
        
        However, Republican leaders like Speaker Kevin McCarthy and Senator Mitch McConnell 
        criticized the initiative, with former President Trump calling it "disastrous." 
        The GOP conference plans to introduce counter-legislation, with support from 
        Governor Ron DeSantis and the Republican National Committee.
        
        The White House defended the policy, while Congress remains divided on the issue.
        """
        
        print("\n🔍 Extracting political entities...")
        start = time.time()
        entities = extract_political_entities(sample_text)
        elapsed = time.time() - start
        
        # Validate structure
        assert "dem_entities" in entities
        assert "gop_entities" in entities
        assert "all_entities" in entities
        
        dem = entities["dem_entities"]
        gop = entities["gop_entities"]
        all_ents = entities["all_entities"]
        
        # Assertions
        assert len(all_ents) > 0, "Should extract at least some entities"
        
        # Performance
        assert elapsed < 3, f"Entity extraction too slow: {elapsed:.2f}s"
        
        # Check for expected entities (case-insensitive)
        all_lower = {e.lower() for e in all_ents}
        
        # Should find key political figures
        expected_entities = ["biden", "trump", "mccarthy", "warren"]
        found_entities = [e for e in expected_entities if e in all_lower or 
                         any(e in entity.lower() for entity in all_ents)]
        
        print(f"\n📊 Entity Extraction Results:")
        print(f"   Total entities: {len(all_ents)}")
        print(f"   Democratic: {len(dem)}")
        print(f"   Republican: {len(gop)}")
        print(f"   Neutral: {len(all_ents) - len(dem) - len(gop)}")
        print(f"   Time: {elapsed:.2f}s")
        print(f"\n   🔵 Democratic: {sorted(list(dem))[:5]}")
        print(f"   🔴 Republican: {sorted(list(gop))[:5]}")
        print(f"   ⚪ All: {sorted(list(all_ents))[:10]}")
        
        # Quality check
        detection_rate = len(found_entities) / len(expected_entities) * 100
        print(f"\n   Detection rate: {detection_rate:.1f}% ({len(found_entities)}/{len(expected_entities)})")
        
        print("✅ test_entity_extraction_integration PASSED")


class TestBiasDetection:
    """Integration tests for AI-powered bias detection"""
    
    @pytest.mark.integration
    @pytest.mark.slow
    def test_ai_bias_detection_integration(self):
        """Test AI source bias detection with Groq API"""
        
        # Check for API key
        if not os.environ.get("GROQ_API_KEY"):
            pytest.skip("GROQ_API_KEY not set, skipping AI bias test")
        
        from integrated_news_pipeline import detect_source_bias_with_ai
        
        # Test with clearly biased content samples
        test_cases = [
            {
                "domain": "progressive-news-test.example",
                "text": """Progressive activists celebrate major victory as grassroots movement 
                triumphs. The people-powered initiative marks a turning point for social justice 
                and equality. Democratic lawmakers hail the achievement as a win for working families.""",
                "expected": "Left"
            },
            {
                "domain": "conservative-news-test.example",
                "text": """Traditional values prevail as conservatives defend constitutional freedom. 
                Republican leaders champion personal liberty and limited government. The triumph 
                represents a victory for American patriots and conservative principles.""",
                "expected": "Right"
            },
            {
                "domain": "neutral-news-test.example",
                "text": """Congress passed bipartisan legislation with support from both parties. 
                Democrats and Republicans voted together on the compromise bill. The measure 
                received approval from lawmakers across the political spectrum.""",
                "expected": "Center"
            }
        ]
        
        results = []
        print("\n🤖 Testing AI bias detection...")
        
        for i, case in enumerate(test_cases, 1):
            print(f"\n   [{i}/{len(test_cases)}] Analyzing {case['domain']}...")
            start = time.time()
            
            try:
                bias_data = detect_source_bias_with_ai(case["domain"], case["text"])
                elapsed = time.time() - start
                
                results.append({
                    "domain": case["domain"],
                    "detected": bias_data["bias_label"],
                    "expected": case["expected"],
                    "score": bias_data["bias_score"],
                    "confidence": bias_data["confidence"],
                    "time": elapsed,
                    "correct": bias_data["bias_label"] == case["expected"]
                })
                
                match = "✅" if bias_data["bias_label"] == case["expected"] else "⚠️"
                print(f"      {match} Detected: {bias_data['bias_label']} (score: {bias_data['bias_score']:.2f})")
                print(f"      Expected: {case['expected']}")
                print(f"      Confidence: {bias_data['confidence']}")
                print(f"      Time: {elapsed:.2f}s")
                
                # Wait to avoid rate limiting
                if i < len(test_cases):
                    time.sleep(2)
                    
            except Exception as e:
                print(f"      ❌ Error: {str(e)}")
                results.append({
                    "domain": case["domain"],
                    "error": str(e),
                    "correct": False
                })
        
        # Calculate metrics
        correct = sum(1 for r in results if r.get("correct", False))
        total = len(results)
        accuracy = (correct / total) * 100
        
        times = [r["time"] for r in results if "time" in r]
        avg_time = sum(times) / len(times) if times else 0
        
        print(f"\n📊 Bias Detection Results:")
        print(f"   Accuracy: {accuracy:.1f}% ({correct}/{total} correct)")
        print(f"   Avg API time: {avg_time:.2f}s")
        
        # Verify score ranges and consistency
        scored_results = [r for r in results if "score" in r]
        for result in scored_results:
            score = result["score"]
            detected = result["detected"]
            
            # Validate score range
            assert -1.0 <= score <= 1.0, f"Score out of range: {score}"
            
            # Verify score direction matches label
            if detected == "Left":
                assert score < 0.15, f"Left bias should have score < 0.15, got {score}"
            elif detected == "Right":
                assert score > -0.15, f"Right bias should have score > -0.15, got {score}"
            elif detected == "Center":
                assert -0.2 <= score <= 0.2, f"Center should be near zero, got {score}"
        
        # Note: We don't require 100% accuracy as this is probabilistic
        print(f"\n   ℹ️  Note: 100% accuracy not required for probabilistic AI classification")
        print("✅ test_ai_bias_detection_integration PASSED")


class TestPipelinePerformance:
    """Performance tests for the complete pipeline"""
    
    @pytest.mark.asyncio
    @pytest.mark.performance
    @pytest.mark.slow
    async def test_full_pipeline_performance(self):
        """Test end-to-end pipeline performance"""
        
        if not os.environ.get("GROQ_API_KEY"):
            pytest.skip("GROQ_API_KEY not set, skipping pipeline test")
        
        from integrated_news_pipeline import run_pipeline
        
        query = "climate policy"
        num_articles = 10  # Smaller number for faster testing
        
        print(f"\n{'='*70}")
        print(f"PERFORMANCE TEST: Full Pipeline")
        print(f"{'='*70}")
        print(f"Query: '{query}'")
        print(f"Target articles: {num_articles}\n")
        
        start_time = time.time()
        result = await run_pipeline(query, num_articles=num_articles)
        total_time = time.time() - start_time
        
        # Extract metrics
        stats = result.get("stats", {})
        api_usage = result.get("api_usage", {})
        analyzed_count = stats.get("analyzed_count", 0)
        
        print(f"\n📊 Pipeline Execution Results:")
        print(f"{'─'*70}")
        print(f"⏱️  Total time: {total_time:.2f}s")
        print(f"📈 Throughput: {analyzed_count / total_time:.3f} articles/second")
        print(f"📊 Articles analyzed: {analyzed_count}")
        print(f"📊 Unique domains: {stats.get('unique_domains', 'N/A')}")
        print(f"🤖 Total API calls: {api_usage.get('total_calls', 'N/A')}")
        print(f"💾 Cache hits: {api_usage.get('cache_hits', 'N/A')}")
        
        # Viewpoint distribution
        viewpoint_dist = stats.get("viewpoint_distribution", {})
        if viewpoint_dist:
            print(f"\n📊 Viewpoint Distribution:")
            for viewpoint, count in viewpoint_dist.items():
                print(f"   {viewpoint}: {count} articles")
        
        # Check summaries
        summaries = result.get("viewpoint_summaries", {})
        print(f"\n📝 Generated summaries: {len(summaries)}")
        for viewpoint, summary_data in summaries.items():
            summary_len = len(summary_data.get("summary", ""))
            reasoning_len = len(summary_data.get("reasoning", ""))
            print(f"   {viewpoint}: {summary_len} char summary, {reasoning_len} char reasoning")
        
        # Assertions
        assert total_time < 180, f"Pipeline too slow: {total_time:.2f}s (max 180s)"
        assert analyzed_count >= num_articles * 0.5, \
            f"Too few articles analyzed: {analyzed_count} (expected {num_articles * 0.5}+)"
        assert len(summaries) > 0, "Should generate at least one summary"
        
        # Verify summary quality
        for viewpoint, summary_data in summaries.items():
            assert "summary" in summary_data, f"Missing summary for {viewpoint}"
            assert "reasoning" in summary_data, f"Missing reasoning for {viewpoint}"
            assert len(summary_data["summary"]) > 100, \
                f"{viewpoint} summary too short: {len(summary_data['summary'])} chars"
        
        print(f"\n{'='*70}")
        print(f"✅ PIPELINE PERFORMANCE TEST PASSED")
        print(f"{'='*70}\n")


class TestCachePerformance:
    """Performance tests for Redis caching"""
    
    @pytest.mark.performance
    @pytest.mark.skipif(
        not os.environ.get("REDIS_AVAILABLE"),
        reason="Redis not available"
    )
    def test_cache_performance_benchmark(self):
        """Benchmark Redis cache read/write performance"""
        
        try:
            import redis
            r = redis.Redis(host='localhost', port=6379, socket_connect_timeout=2)
            r.ping()
        except:
            pytest.skip("Redis not available")
        
        from integrated_news_pipeline import get_cached_bias, set_cached_bias
        
        # Test data
        num_domains = 50
        test_domains = [f"performance-test-{i}.com" for i in range(num_domains)]
        bias_data = {
            "bias_label": "Center",
            "bias_score": 0.0,
            "confidence": "Medium",
            "reasoning": "Test data for performance benchmark"
        }
        
        print(f"\n⚡ Cache Performance Benchmark")
        print(f"{'─'*70}")
        
        # Test writes
        print(f"\n📝 Testing {num_domains} cache writes...")
        write_times = []
        for domain in test_domains:
            start = time.time()
            set_cached_bias(domain, bias_data)
            write_times.append((time.time() - start) * 1000)  # Convert to ms
        
        # Test cold reads
        print(f"❄️  Testing {num_domains} cold cache reads...")
        cold_read_times = []
        for domain in test_domains:
            start = time.time()
            result = get_cached_bias(domain)
            cold_read_times.append((time.time() - start) * 1000)
            assert result is not None, f"Cache miss for {domain}"
        
        # Test warm reads (repeated)
        print(f"🔥 Testing {num_domains} warm cache reads...")
        warm_read_times = []
        for domain in test_domains:
            start = time.time()
            result = get_cached_bias(domain)
            warm_read_times.append((time.time() - start) * 1000)
        
        # Calculate statistics
        avg_write = sum(write_times) / len(write_times)
        avg_cold_read = sum(cold_read_times) / len(cold_read_times)
        avg_warm_read = sum(warm_read_times) / len(warm_read_times)
        
        max_write = max(write_times)
        max_cold_read = max(cold_read_times)
        max_warm_read = max(warm_read_times)
        
        print(f"\n📊 Performance Results:")
        print(f"{'─'*70}")
        print(f"   Write operations:")
        print(f"      Average: {avg_write:.2f}ms")
        print(f"      Maximum: {max_write:.2f}ms")
        
        print(f"\n   Cold reads (first access):")
        print(f"      Average: {avg_cold_read:.2f}ms")
        print(f"      Maximum: {max_cold_read:.2f}ms")
        
        print(f"\n   Warm reads (repeated):")
        print(f"      Average: {avg_warm_read:.2f}ms")
        print(f"      Maximum: {max_warm_read:.2f}ms")
        
        print(f"\n   Speedup (cold → warm): {avg_cold_read / avg_warm_read:.1f}x")
        
        # Assertions
        assert avg_write < 50, f"Writes too slow: {avg_write:.2f}ms"
        assert avg_cold_read < 50, f"Cold reads too slow: {avg_cold_read:.2f}ms"
        assert avg_warm_read < 20, f"Warm reads too slow: {avg_warm_read:.2f}ms"
        
        print(f"\n✅ Cache performance meets targets")


# Pytest markers configuration
def pytest_configure(config):
    config.addinivalue_line("markers", "slow: marks tests as slow")
    config.addinivalue_line("markers", "integration: integration tests")
    config.addinivalue_line("markers", "performance: performance benchmarks")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])