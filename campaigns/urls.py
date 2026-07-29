from django.urls import path
from . import views

urlpatterns = [
    path('hello', views.hello, name='hello'),
    path('campaigns/', views.CampaignListView.as_view(), name='campaigns_list'),
    path('campaigns/<int:campaign_id>/', views.campaign_detail_view, name='campaign_detail'),
    path('db/imagenes/<str:filename>/', views.serve_image_view, name='serve_image'),
    path('db/imagenes/<str:filename>/urls/', views.image_urls_view, name='image_urls'),
    path('overpass/', views.OverpassProxyView.as_view(), name='overpass_proxy'),
]
