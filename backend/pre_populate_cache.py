#!/usr/bin/env python3
"""
prepopulate_cache.py

Prepopulates Redis cache with analysis for all trending topics.
This prevents users from waiting for the first analysis of popular topics.

Usage:
    python prepopulate_cache.py
    python prepopulate_cache.py --topics "Immigration Policy" "Climate Change"
"""

import asyncio
import argparse
from datetime import datetime
from integrated_news_pipeline import run_pipeline
import redis
import json
import hashlib
import os
from dotenv import load_dotenv

load_dotenv()

# Trending topics from frontend
DEFAULT_TRENDING_TOPICS = [
    "Immigration Policy",
    "Climate Change",
    "Healthcare Reform",
    "Economy & Jobs",
    "Gun Control",
    "Education Policy",
    "Foreign Policy",
    "Criminal Justice"
]

# Redis setup
REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))
CACHE_TTL = int(os.getenv("CACHE_TTL", 604800))  # 7 days

try:
    redis_client = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)
    redis_client.ping()
    print("✅ Connected to Redis\n")
except Exception as e:
    print(f"❌ Redis unavailable: {e}")
    print("Cannot prepopulate cache without Redis.")
    exit(1)

def get_cache_key(query: str) -> str:
    """Generate cache key matching the API format"""
    return f"prism:v2:query:{hashlib.md5(query.lower().strip().encode()).hexdigest()}"

def is_cached(query: str) -> bool:
    """Check if query is already cached"""
    try:
        return redis_client.exists(get_cache_key(query)) > 0
    except:
        return False

def save_to_cache(query: str, data: dict):
    """Save query results to Redis cache"""
    try:
        redis_client.setex(get_cache_key(query), CACHE_TTL, json.dumps(data))
        print(f"  ✅ Cached for {CACHE_TTL // 86400} days")
    except Exception as e:
        print(f"  ❌ Cache write error: {e}")

async def prepopulate_topic(topic: str, num_articles: int = 15, force_refresh: bool = False):
    """Run pipeline and cache results for a single topic"""
    print(f"\n{'='*80}")
    print(f"📊 Processing: {topic}")
    print(f"{'='*80}")
    
    # Check if already cached
    if not force_refresh and is_cached(topic):
        print(f"⚡ Already cached, skipping...")
        return {"status": "skipped", "topic": topic, "reason": "already_cached"}
    
    try:
        # Run the pipeline
        start_time = datetime.now()
        result = await run_pipeline(topic, num_articles=num_articles)
        duration = (datetime.now() - start_time).total_seconds()
        
        # Prepare cache data (match API response format)
        cache_data = {
            "query": topic,
            "generated_at": result["generated_at"],
            "cached": False,
            "keywords": result.get("keywords", []),
            "stats": result.get("stats", {}),
            "viewpoint_summaries": result.get("viewpoint_summaries", {}),
            "articles_by_viewpoint": result.get("articles_by_viewpoint", {})
        }
        
        # Save to cache
        save_to_cache(topic, cache_data)
        
        print(f"\n✅ Completed in {duration:.1f}s")
        print(f"   Left: {len(result['articles_by_viewpoint'].get('Left', []))} articles")
        print(f"   Center: {len(result['articles_by_viewpoint'].get('Center', []))} articles")
        print(f"   Right: {len(result['articles_by_viewpoint'].get('Right', []))} articles")
        
        return {
            "status": "success",
            "topic": topic,
            "duration_seconds": duration,
            "api_calls": result.get("api_usage", {}).get("total_calls", 0)
        }
        
    except Exception as e:
        print(f"\n❌ Failed: {str(e)}")
        return {"status": "failed", "topic": topic, "error": str(e)}

async def prepopulate_all(topics: list, num_articles: int = 15, 
                          force_refresh: bool = False, delay: int = 5):
    """Prepopulate cache for all topics with delay between requests"""
    print(f"\n{'='*80}")
    print(f"🚀 PREPOPULATING CACHE")
    print(f"{'='*80}")
    print(f"Topics: {len(topics)}")
    print(f"Articles per topic: {num_articles}")
    print(f"Force refresh: {force_refresh}")
    print(f"Delay between topics: {delay}s")
    print(f"{'='*80}\n")
    
    results = []
    total_api_calls = 0
    start_time = datetime.now()
    
    for i, topic in enumerate(topics, 1):
        print(f"\n[{i}/{len(topics)}] Processing: {topic}")
        
        result = await prepopulate_topic(topic, num_articles, force_refresh)
        results.append(result)
        
        if result["status"] == "success":
            total_api_calls += result.get("api_calls", 0)
        
        # Add delay between topics to avoid rate limits (except for last topic)
        if i < len(topics):
            print(f"\n⏳ Waiting {delay}s before next topic...")
            await asyncio.sleep(delay)
    
    # Print summary
    total_duration = (datetime.now() - start_time).total_seconds()
    successful = sum(1 for r in results if r["status"] == "success")
    skipped = sum(1 for r in results if r["status"] == "skipped")
    failed = sum(1 for r in results if r["status"] == "failed")
    
    print(f"\n{'='*80}")
    print(f"✅ PREPOPULATION COMPLETE")
    print(f"{'='*80}")
    print(f"Total time: {total_duration / 60:.1f} minutes")
    print(f"Successful: {successful}/{len(topics)}")
    print(f"Skipped (already cached): {skipped}/{len(topics)}")
    print(f"Failed: {failed}/{len(topics)}")
    print(f"Total API calls: {total_api_calls}")
    print(f"Average per topic: {total_api_calls / max(successful, 1):.1f} calls")
    print(f"{'='*80}\n")
    
    # Show failed topics
    if failed > 0:
        print("Failed topics:")
        for r in results:
            if r["status"] == "failed":
                print(f"  ❌ {r['topic']}: {r.get('error', 'Unknown error')}")
        print()
    
    return results

def main():
    parser = argparse.ArgumentParser(
        description="Prepopulate cache with trending topics",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--topics",
        nargs="+",
        default=DEFAULT_TRENDING_TOPICS,
        help="Topics to prepopulate (default: all trending topics)"
    )
    parser.add_argument(
        "--num",
        type=int,
        default=15,
        help="Number of articles per topic (default: 15)"
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force refresh even if already cached"
    )
    parser.add_argument(
        "--delay",
        type=int,
        default=5,
        help="Delay in seconds between topics (default: 5)"
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Only check which topics are cached without running pipeline"
    )
    
    args = parser.parse_args()
    
    # Check mode
    if args.check:
        print(f"\n{'='*80}")
        print("📊 CACHE STATUS")
        print(f"{'='*80}\n")
        for topic in args.topics:
            cached = is_cached(topic)
            status = "✅ Cached" if cached else "❌ Not cached"
            print(f"{status:15} {topic}")
        print()
        return
    
    # Run prepopulation
    asyncio.run(prepopulate_all(
        args.topics,
        num_articles=args.num,
        force_refresh=args.force,
        delay=args.delay
    ))

if __name__ == "__main__":
    main()