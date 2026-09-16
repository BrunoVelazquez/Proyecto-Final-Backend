from django.contrib import admin
from .models import Campaign, CampaignImage, Detection

@admin.register(Campaign)
class CampaignAdmin(admin.ModelAdmin):
    list_display = ('id', 'title', 'user', 'status', 'date')
    list_filter = ('status', 'date')
    search_fields = ('title', 'user__nombre')

@admin.register(CampaignImage)
class CampaignImageAdmin(admin.ModelAdmin):
    list_display = ('id', 'filename', 'campaign', 'gps_matched')
    search_fields = ('filename', 'campaign__title')

@admin.register(Detection)
class DetectionAdmin(admin.ModelAdmin):
    list_display = ('id', 'class_name', 'score', 'campaign_image')
    list_filter = ('class_name',)
