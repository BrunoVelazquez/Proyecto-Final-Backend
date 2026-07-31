import json
from datetime import datetime
from django.core.management.base import BaseCommand
from django.utils.timezone import make_aware
from campaigns.models import Campaign, CampaignImage, Detection

class Command(BaseCommand):
    help = 'Seeding inicial de la base de datos desde seed_campaigns.json'

    def handle(self, *args, **options):
        # 1. Crear Campaña
        campaign, _ = Campaign.objects.get_or_create(
            title='Censo Aéreo 2023',
            defaults={
                'description': 'Relevamiento de fauna marina y residuos costeros',
                'status': 'completed',
                'date': '2023-10-04',
                'date_uploaded': '2026-01-01',
                'model_used': 'yolov8'
            }
        )

        # 2. Cargar GeoJSON
        ruta = './seed_campaigns.json'
        with open(ruta, 'r', encoding='utf-8') as f:
            data = json.load(f)

        features = data.get('features', [])
        self.stdout.write(f"Cargando {len(features)} imágenes...")

        for feat in features:
            props = feat.get('properties', {})
            geom = feat.get('geometry', {})
            coords = geom.get('coordinates', [None, None])
            gps_info = props.get('gps', {})

            ts_str = gps_info.get('timestamp')
            ts = None
            if ts_str:
                try:
                    ts = datetime.strptime(ts_str, '%Y-%m-%d %H:%M:%S')
                    ts = make_aware(ts)
                except ValueError:
                    pass

            img_name = props.get('image_name', 'unknown.jpg')

            img_obj, _ = CampaignImage.objects.get_or_create(
                campaign=campaign,
                filename=img_name,
                defaults={
                    'file_url': f'/api//images/{img_name}/',
                    'longitude': coords[0] if len(coords) > 0 else gps_info.get('longitude'),
                    'latitude': coords[1] if len(coords) > 1 else gps_info.get('latitude'),
                    'altitude': gps_info.get('altitude'),
                    'accuracy': gps_info.get('accuracy'),
                    'captured_timestamp': ts,
                    'detections_summary': props.get('summary', {})
                }
            )

            # Detecciones
            detections_list = props.get('detections', [])
            det_objs = []
            for det in detections_list:
                cat = det.get('category', 'desconocido')
                sc = det.get('score', 1.0)
                box = det.get('bbox', [])
                det_objs.append(Detection(
                    campaign_image=img_obj,
                    class_id=0,
                    class_name=cat,
                    score=sc,
                    bbox=box
                ))

            img_obj.detections.all().delete()
            Detection.objects.bulk_create(det_objs)

        self.stdout.write(self.style.SUCCESS("Seeding completado con éxito."))
