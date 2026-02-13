#!/usr/bin/env python3
from fastapi import FastAPI, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional, Union
import redis
import json
import hashlib
from datetime import datetime, timezone
import os
from dotenv import load_dotenv

load_dotenv()

# Redis setup
REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))
CACHE_TTL = int(os.getenv("CACHE_TTL", 604800))

try:
    redis_client = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)
    redis_client.ping()
    print("✓ Connected to Redis")
except Exception as e:
    print(f"⚠️  Redis unavailable: {e}")
    redis_client = None

# Models for V2 API
class BiasDetails(BaseModel):
    """Detailed bias metrics"""
    bias_label: str  # "Left", "Center", or "Right"
    bias_score: float
    domain_lean: float
    party_stance: float

class Article(BaseModel):
    url: str
    title: str
    domain: str
    published: str
    relevance_score: float
    confidence_score: float
    bias_magnitude: float
    final_score: float
    bias_details: BiasDetails  # Changed from Dict[str, float] to BiasDetails
    preview: str

class ViewpointSummary(BaseModel):
    summary: str
    reasoning: str

class QueryResponseV2(BaseModel):
    """New V2 response format with aggregate summaries"""
    query: str
    generated_at: str
    cached: bool = False
    cache_age_seconds: Optional[int] = None
    keywords: List[str] = Field(default_factory=list)
    stats: Dict[str, Any] = Field(default_factory=dict)
    viewpoint_summaries: Dict[str, ViewpointSummary] = Field(default_factory=dict)
    articles_by_viewpoint: Dict[str, List[Article]] = Field(default_factory=dict)

