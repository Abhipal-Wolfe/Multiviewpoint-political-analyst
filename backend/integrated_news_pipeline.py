#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
enhanced_news_pipeline.py

ENHANCED PIPELINE - Cast a Wide Net:
1. Scrapes from MANY sources (RSS feeds + NewsAPI + Google News)
2. Uses AI (Groq) to automatically detect source bias (no manual DOMAIN_LEAN table)
3. Dynamically extracts political entities and keywords from articles
4. Scalable to handle 100+ articles efficiently
5. Generates aggregate summaries per viewpoint
6. ✅ FIX 1: Dynamic token allocation for Groq API (fits all articles fairly)
7. ✅ FIX 2: Redis cache for persistent domain bias storage

Usage:
    python enhanced_news_pipeline.py --query "immigration policy" --num 30
    
Requirements:
    pip install newsapi-python gnews redis
"""

import argparse
import asyncio
import json
import re
import time
import os
from collections import defaultdict
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from urllib.parse import urlparse

# RSS & Web scraping
import feedparser
import httpx
import trafilatura
from bs4 import BeautifulSoup
import tldextract

# NLP
import nltk
from nltk.tokenize import sent_tokenize
from nltk.sentiment import SentimentIntensityAnalyzer
import spacy

# Embeddings & ML
import numpy as np
from sentence_transformers import SentenceTransformer, util
from keybert import KeyBERT
import yake

# AI - Groq
from groq import Groq
from dotenv import load_dotenv

# ✅ NEW: Redis for persistent caching
import redis

# ========================
# Setup & Configuration
# ========================

def ensure_nltk_data():
    """Download required NLTK data packages"""
    required_packages = [
        ('tokenizers/punkt', 'punkt'),
        ('tokenizers/punkt_tab', 'punkt_tab'),
        ('sentiment/vader_lexicon', 'vader_lexicon')
    ]
    
    for resource_path, package_name in required_packages:
        try:
            nltk.data.find(resource_path)
        except LookupError:
            print(f"Downloading NLTK package: {package_name}...")
            nltk.download(package_name, quiet=True)

ensure_nltk_data()

# Load spaCy for entity extraction
try:
    nlp = spacy.load("en_core_web_sm")
except:
    print("Downloading spaCy model...")
    os.system("python -m spacy download en_core_web_sm")
    nlp = spacy.load("en_core_web_sm")

load_dotenv()

# ✅ FIX: Disable tokenizers parallelism warning
os.environ["TOKENIZERS_PARALLELISM"] = "false"

# Initialize clients
groq_client = Groq(api_key=os.environ.get("GROQ_API_KEY"))
embedder = SentenceTransformer("all-MiniLM-L6-v2")
vader = SentimentIntensityAnalyzer()

# ✅ NEW: Initialize Redis client with fallback
try:
    redis_client = redis.Redis(
        host=os.environ.get("REDIS_HOST", "localhost"),
        port=int(os.environ.get("REDIS_PORT", 6379)),
        db=0,
        decode_responses=True,
        socket_connect_timeout=2
    )
    # Test connection
    redis_client.ping()
    REDIS_AVAILABLE = True
    print("✅ Redis connected for persistent caching")
except Exception as e:
    redis_client = None
    REDIS_AVAILABLE = False
    print(f"⚠️  Redis unavailable, using memory cache only: {e}")

# ✅ NEW: Token budget management for Groq API
GROQ_INPUT_TOKEN_LIMIT = 32768  # Free tier limit
CHARS_PER_TOKEN = 4  # Conservative estimate (1 token ≈ 4 chars)
GROQ_SUMMARY_TOKENS = 2000  # Reserve for output
GROQ_PROMPT_OVERHEAD = 500  # Reserve for prompt template

def calculate_max_chars_for_articles(num_articles: int) -> int:
    """
    ✅ FIX 1: Calculate how many chars we can send per article to stay within token limits
    """
    available_tokens = GROQ_INPUT_TOKEN_LIMIT - GROQ_SUMMARY_TOKENS - GROQ_PROMPT_OVERHEAD
    available_chars = available_tokens * CHARS_PER_TOKEN
    
    # Reserve chars for prompt structure (article headers, instructions)
    prompt_structure_chars = 2000 + (num_articles * 100)  # 100 chars per article header
    
    article_budget_chars = available_chars - prompt_structure_chars
    chars_per_article = max(500, article_budget_chars // num_articles)  # Min 500 chars per article
    
    # ✅ Cap at 15K chars per article (most articles are 3-10K anyway)
    chars_per_article = min(chars_per_article, 15000)
    
    return int(chars_per_article)

# ========================
# EXPANDED RSS FEEDS
# ========================

FEEDS = [
    # Left-leaning
    "https://rss.cnn.com/rss/cnn_allpolitics.rss",
    "https://rss.nytimes.com/services/xml/rss/nyt/Politics.xml",
    "https://feeds.washingtonpost.com/rss/politics",
    "https://feeds.npr.org/1014/rss.xml",
    "https://www.theguardian.com/us-news/us-politics/rss",
    "https://feeds.nbcnews.com/nbcnews/public/politics",
    "https://www.cbsnews.com/latest/rss/politics",
    "https://www.msnbc.com/feeds/latest",
    "https://www.huffpost.com/section/politics/feed",
    "https://www.salon.com/feed/",
    "https://www.motherjones.com/feed/",
    "https://www.thenation.com/feed/",
    "https://www.vox.com/rss/index.xml",
    "https://www.slate.com/feeds/all.rss",
    
    # Center
    "https://feeds.reuters.com/Reuters/USpoliticsNews",
    "https://www.politico.com/rss/politics-news.xml",
    "https://thehill.com/homenews/feed/",
    "https://feeds.bbci.co.uk/news/world/us_and_canada/rss.xml",
    "https://rss.app/feeds/_0vYc8PvYQeSPuL8T.xml",
    "https://apnews.com/hub/politics/feed",
    "https://www.csmonitor.com/layout/set/rss/USA/Politics",
    "https://www.realclearpolitics.com/index.xml",
    
    # Right-leaning
    "https://feeds.foxnews.com/foxnews/politics",
    "https://www.newsmax.com/rss/Politics/2/",
    "https://www.dailywire.com/feeds/rss.xml",
    "https://thefederalist.com/feed/",
    "https://www.breitbart.com/feed/",
    "https://www.nationalreview.com/feed/",
    "https://www.theblaze.com/feeds/feed.rss",
    "https://townhall.com/feeds/latest",
    "https://www.washingtonexaminer.com/feed",
    "https://pjmedia.com/news-and-politics/feed",
    "https://hotair.com/feed",
    "https://www.redstate.com/feed",
    
    # International
    "https://www.aljazeera.com/xml/rss/all.xml",
    "https://feeds.skynews.com/feeds/rss/us.xml",
    "https://www.dw.com/en/rss",
]

MAX_PER_FEED = 20
TIMEOUT_SECS = 20
STOPWORDS = set("a an the of to in on for with and or as about from at by".split())

# ✅ NEW: Redis cache settings
REDIS_BIAS_CACHE_TTL = 2592000  # 30 days in seconds
REDIS_KEY_PREFIX = "news_bias:"

# ========================
# UTILITY FUNCTIONS
# ========================

def clean_text(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip()

def domain_of(url: str) -> str:
    ext = tldextract.extract(url)
    if ext.suffix:
        base = f"{ext.domain}.{ext.suffix}"
        if ext.subdomain in ("abcnews",):
            return f"{ext.subdomain}.{base}"
        return base
    return urlparse(url).netloc.lower()

async def fetch_url(session: httpx.AsyncClient, url: str) -> Optional[str]:
    try:
        r = await session.get(url, timeout=TIMEOUT_SECS, follow_redirects=True)
        r.raise_for_status()
        return r.text
    except Exception:
        return None

async def fetch_feeds(feed_urls: List[str]) -> List[Dict[str, Any]]:
    """Fetch from all RSS feeds in parallel"""
    results = []
    async with httpx.AsyncClient(headers={"User-Agent": "NewsAnalyzer/2.0"}) as client:
        htmls = await asyncio.gather(*[fetch_url(client, u) for u in feed_urls])
    
    for feed_url, xml in zip(feed_urls, htmls):
        if not xml:
            continue
        parsed = feedparser.parse(xml)
        for e in parsed.entries[:MAX_PER_FEED]:
            results.append({
                "feed": feed_url,
                "title": clean_text(getattr(e, "title", "")),
                "url": clean_text(getattr(e, "link", "")),
                "published": getattr(e, "published", getattr(e, "updated", "")),
                "summary": clean_text(getattr(e, "summary", "")),
            })
    return results

def expand_keywords(query: str, max_terms: int = 40) -> List[str]:
    """Generate query expansion keywords using KeyBERT + YAKE"""
    terms = []
    
    try:
        kb = KeyBERT(model="sentence-transformers/all-MiniLM-L6-v2")
        kb_terms = kb.extract_keywords(
            query, keyphrase_ngram_range=(1, 3), stop_words="english",
            top_n=max_terms, use_mmr=True, diversity=0.6
        )
        terms.extend([t for t, _ in kb_terms])
    except Exception:
        pass
    
    try:
        kw_extractor = yake.KeywordExtractor(lan="en", n=3, top=max_terms)
        yake_terms = [k for k, _ in kw_extractor.extract_keywords(query)]
        terms.extend(yake_terms)
    except Exception:
        pass
    
    # Normalize and deduplicate
    out = []
    seen = set()
    for t in terms:
        t = str(t).lower().strip()
        if t and t not in STOPWORDS and t not in seen:
            seen.add(t)
            out.append(t)
    return out[:max_terms]

def keyword_hits(text: str, keywords: List[str]) -> int:
    t = text.lower()
    return sum(1 for kw in keywords if re.search(rf"\b{re.escape(kw)}\b", t))

def initial_rank_articles(query: str, raw_items: List[Dict[str, Any]], 
                         keywords: List[str], limit: int) -> List[Dict[str, Any]]:
    """Rank articles by semantic similarity + keyword coverage"""
    qv = embedder.encode([query], normalize_embeddings=True)[0]
    
    scored = []
    seen = set()
    
    for it in raw_items:
        url = it["url"]
        if not url or url in seen:
            continue
        seen.add(url)
        
        title = it["title"] or "(no title)"
        text = f"{title}. {it['summary']}"
        
        kw_hits = keyword_hits(text, keywords)
        tv = embedder.encode([text], normalize_embeddings=True)[0]
        sim = float(util.cos_sim(qv, tv).item())
        
        if sim < 0.15 and kw_hits == 0:
            continue
        
        scored.append({
            **it,
            "relevance_score": 0.7 * sim + 0.3 * min(1.0, kw_hits / 3.0),
        })
    
    scored.sort(key=lambda x: x["relevance_score"], reverse=True)
    return scored[:limit]

# ========================
# POLITICAL ENTITY EXTRACTION
# ========================

def extract_political_entities(article_text: str) -> Dict[str, set]:
    """Use spaCy NER to extract political entities from article"""
    doc = nlp(article_text[:10000])
    
    dem_keywords = set()
    gop_keywords = set()
    all_entities = set()
    
    dem_signals = ["democrat", "democratic", "biden", "harris", "kamala", "progressive", "liberal"]
    gop_signals = ["republican", "trump", "gop", "conservative", "desantis", "mccarthy"]
    
    for ent in doc.ents:
        if ent.label_ in ["PERSON", "ORG", "GPE"]:
            all_entities.add(ent.text.lower())
            
            context = article_text[max(0, ent.start_char-100):min(len(article_text), ent.end_char+100)].lower()
            
            if any(sig in context for sig in dem_signals):
                dem_keywords.add(ent.text.lower())
            elif any(sig in context for sig in gop_signals):
                gop_keywords.add(ent.text.lower())
    
    return {
        "dem_entities": dem_keywords,
        "gop_entities": gop_keywords,
        "all_entities": all_entities
    }

# ========================
# AI-POWERED BIAS DETECTION WITH REDIS CACHE
# ========================

def get_cached_bias(domain: str) -> Optional[Dict[str, Any]]:
    """
    ✅ FIX 2: Try to get bias from Redis cache first
    """
    if not REDIS_AVAILABLE:
        return None
    
    try:
        cache_key = f"{REDIS_KEY_PREFIX}{domain}"
        cached_data = redis_client.get(cache_key)
        if cached_data:
            return json.loads(cached_data)
    except Exception as e:
        print(f"  ⚠️  Redis read error for {domain}: {e}")
    
    return None

def set_cached_bias(domain: str, bias_data: Dict[str, Any]) -> None:
    """
    ✅ FIX 2: Store bias in Redis cache with 30-day TTL
    """
    if not REDIS_AVAILABLE:
        return
    
    try:
        cache_key = f"{REDIS_KEY_PREFIX}{domain}"
        redis_client.setex(
            cache_key,
            REDIS_BIAS_CACHE_TTL,
            json.dumps(bias_data)
        )
    except Exception as e:
        print(f"  ⚠️  Redis write error for {domain}: {e}")

def detect_source_bias_with_ai(domain: str, article_text: str) -> Dict[str, Any]:
    """
    ✅ UPDATED: Use Redis cache first, then AI detection
    """
    # Check Redis cache first
    cached = get_cached_bias(domain)
    if cached:
        print(f"    💾 Cache hit for {domain}")
        return cached
    
    print(f"    🤖 AI analyzing {domain}...")
    
    sample = article_text[:2000]
    
    prompt = f"""Analyze the political bias of this news source: {domain}

