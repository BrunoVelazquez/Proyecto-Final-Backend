from rest_framework import serializers
from .models import Campaign, CampaignImage, Detection


class DetectionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Detection
        fields = ['class_id', 'class_name', 'score', 'bbox']


class CampaignImageSerializer(serializers.ModelSerializer):
    detections = DetectionSerializer(many=True, read_only=True)

    class Meta:
        model = CampaignImage
        fields = [
            'id', 'filename', 'file_url',
            'latitude', 'longitude', 'altitude',
            'captured_timestamp', 'detections_summary', 'detections',
        ]


class CampaignSerializer(serializers.ModelSerializer):
    image_count = serializers.SerializerMethodField()

    class Meta:
        model = Campaign
        fields = [
            'id', 'title', 'description', 'status',
            'date', 'date_uploaded', 'model_used', 'image_count', 'grupo_id',
        ]

    def get_image_count(self, obj):
        if hasattr(obj, '_prefetched_objects_cache') and 'images' in obj._prefetched_objects_cache:
            return len(obj._prefetched_objects_cache['images'])
        return obj.images.count()


class CampaignCreateSerializer(serializers.ModelSerializer):
    """Serializer para validar el body de POST /campaigns/."""

    class Meta:
        model = Campaign
        fields = ['title', 'description', 'date', 'model_used', 'grupo_id']
        extra_kwargs = {
            'title': {'required': True},
            'description': {'required': False, 'allow_blank': True},
            'date': {'required': False, 'allow_null': True},
            'model_used': {'required': False},
            'grupo_id': {'required': False, 'allow_null': True},
        }
