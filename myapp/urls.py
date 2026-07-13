from django.urls import path
from django.http import HttpResponse
from . import views
from .views import campaigns_list_view

def cors_preflight(request, *args, **kwargs):
    response = HttpResponse()
    response["Access-Control-Allow-Origin"] = "*"
    response["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
    response["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
    response["Access-Control-Max-Age"] = "86400"
    return response

urlpatterns = [
    path('db/geojson/', views.geojson_db_view, name='geojson_db'),
    path('db/imagenes/<str:filename>/', views.serve_image_view, name='serve_image'),
    path('db/imagenes/<str:filename>/urls/', views.image_urls_view, name='image_urls'),
    path('overpass/', views.overpass_proxy_view, name='overpass_proxy'),
    path('campaigns/', campaigns_list_view, name='campaigns_list'),
    # CORS preflight (OPTIONS) handlers
    path('db/geojson', cors_preflight, name='geojson_preflight'),
    path('db/imagenes/<str:filename>', cors_preflight, name='image_preflight'),
    path('overpass', cors_preflight, name='overpass_preflight'),
    path('campaigns', cors_preflight, name='campaigns_preflight'),
    path('', views.hello, name='hello')
]
