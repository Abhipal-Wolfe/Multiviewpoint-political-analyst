"""
API and End-to-End Tests for News Pipeline
Tests FastAPI endpoints and complete user journeys
"""

import pytest
import time
import sys
import os
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture
def client():
    """Create test client for FastAPI"""
    try:
        from api import app  
        return TestClient(app)
    except ImportError:
        pytest.skip("integrated_news_pipeline not available")


class TestAPIEndpoints:
    """Test suite for FastAPI REST endpoints"""
    
    def test_root_endpoint(self, client):
        """Test root endpoint returns status"""
        response = client.get("/")
        
        assert response.status_code == 200
        data = response.json()
        
        assert "status" in data
        assert "version" in data
        assert data["status"] == "online"
        
        print(f"✅ Root endpoint: {data}")
    
    def test_health_check(self, client):
        """Test health check endpoint"""
        response = client.get("/health")
        
        assert response.status_code == 200
        data = response.json()
        
        assert "status" in data
        assert data["status"] == "healthy"
        assert "timestamp" in data
        
        print(f"✅ Health check: {data['status']}")
    
    def test_cache_stats_endpoint(self, client):
        """Test cache statistics endpoint"""
        response = client.get("/api/cache/stats")
        
        # Should work even if Redis unavailable (returns error dict)
        assert response.status_code == 200
        data = response.json()
        
        # Either has stats or error message
        if "error" not in data:
            required_fields = ["cache_hits", "cache_misses", "cached_queries", "hit_rate"]
            for field in required_fields:
                assert field in data, f"Missing field: {field}"
            
            # Validate data types
            assert isinstance(data["cache_hits"], int)
            assert isinstance(data["cache_misses"], int)
            assert 0 <= data["hit_rate"] <= 100
            
            print(f"\n📊 Cache Stats:")
            print(f"   Hits: {data['cache_hits']}")
            print(f"   Misses: {data['cache_misses']}")
            print(f"   Hit rate: {data['hit_rate']}%")
        else:
            print(f"⚠️  Cache unavailable: {data['error']}")
        
        print("✅ Cache stats endpoint working")


class TestAPIValidation:
    """Test API input validation and error handling"""
    
    def test_missing_query_parameter(self, client):
        """Test API rejects missing query parameter"""
        response = client.get("/api/query")
        
        assert response.status_code == 422, "Should return validation error"
        
        print("✅ Validation: Missing query parameter rejected")
    
    def test_empty_query(self, client):
        """Test API rejects empty query"""
        response = client.get("/api/query?q=")
        
        assert response.status_code == 422, "Should reject empty query"
        
        print("✅ Validation: Empty query rejected")
    
    def test_invalid_num_articles(self, client):
        """Test API rejects out-of-range num_articles"""
        
        # Too low
        response = client.get("/api/query?q=test&num_articles=1")
        assert response.status_code == 422, "Should reject num_articles < 5"
        
        # Too high
        response = client.get("/api/query?q=test&num_articles=1000")
        assert response.status_code == 422, "Should reject num_articles > 50"
        
        print("✅ Validation: Invalid num_articles rejected")
    
    def test_valid_query_structure(self, client):
        """Test valid query returns proper structure"""
        
        # This will take a while, so we use a small num_articles
        # Skip if no API key available
        if not os.environ.get("GROQ_API_KEY"):
            pytest.skip("GROQ_API_KEY not set")
        
        response = client.get("/api/query?q=test&num_articles=5")
        
        # Should either succeed or timeout gracefully
        assert response.status_code in [200, 504], "Should succeed or timeout gracefully"
        
        if response.status_code == 200:
            data = response.json()
            
            # Validate response structure
            required_fields = ["query", "viewpoint_summaries", "articles_by_viewpoint", "stats"]
            for field in required_fields:
                assert field in data, f"Missing field: {field}"
            
            print("✅ Valid query returns proper structure")
        else:
            print("⚠️  Query timed out (acceptable for test)")


class TestAPIPerformance:
    """Performance tests for API endpoints"""
    
    def test_cached_response_performance(self, client):
        """Test cached responses are fast"""
        
        if not os.environ.get("GROQ_API_KEY"):
            pytest.skip("GROQ_API_KEY not set")
        
        query = "healthcare"
        
        # First request (may be uncached)
        print("\n📡 Making first request (may be slow)...")
        response1 = client.get(f"/api/query?q={query}&num_articles=5")
        
        if response1.status_code != 200:
            pytest.skip("First request failed, skipping cache test")
        
        # Second request (should be cached)
        print("📡 Making second request (should be cached)...")
        start = time.time()
        response2 = client.get(f"/api/query?q={query}")
        cached_time = time.time() - start
        
        assert response2.status_code == 200
        data = response2.json()
        
        # Should be marked as cached
        is_cached = data.get("cached", False)
        
        print(f"\n📊 Cache Performance:")
        print(f"   Cached: {is_cached}")
        print(f"   Response time: {cached_time:.3f}s")
        
        if is_cached:
            assert cached_time < 2.0, f"Cached response too slow: {cached_time:.3f}s"
            print("✅ Cached response is fast")
        else:
            print("⚠️  Response not cached (acceptable if Redis unavailable)")
    
    def test_health_endpoint_performance(self, client):
        """Test health endpoint is fast"""
        
        times = []
        for _ in range(10):
            start = time.time()
            response = client.get("/health")
            times.append((time.time() - start) * 1000)
            assert response.status_code == 200
        
        avg_time = sum(times) / len(times)
        max_time = max(times)
        
        print(f"\n⚡ Health Endpoint Performance:")
        print(f"   Average: {avg_time:.2f}ms")
        print(f"   Maximum: {max_time:.2f}ms")
        
        assert avg_time < 100, f"Health check too slow: {avg_time:.2f}ms"
        print("✅ Health endpoint is fast")


