from django.urls import path
from . import views

urlpatterns = [
    path('db/geojson/', views.geojson_db_view, name='geojson_db'),
    path('db/imagenes/<str:filename>/', views.serve_image_view, name='serve_image'),
    path('db/imagenes/<str:filename>/urls/', views.image_urls_view, name='image_urls'),
    path('overpass/', views.overpass_proxy_view, name='overpass_proxy'),
    path('campaigns/', views.campaigns_list_view, name='campaigns_list'),
    path('', views.hello, name='hello'),
]