Article sample:
{sample}

Based on the writing style, word choice, framing, and tone, classify this source's political bias.

Respond in this EXACT format:
BIAS: [Left/Center/Right]
SCORE: [number from -1.0 to +1.0, where -1.0 is far left, 0 is center, +1.0 is far right]
CONFIDENCE: [Low/Medium/High]
REASONING: [One sentence explaining why]

Example responses:
BIAS: Left
SCORE: -0.6
CONFIDENCE: High
REASONING: Uses progressive framing and emphasizes Democratic policy positions.

BIAS: Center
SCORE: 0.1
CONFIDENCE: Medium
REASONING: Balanced reporting with slight conservative lean on economic issues.

Now analyze the provided article:"""
    
    try:
        response = groq_client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2,
            max_tokens=200,
        )
        
        text = response.choices[0].message.content
        
        bias_match = re.search(r"BIAS:\s*(Left|Center|Right)", text, re.IGNORECASE)
        score_match = re.search(r"SCORE:\s*(-?\d+\.?\d*)", text)
        confidence_match = re.search(r"CONFIDENCE:\s*(Low|Medium|High)", text, re.IGNORECASE)
        reasoning_match = re.search(r"REASONING:\s*(.+)", text)
        
        if bias_match and score_match:
            result = {
                "bias_label": bias_match.group(1).capitalize(),
                "bias_score": float(score_match.group(1)),
                "confidence": confidence_match.group(1).capitalize() if confidence_match else "Medium",
                "reasoning": reasoning_match.group(1).strip() if reasoning_match else "AI analysis"
            }
            
            # Cache the result in Redis
            set_cached_bias(domain, result)
            return result
        
    except Exception as e:
        print(f"  ⚠️  AI bias detection failed for {domain}: {e}")
    
    # Fallback
    return {
        "bias_label": "Center",
        "bias_score": 0.0,
        "confidence": "Low",
        "reasoning": "AI detection unavailable, defaulting to center"
    }

def extract_full_article(url: str) -> Optional[str]:
    """Download and extract article text"""
    try:
        headers = {"User-Agent": "NewsAnalyzer/2.0"}
        r = httpx.get(url, headers=headers, timeout=25.0, follow_redirects=True)
        r.raise_for_status()
        
        txt = trafilatura.extract(r.text, include_comments=False, include_tables=False)
        if txt:
            return clean_text(txt)
        
        soup = BeautifulSoup(r.text, "html.parser")
        return clean_text(soup.get_text(separator=" "))
    except Exception:
        return None

def party_stance_score(article_text: str, entities: Dict[str, set]) -> float:
    """Measure sentiment difference using dynamically extracted entities"""
    sents = [s.strip() for s in sent_tokenize(article_text) if s.strip()]
    
    dem_sents = [s for s in sents if any(e in s.lower() for e in entities["dem_entities"])]
    gop_sents = [s for s in sents if any(e in s.lower() for e in entities["gop_entities"])]
    
    def avg_sentiment(lst):
        if not lst:
            return 0.0
        return sum(vader.polarity_scores(s)["compound"] for s in lst) / len(lst)
    
    return float(avg_sentiment(gop_sents) - avg_sentiment(dem_sents))

def compute_bias(url: str, article_text: str) -> Dict[str, Any]:
    """Calculate political bias using AI detection + dynamic entity extraction"""
    dom = domain_of(url)
    
    source_bias = detect_source_bias_with_ai(dom, article_text)
    entities = extract_political_entities(article_text)
    stance = party_stance_score(article_text, entities)
    
    fused = 0.7 * source_bias["bias_score"] + 0.3 * stance
    
    if fused <= -0.15:
        label = "Left"
    elif fused >= 0.15:
        label = "Right"
    else:
        label = "Center"
    
    return {
        "bias_label": label,
        "bias_score": round(fused, 3),
        "source_bias": round(source_bias["bias_score"], 3),
        "party_stance": round(stance, 3),
        "ai_confidence": source_bias["confidence"],
        "ai_reasoning": source_bias["reasoning"],
        "domain_lean": source_bias["bias_score"],  # ✅ Add for backward compatibility
        "extracted_entities": {
            "dem": list(entities["dem_entities"])[:5],
            "gop": list(entities["gop_entities"])[:5],
        }
    }

def compute_confidence_score(article_text: str, url: str, bias_data: Dict) -> float:
    """Compute article confidence"""
    base_score = 0.4
    length_factor = min(0.3, len(article_text) / 10000)
    confidence_map = {"High": 0.3, "Medium": 0.2, "Low": 0.1}
    ai_factor = confidence_map.get(bias_data.get("ai_confidence", "Medium"), 0.2)
    
    return round(base_score + length_factor + ai_factor, 3)

def analyze_article(item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Download article and compute bias with AI"""
    print(f"  Analyzing: {item['title'][:60]}...")
    
    article_text = extract_full_article(item["url"])
    if not article_text or len(article_text) < 200:
        return None
    
    bias_result = compute_bias(item["url"], article_text)
    confidence = compute_confidence_score(article_text, item["url"], bias_result)
    
    return {
        "url": item["url"],
        "title": item["title"],
        "domain": domain_of(item["url"]),
        "published": item["published"],
        "relevance_score": item["relevance_score"],
        "viewpoint": bias_result["bias_label"],
        "bias_score": abs(bias_result["bias_score"]),
        "bias_details": bias_result,
        "article_text": article_text,
        "confidence_score": confidence,
        "length_penalty": min(1.0, len(article_text) / 3000),
    }

