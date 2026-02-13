from django.shortcuts import render
from django.http import JsonResponse
import requests
import os
import json

BACKEND_URL = os.getenv('BACKEND_URL', 'http://localhost:8001')

def index(request):
    """Main search interface"""
    return render(request, 'search/index.html')

def search_api(request):
    """
    Proxy to backend V2 API
    Returns aggregate summaries + articles by viewpoint
    """
    query = request.GET.get('q', '')
    if not query:
        return JsonResponse({'error': 'Query required'}, status=400)
    
    try:
        params = {
            'q': query,
            'force_refresh': request.GET.get('force_refresh', 'false').lower() == 'true',
            'num_articles': int(request.GET.get('num_articles', 15))
        }
        
        # Call V2 API endpoint
        r = requests.get(f"{BACKEND_URL}/api/query", params=params, timeout=600)
        r.raise_for_status()
        data = r.json()
        
        # Add helpful metadata
        data['api_version'] = '2.0'
        data['backend_url'] = BACKEND_URL
        
        return JsonResponse(data)
        
    except requests.exceptions.Timeout:
        return JsonResponse({
            'error': 'Request timeout. Analysis takes ~2-3 minutes for complex queries.'
        }, status=504)
    except requests.exceptions.RequestException as e:
        return JsonResponse({
            'error': f'Backend connection error: {str(e)}'
        }, status=502)
    except Exception as e:
        return JsonResponse({
            'error': f'Unexpected error: {str(e)}'
        }, status=500)

def viewpoint_detail(request, viewpoint):
    """
    Detail page showing aggregate summary + ranked articles for a viewpoint
    
    Args:
        viewpoint: "left", "center", or "right" (case-insensitive)
    """
    query = request.GET.get('q', '')
    
    if not query:
        return render(request, 'search/error.html', {
            'error': 'No query provided',
            'message': 'Please provide a search query parameter (?q=your_query)'
        })
    
    # Normalize viewpoint
    viewpoint = viewpoint.capitalize()
    if viewpoint not in ['Left', 'Center', 'Right']:
        return render(request, 'search/error.html', {
            'error': 'Invalid viewpoint',
            'message': f'Viewpoint must be "left", "center", or "right". Got: {viewpoint}'
        })
    
    try:
        # Fetch from backend V2 API
        params = {'q': query}
        r = requests.get(f"{BACKEND_URL}/api/query", params=params, timeout=600)
        r.raise_for_status()
        data = r.json()
        
        # Extract data for this viewpoint
        viewpoint_summary = data.get('viewpoint_summaries', {}).get(viewpoint, {})
        articles = data.get('articles_by_viewpoint', {}).get(viewpoint, [])
        
        # Check if we have data for this viewpoint
        if not viewpoint_summary and not articles:
            return render(request, 'search/error.html', {
                'error': f'No {viewpoint} articles found',
                'message': f'The analysis found no articles for the {viewpoint} viewpoint. Try a different query or viewpoint.',
                'query': query
            })
        
        # Convert articles to JSON string for template
        articles_json = json.dumps(articles)
        
        context = {
            'viewpoint': viewpoint,
            'query': query,
            'articles': articles_json,
            'article_count': len(articles),
            'cached': data.get('cached', False),
            'cache_age': data.get('cache_age_seconds'),
            'generated_at': data.get('generated_at'),
            'stats': data.get('stats', {}),
        }
        
        return render(request, 'search/viewpoint_detail.html', context)
        
    except requests.exceptions.Timeout:
        return render(request, 'search/error.html', {
            'error': 'Request timeout',
            'message': 'The analysis is taking longer than expected. This usually happens on first request. Please try again.',
            'query': query
        })
    except requests.exceptions.RequestException as e:
        return render(request, 'search/error.html', {
            'error': 'Backend connection error',
            'message': f'Could not connect to analysis backend: {str(e)}',
            'query': query
        })
    except Exception as e:
        return render(request, 'search/error.html', {
            'error': 'Unexpected error',
            'message': str(e),
            'query': query
        })

def cache_stats(request):
    """
    Get cache statistics from backend
    """
    try:
        r = requests.get(f"{BACKEND_URL}/api/cache/stats", timeout=5)
        r.raise_for_status()
        return JsonResponse(r.json())
    except requests.exceptions.RequestException as e:
        return JsonResponse({
            'error': f'Backend connection error: {str(e)}'
        }, status=502)
    except Exception as e:
        return JsonResponse({
            'error': str(e)
        }, status=500)

def health_check(request):
    """
    Check health of backend API
    """
    try:
        r = requests.get(f"{BACKEND_URL}/health", timeout=5)
        r.raise_for_status()
        data = r.json()
        data['frontend_status'] = 'healthy'
        return JsonResponse(data)
    except Exception as e:
        return JsonResponse({
            'frontend_status': 'healthy',
            'backend_status': 'unhealthy',
            'error': str(e)
        }, status=503)