# FastAPI app
app = FastAPI(
    title="Political Prism API V2", 
    version="2.0.0",
    description="Aggregate summarization with 3 Gemini API calls"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def get_cache_key(query: str) -> str:
    return f"prism:v2:query:{hashlib.md5(query.lower().strip().encode()).hexdigest()}"

def get_from_cache(query: str):
    if not redis_client:
        return None
    try:
        data = redis_client.get(get_cache_key(query))
        if data:
            cached = json.loads(data)
            if "generated_at" in cached:
                gen_time = datetime.fromisoformat(cached["generated_at"].replace("Z", "+00:00"))
                cached["cache_age_seconds"] = int((datetime.now(timezone.utc) - gen_time).total_seconds())
            return cached
    except Exception as e:
        print(f"Cache read error: {e}")
    return None

def save_to_cache(query: str, data: Dict):
    if redis_client:
        try:
            redis_client.setex(get_cache_key(query), CACHE_TTL, json.dumps(data))
            redis_client.incr("prism:stats:writes")
        except Exception as e:
            print(f"Cache write error: {e}")

@app.get("/")
async def root():
    return {
        "status": "online", 
        "version": "2.0.0",
        "redis": redis_client is not None,
        "pipeline": "integrated_news_pipeline.py"
    }

@app.get("/api/query", response_model=QueryResponseV2)
async def analyze_query(
    q: str = Query(..., min_length=2, description="News topic to search"),
    force_refresh: bool = Query(False, description="Bypass cache and force new analysis"),
    num_articles: int = Query(15, ge=5, le=50, description="Number of articles to analyze")
):
    """
    Analyze a news query with aggregate viewpoint summarization.
    
    Returns:
    - Aggregate summaries for Left/Center/Right viewpoints (3 Gemini calls)
    - AI reasoning for each summary
    - Ranked articles per viewpoint
    - Comprehensive scoring metrics
    """
    # Check cache first
    if not force_refresh:
        cached = get_from_cache(q)
        if cached:
            redis_client and redis_client.incr("prism:stats:hits")
            cached["cached"] = True
            return QueryResponseV2(**cached)
    
    redis_client and redis_client.incr("prism:stats:misses")
    
    # Import and run V2 pipeline
    try:
        from integrated_news_pipeline import run_pipeline
        import asyncio
        
        # Run the pipeline
        print(f"Starting pipeline for query: {q}")
        result = await run_pipeline(q, num_articles=num_articles)
        print(f"Pipeline completed. Got {len(result.get('viewpoint_summaries', {}))} viewpoint summaries")
        
        # Convert viewpoint summaries to Pydantic models
        viewpoint_summaries = {}
        for viewpoint, summary_data in result.get("viewpoint_summaries", {}).items():
            if summary_data is None:
                print(f"Warning: {viewpoint} summary is None, skipping")
                continue
            try:
                viewpoint_summaries[viewpoint] = ViewpointSummary(**summary_data)
            except Exception as e:
                print(f"Error validating summary for {viewpoint}: {e}")
                print(f"Summary data: {summary_data}")
                # Use fallback summary
                viewpoint_summaries[viewpoint] = ViewpointSummary(
                    summary="(Summary validation failed)",
                    reasoning=f"Error: {str(e)}"
                )
        
        # Convert articles to Pydantic models
        articles_by_viewpoint = {}
        for viewpoint, articles in result.get("articles_by_viewpoint", {}).items():
            if not articles:
                print(f"Warning: {viewpoint} has no articles, skipping")
                continue
            try:
                articles_by_viewpoint[viewpoint] = [Article(**art) for art in articles]
            except Exception as e:
                print(f"Error validating articles for {viewpoint}: {e}")
                if articles:
                    print(f"First article keys: {articles[0].keys()}")
                    print(f"First article: {articles[0]}")
                # Skip this viewpoint rather than crashing
                print(f"Skipping {viewpoint} articles due to validation error")
                continue
        
        # Build response
        response_data = {
            "query": q,
            "generated_at": result["generated_at"],
            "cached": False,
            "keywords": result.get("keywords", []),
            "stats": result.get("stats", {}),
            "viewpoint_summaries": {
                vp: vs.model_dump() for vp, vs in viewpoint_summaries.items()
            },
            "articles_by_viewpoint": {
                vp: [art.model_dump() for art in articles]
                for vp, articles in articles_by_viewpoint.items()
            }
        }
        
        # Cache the result
        save_to_cache(q, response_data)
        
        return QueryResponseV2(**response_data)
        
    except ImportError as e:
        import traceback
        error_detail = f"integrated_news_pipeline.py not found. Make sure it's in the same directory. Error: {str(e)}\nTraceback: {traceback.format_exc()}"
        print(error_detail)
        raise HTTPException(status_code=500, detail=error_detail)
    except Exception as e:
        import traceback
        error_detail = f"Pipeline error: {str(e)}\nType: {type(e).__name__}\nTraceback: {traceback.format_exc()}"
        print(error_detail)
        raise HTTPException(status_code=500, detail=error_detail)

@app.get("/api/cache/stats")
async def cache_stats():
    """Get cache hit/miss statistics"""
    if not redis_client:
        return {"error": "Redis unavailable"}
    
    try:
        hits = int(redis_client.get("prism:stats:hits") or 0)
        misses = int(redis_client.get("prism:stats:misses") or 0)
        writes = int(redis_client.get("prism:stats:writes") or 0)
        total = hits + misses
        
        # Count cached queries
        cached_queries = len(redis_client.keys("prism:v2:query:*"))
        
        return {
            "cache_hits": hits,
            "cache_misses": misses,
            "cache_writes": writes,
            "cached_queries": cached_queries,
            "hit_rate": round(hits / total * 100, 2) if total > 0 else 0,
            "total_requests": total
        }
    except Exception as e:
        return {"error": str(e)}

@app.delete("/api/cache/clear")
async def clear_cache():
    """Clear all cached queries"""
    if not redis_client:
        return {"error": "Redis unavailable"}
    
    try:
        keys = redis_client.keys("prism:v2:query:*")
        if keys:
            redis_client.delete(*keys)
        return {"cleared": len(keys), "status": "success"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/health")
async def health_check():
    """Health check endpoint for monitoring"""
    return {
        "status": "healthy",
        "redis": redis_client is not None,
        "redis_ping": redis_client.ping() if redis_client else False,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }

if __name__ == "__main__":
    import uvicorn
    print("\n" + "="*60)
    print("🚀 Political Prism API V2")
    print("="*60)
    print("📡 Server: http://localhost:8001")
    print("📚 Docs:   http://localhost:8001/docs")
    print("💾 Redis:  " + ("Connected" if redis_client else "Unavailable"))
    print("🔧 Pipeline: integrated_news_pipeline.py")
    print("="*60 + "\n")
    
    uvicorn.run(app, host="0.0.0.0", port=8001)