# ========================
# AGGREGATE SUMMARIZATION WITH DYNAMIC TOKEN ALLOCATION
# ========================

def generate_aggregate_summary(viewpoint: str, articles: List[Dict[str, Any]], 
                               query: str, max_words: int = 300) -> Dict[str, str]:
    """
    ✅ UPDATED: Generate aggregate summary with smart token allocation
    """
    # Calculate how much text we can send per article
    chars_per_article = calculate_max_chars_for_articles(len(articles))
    
    print(f"    📊 Token budget: {chars_per_article} chars per article ({len(articles)} articles)")
    
    combined_text = ""
    for i, art in enumerate(articles, 1):
        # Truncate each article fairly instead of hard cutoff
        article_snippet = art['article_text'][:chars_per_article]
        combined_text += f"\n\n--- Article {i}: {art['title']} ({art['domain']}) ---\n"
        combined_text += article_snippet
        if len(art['article_text']) > chars_per_article:
            combined_text += "\n[truncated]"
    
    prompt = f"""You are analyzing {len(articles)} news articles from {viewpoint}-leaning sources about: "{query}"

Articles:
{combined_text}

Task 1 - Aggregate Summary:
Provide a comprehensive summary (~{max_words} words) that:
- Synthesizes the main themes and arguments across ALL articles
- Highlights key facts, events, and perspectives specific to this viewpoint
- Notes any disagreements or nuances within this viewpoint
- Focuses on factual reporting and key claims

Task 2 - Reasoning:
Explain WHY you structured the summary this way:
- What were the dominant themes you identified?
- How did you prioritize information?
- What makes this perspective distinct from other viewpoints?
- Were there any editorial patterns or framing differences you noticed?

Format your response as:
SUMMARY:
[Your summary here]

REASONING:
[Your explanation here]"""
    
    max_retries = 3
    for attempt in range(max_retries):
        try:
            response = groq_client.chat.completions.create(
                model="llama-3.3-70b-versatile",
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=2000,
            )
            
            text = response.choices[0].message.content
            
            if "SUMMARY:" in text and "REASONING:" in text:
                parts = text.split("REASONING:")
                summary = parts[0].replace("SUMMARY:", "").strip()
                reasoning = parts[1].strip()
                return {
                    "summary": summary,
                    "reasoning": reasoning,
                }
            else:
                return {
                    "summary": text,
                    "reasoning": "Format not followed by model",
                }
                
        except Exception as e:
            if "rate_limit" in str(e).lower() and attempt < max_retries - 1:
                wait_time = (attempt + 1) * 2
                print(f"  ⚠️  Rate limited, waiting {wait_time}s... (attempt {attempt + 1}/{max_retries})")
                time.sleep(wait_time)
                continue
            else:
                print(f"  ❌ API error: {str(e)}")
                return {
                    "summary": "(Summary unavailable due to API error)",
                    "reasoning": f"Error: {str(e)}",
                }
    
    return {
        "summary": "(Summary unavailable - all retry attempts exhausted)",
        "reasoning": "The API continued to return rate limit errors after multiple retry attempts.",
    }

