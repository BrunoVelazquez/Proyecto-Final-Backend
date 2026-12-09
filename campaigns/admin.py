from django.contrib import admin
from .models import Campaign, CampaignImage, Detection

@admin.register(Campaign)
class CampaignAdmin(admin.ModelAdmin):
    list_display = ('id', 'title', 'user', 'status', 'date', 'deleted_at')
    list_filter = ('status', 'date', 'deleted_at')
    search_fields = ('title', 'user__nombre')
    actions = ('restore_campaigns',)

    def get_queryset(self, request):
        return Campaign.all_objects.all()

    @admin.action(description='Restaurar campañas eliminadas (soft delete)')
    def restore_campaigns(self, request, queryset):
        queryset.update(deleted_at=None)

@admin.register(CampaignImage)
class CampaignImageAdmin(admin.ModelAdmin):
    list_display = ('id', 'filename', 'campaign', 'gps_matched')
    search_fields = ('filename', 'campaign__title')

@admin.register(Detection)
class DetectionAdmin(admin.ModelAdmin):
    list_display = ('id', 'class_name', 'score', 'campaign_image')
    list_filter = ('class_name',)
