from django.urls import path
from . import views

urlpatterns = [
    # Main pages
    path('', views.index, name='index'),
    path('viewpoint/<str:viewpoint>/', views.viewpoint_detail, name='viewpoint_detail'),
    
    # API endpoints (proxy to FastAPI backend)
    path('api/search/', views.search_api, name='search'),  # Main search endpoint
    path('api/stats/', views.cache_stats, name='stats'),   # Cache statistics
    path('health/', views.health_check, name='health'),    # Health check
]

# Example usage:
# GET /                                    -> Main search page
# GET /api/search/?q=immigration           -> Search with query
# GET /api/search/?q=immigration&force_refresh=true  -> Force new analysis
# GET /viewpoint/left/?q=immigration       -> Left viewpoint detail page
# GET /api/stats/                          -> Cache statistics
# GET /health/                             -> Backend health check