# ========================
# MAIN PIPELINE
# ========================

async def run_pipeline(query: str, num_articles: int = 30) -> Dict[str, Any]:
    """Enhanced pipeline with token optimization and Redis caching"""
    print(f"\n{'='*80}")
    print(f"QUERY: {query}")
    print(f"{'='*80}\n")
    
    # Show cache status
    cache_stats = {"redis_enabled": REDIS_AVAILABLE}
    if REDIS_AVAILABLE:
        try:
            cache_count = len(list(redis_client.scan_iter(f"{REDIS_KEY_PREFIX}*")))
            cache_stats["cached_domains"] = cache_count
            print(f"💾 Redis cache: {cache_count} domains cached\n")
        except:
            cache_stats["cached_domains"] = "unknown"
            print(f"💾 Redis cache: Active (count unavailable)\n")
    
    # Step 1: Fetch from many sources
    print(f"[1/5] Fetching from {len(FEEDS)} RSS feeds...")
    keywords = expand_keywords(query, max_terms=40)
    print(f"Keywords: {', '.join(keywords[:10])}...")
    
    raw_items = await fetch_feeds(FEEDS)
    print(f"Fetched {len(raw_items)} articles from {len(FEEDS)} feeds")
    
    ranked = initial_rank_articles(query, raw_items, keywords, limit=num_articles)
    print(f"Top {len(ranked)} articles selected for analysis\n")
    
    # Step 2: Analyze with AI bias detection
    print(f"[2/5] Analyzing {len(ranked)} articles with AI bias detection...")
    if REDIS_AVAILABLE:
        print(f"    💾 Redis cache active - will skip re-analyzing known domains")
    
    analyzed = []
    api_calls = 0
    cache_hits = 0
    
    for item in ranked:
        dom = domain_of(item["url"])
        if get_cached_bias(dom):
            cache_hits += 1
        else:
            api_calls += 1
        
        result = analyze_article(item)
        if result:
            analyzed.append(result)
        time.sleep(0.3)
    
    print(f"Successfully analyzed {len(analyzed)} articles")
    print(f"    🤖 New AI calls: {api_calls} | 💾 Cache hits: {cache_hits}\n")
    
    # Step 3: Bin by viewpoint
    print("[3/5] Binning articles by viewpoint...")
    viewpoint_bins = defaultdict(list)
    for art in analyzed:
        viewpoint_bins[art["viewpoint"]].append(art)
    
    for viewpoint in viewpoint_bins:
        viewpoint_bins[viewpoint].sort(key=lambda x: x["relevance_score"], reverse=True)
    
    for view, articles in viewpoint_bins.items():
        print(f"  {view}: {len(articles)} articles")
    
    # Step 4: Generate summaries
    print(f"\n[4/5] Generating aggregate summaries with Groq...")
    viewpoint_summaries = {}
    summary_api_calls = 0
    
    for viewpoint in ["Left", "Center", "Right"]:
        articles = viewpoint_bins.get(viewpoint, [])
        if not articles:
            print(f"  {viewpoint}: No articles found, skipping...")
            continue
        
        print(f"  {viewpoint}: Summarizing {len(articles)} articles...")
        result = generate_aggregate_summary(viewpoint, articles, query, max_words=300)
        viewpoint_summaries[viewpoint] = result
        summary_api_calls += 1
        
        if viewpoint != "Right":
            print(f"  💤 Waiting 2s before next API call...")
            time.sleep(2)
    
    # Step 5: Prepare output
    print(f"\n[5/5] Preparing final output...")
    
    articles_by_viewpoint = {}
    for viewpoint, articles in viewpoint_bins.items():
        articles_by_viewpoint[viewpoint] = []
        for art in articles:
            final_score = (
                0.6 * art["relevance_score"] + 
                0.3 * art["confidence_score"] - 
                0.1 * art["bias_score"]
            ) * art["length_penalty"]
            
            articles_by_viewpoint[viewpoint].append({
                "url": art["url"],
                "title": art["title"],
                "domain": art["domain"],
                "published": art["published"],
                "relevance_score": round(art["relevance_score"], 3),
                "confidence_score": round(art["confidence_score"], 3),
                "bias_magnitude": round(art["bias_score"], 3),
                "final_score": round(final_score, 3),
                "bias_details": art["bias_details"],
                "preview": art["article_text"][:300] + "..." if len(art["article_text"]) > 300 else art["article_text"],
            })
    
    # Calculate total API usage
    total_api_calls = api_calls + summary_api_calls
    
    print(f"\n{'='*80}")
    print(f"✅ PIPELINE COMPLETE")
    print(f"{'='*80}")
    print(f"📊 API Usage Summary:")
    print(f"   Total API calls this run: {total_api_calls}")
    print(f"   Bias detection: {api_calls}")
    print(f"   Summaries: {summary_api_calls}")
    print(f"   Cache hits: {cache_hits}")
    if REDIS_AVAILABLE and cache_hits > 0:
        print(f"   💰 Savings: {cache_hits} API calls avoided!")
        print(f"   🚀 Next run could need as few as {summary_api_calls} calls!")
    print(f"{'='*80}\n")
    
    return {
        "query": query,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "keywords": keywords,
        "stats": {
            "total_fetched": len(raw_items),
            "analyzed_count": len(analyzed),
            "unique_domains": len(set(a["domain"] for a in analyzed)),
            "viewpoint_distribution": {
                view: len(articles) for view, articles in viewpoint_bins.items()
            }
        },
        "api_usage": {
            "total_calls": total_api_calls,
            "bias_detection_calls": api_calls,
            "summary_calls": summary_api_calls,
            "cache_hits": cache_hits,
            "redis_enabled": REDIS_AVAILABLE
        },
        "viewpoint_summaries": viewpoint_summaries,
        "articles_by_viewpoint": articles_by_viewpoint,
    }

