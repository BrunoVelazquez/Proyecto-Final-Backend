from django.urls import path
from . import views

urlpatterns = [
    path('hello', views.hello, name='hello'),
    path('campaigns/', views.CampaignListView.as_view(), name='campaigns_list'),
    path('campaigns/mock/', views.MockCampaignListView.as_view(), name='campaigns_mock'),
    path('campaigns/<int:campaign_id>/', views.campaign_detail_view, name='campaign_detail'),
    path('images/<str:filename>/', views.serve_image_view, name='serve_image'),
    path('images/<int:image_id>/detections/', views.bulk_replace_detections_view, name='bulk_replace_detections'),
    path('images/<int:image_id>/location/', views.update_image_location_view, name='update_image_location'),
    path('overpass/', views.OverpassProxyView.as_view(), name='overpass_proxy'),
]
