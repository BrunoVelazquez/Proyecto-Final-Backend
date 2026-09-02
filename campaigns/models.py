from django.db import models

class Campaign(models.Model):
    user = models.ForeignKey('users.User', on_delete=models.CASCADE, default=1, related_name='campaigns')
    grupo = models.ForeignKey(
        'users.GrupoInvestigacion',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='campaigns',
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, null=True)
    status = models.CharField(max_length=50, default='completed') # pending, processing, completed
    date = models.DateField(null=True, blank=True)
    date_uploaded = models.DateTimeField(null=True, auto_now_add=True)
    model_used = models.CharField(max_length=100, default='ground_truth')

    def __str__(self):
        return self.title

class CampaignImage(models.Model):
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name='images')
    file_url = models.CharField(max_length=500)
    filename = models.CharField(max_length=200, db_index=True)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    altitude = models.FloatField(null=True, blank=True)
    accuracy = models.FloatField(null=True, blank=True)
    gps_matched = models.BooleanField(default=False)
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

    def __str__(self):
        return f"{self.class_name} ({self.score})"