# ========================
# CLI
# ========================

def main():
    parser = argparse.ArgumentParser(
        description="Enhanced news analysis with AI bias detection and Redis caching",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--query", required=True, help="News topic to search")
    parser.add_argument("--num", type=int, default=30, 
                       help="Number of articles to analyze (default: 30)")
    parser.add_argument("--out", type=str, default=None,
                       help="Output JSON path (default: auto-generated)")
    args = parser.parse_args()
    
    if not os.environ.get("GROQ_API_KEY"):
        print("ERROR: GROQ_API_KEY not found in environment")
        print("Create a .env file with: GROQ_API_KEY=your_key_here")
        print("Get your free API key at: https://console.groq.com/")
        return 1
    
    result = asyncio.run(run_pipeline(args.query, args.num))
    
    # Print results
    print(f"\n{'='*80}")
    print("AGGREGATE SUMMARIES BY VIEWPOINT")
    print(f"{'='*80}\n")
    
    for viewpoint in ["Left", "Center", "Right"]:
        summary_data = result["viewpoint_summaries"].get(viewpoint)
        if not summary_data:
            continue
        
        articles = result["articles_by_viewpoint"].get(viewpoint, [])
        
        print(f"\n{'─'*80}")
        print(f"{viewpoint.upper()} VIEWPOINT ({len(articles)} articles)")
        print(f"{'─'*80}")
        
        print(f"\n📝 AGGREGATE SUMMARY:")
        print(f"{summary_data['summary']}\n")
        
        print(f"🤔 WHY THIS SUMMARY:")
        print(f"{summary_data['reasoning']}\n")
        
        print(f"📰 SOURCE ARTICLES (ranked by relevance):")
        for i, art in enumerate(articles[:5], 1):
            print(f"\n  {i}. {art['title']}")
            print(f"     {art['domain']} | Relevance: {art['relevance_score']:.3f}")
            print(f"     AI Confidence: {art['bias_details'].get('ai_confidence', 'N/A')}")
            print(f"     {art['url']}")
        
        if len(articles) > 5:
            print(f"\n     ... and {len(articles) - 5} more articles")
    
    # Save JSON
    path = args.out or f"analysis_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    
    print(f"\n{'='*80}")
    print(f"✅ Results saved to: {path}")
    print(f"{'='*80}\n")

if __name__ == "__main__":
    main()