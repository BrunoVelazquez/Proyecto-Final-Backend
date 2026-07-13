from django.db import models
from django.conf import settings

class Campaign(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='campaigns')
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, null=True)
    status = models.CharField(max_length=50, default='completed') # pending, processing, completed
    date = models.DateField(null=True, blank=True)
    model_used = models.CharField(max_length=100, default='ground_truth')

    def __str__(self):
        return self.title


class CampaignGPSLog(models.Model):
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name='gps_logs')
    file_url = models.CharField(max_length=500)
    filename = models.CharField(max_length=200)
    format = models.CharField(max_length=50, default='txt')

    def __str__(self):
        return f"{self.filename} ({self.campaign.title})"


class CampaignImage(models.Model):
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name='images')
    file_url = models.CharField(max_length=500)
    filename = models.CharField(max_length=200, db_index=True)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    altitude = models.FloatField(null=True, blank=True)
    captured_timestamp = models.DateTimeField(null=True, blank=True)
    detections_summary = models.JSONField(default=dict, blank=True)

    def __str__(self):
        return self.filename


class Detection(models.Model):
    campaign_image = models.ForeignKey(CampaignImage, on_delete=models.CASCADE, related_name='detections')
    class_id = models.IntegerField(default=0)
    class_name = models.CharField(max_length=100, db_index=True) # almacena 'category' del GeoJSON
    score = models.FloatField(default=1.0)
    bbox = models.JSONField() # [xmin, ymin, xmax, ymax]

    class Meta:
        indexes = [
            models.Index(fields=['class_name']),
        ]

    def __str__(self):
        return f"{self.class_name} ({self.score})"