class TestEndToEnd:
    """End-to-end user journey tests"""
    
    @pytest.mark.e2e
    @pytest.mark.slow
    def test_complete_user_journey(self, client):
        """
        Test complete user journey:
        1. Search for topic
        2. Verify results
        3. Check caching
        4. Verify consistency
        """
        
        if not os.environ.get("GROQ_API_KEY"):
            pytest.skip("GROQ_API_KEY not set")
        
        query = "immigration"
        
        print(f"\n{'='*70}")
        print(f"E2E TEST: Complete User Journey")
        print(f"{'='*70}")
        print(f"Query: '{query}'\n")
        
        # Step 1: Initial search
        print("[Step 1] User searches (uncached)...")
        start = time.time()
        response1 = client.get(f"/api/query?q={query}&num_articles=8")
        time1 = time.time() - start
        
        assert response1.status_code == 200, "Initial search should succeed"
        data1 = response1.json()
        
        print(f"   ✅ Completed in {time1:.2f}s")
        print(f"   📊 Found {data1['stats']['analyzed_count']} articles")
        
        # Step 2: Verify data quality
        print("\n[Step 2] Verifying response quality...")
        
        assert "query" in data1
        assert "viewpoint_summaries" in data1
        assert "articles_by_viewpoint" in data1
        assert "stats" in data1
        
        summaries = data1.get("viewpoint_summaries", {})
        articles = data1.get("articles_by_viewpoint", {})
        
        print(f"   ✅ Found {len(summaries)} viewpoint summaries")
        print(f"   ✅ Found {len(articles)} article groups")
        
        # Verify summary quality
        for viewpoint, summary_data in summaries.items():
            summary_len = len(summary_data.get("summary", ""))
            reasoning_len = len(summary_data.get("reasoning", ""))
            
            assert summary_len > 50, f"{viewpoint} summary too short"
            assert reasoning_len > 20, f"{viewpoint} reasoning too short"
            
            print(f"   ✅ {viewpoint}: {summary_len} char summary")
        
        # Step 3: Test caching
        print("\n[Step 3] Testing cache (repeat search)...")
        start = time.time()
        response2 = client.get(f"/api/query?q={query}")
        time2 = time.time() - start
        
        assert response2.status_code == 200
        data2 = response2.json()
        
        is_cached = data2.get("cached", False)
        speedup = time1 / time2 if time2 > 0 else 1
        
        print(f"   ✅ Completed in {time2:.3f}s")
        print(f"   {'✅' if is_cached else '⚠️ '} Cached: {is_cached}")
        print(f"   🚀 Speedup: {speedup:.1f}x")
        
        # Step 4: Verify consistency
        print("\n[Step 4] Verifying data consistency...")
        
        assert data1["query"] == data2["query"], "Query should match"
        assert len(data1["viewpoint_summaries"]) == len(data2["viewpoint_summaries"]), \
            "Should have same number of summaries"
        
        print("   ✅ Cached data matches original")
        
        # Step 5: Check stats
        print("\n[Step 5] Checking cache statistics...")
        stats_response = client.get("/api/cache/stats")
        
        if stats_response.status_code == 200:
            stats = stats_response.json()
            if "error" not in stats:
                print(f"   📊 Cache hits: {stats.get('cache_hits', 'N/A')}")
                print(f"   📊 Hit rate: {stats.get('hit_rate', 'N/A')}%")
        
        print(f"\n{'='*70}")
        print(f"✅ E2E TEST PASSED")
        print(f"{'='*70}\n")


class TestLoadSimulation:
    """Simulate realistic load patterns"""
    
    @pytest.mark.load
    @pytest.mark.slow
    def test_sequential_different_queries(self, client):
        """Test API with multiple different queries in sequence"""
        
        if not os.environ.get("GROQ_API_KEY"):
            pytest.skip("GROQ_API_KEY not set")
        
        queries = [
            "climate change",
            "healthcare",
            "economy"
        ]
        
        print(f"\n{'='*70}")
        print(f"LOAD TEST: Sequential Queries")
        print(f"{'='*70}\n")
        
        results = []
        for i, query in enumerate(queries, 1):
            print(f"[Query {i}/{len(queries)}] Testing '{query}'...")
            
            start = time.time()
            response = client.get(f"/api/query?q={query}&num_articles=5")
            elapsed = time.time() - start
            
            success = response.status_code == 200
            results.append({
                "query": query,
                "success": success,
                "time": elapsed
            })
            
            if success:
                data = response.json()
                article_count = data['stats'].get('analyzed_count', 0)
                print(f"   ✅ Success in {elapsed:.2f}s ({article_count} articles)")
            else:
                print(f"   ❌ Failed with status {response.status_code}")
        
        # Analyze results
        successful = sum(1 for r in results if r["success"])
        success_rate = (successful / len(queries)) * 100
        
        times = [r["time"] for r in results if r["success"]]
        avg_time = sum(times) / len(times) if times else 0
        
        print(f"\n📊 Load Test Results:")
        print(f"   Success rate: {success_rate:.1f}% ({successful}/{len(queries)})")
        print(f"   Avg response time: {avg_time:.2f}s")
        
        # We allow some failures under load
        assert success_rate >= 60, f"Too many failures: {success_rate:.1f}%"
        
        print(f"\n✅ Load test passed")


# Pytest configuration
def pytest_configure(config):
    config.addinivalue_line("markers", "e2e: end-to-end tests")
    config.addinivalue_line("markers", "load: load and stress tests")
    config.addinivalue_line("markers", "slow: slow tests")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])