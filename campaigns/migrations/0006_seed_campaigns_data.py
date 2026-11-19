import json
from datetime import datetime
from django.db import migrations
from django.utils.timezone import make_aware

def load_data(apps, schema_editor):
    Campaign = apps.get_model('campaigns', 'Campaign')
    CampaignImage = apps.get_model('campaigns', 'CampaignImage')
    Detection = apps.get_model('campaigns', 'Detection')
    User = apps.get_model('users', 'User')

    # Obtener usuarios por email (creados en users/migrations/0002_seed_user.py)
    # Si por alguna razón no se encuentran, tomar el primer usuario existente como fallback.
    user_1 = User.objects.filter(mail="brunovelazquez327@gmail.com").first() or User.objects.first()
    user_2 = User.objects.filter(mail="Pabloperez@gmail.com").first() or User.objects.first()
    user_usuario = User.objects.filter(mail="usuario@gmail.com").first()

    # Mapeo de archivos con usuarios y el nombre de la campaña
    seeds = [
        {"file": "seed_user_1.json", "user": user_1, "title": "Campaña Bruno"},
        {"file": "seed_user_2.json", "user": user_2, "title": "Campaña Pablo"},
        {"file": "seed_user_1.json", "user": user_usuario, "title": "Campaña Usuario"}
    ]

    for seed in seeds:
        file_path = seed["file"]
        user = seed["user"]
        title = seed["title"]

        if not user:
            continue

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except FileNotFoundError:
            # Si el archivo no fue generado, simplemente ignorarlo para no romper la migración
            continue

        # Crear la Campaña para el usuario correspondiente
        campaign, _ = Campaign.objects.get_or_create(
            title=title,
            user=user,
            defaults={
                'description': f'Datos importados desde {file_path}',
                'status': 'completed',
                'date': '2023-10-04',
                'date_uploaded': '2026-01-01',
                'model_used': 'ground_truth'
            }
        )

        features = data.get('features', [])
        for feat in features:
            props = feat.get('properties', {})
            geom = feat.get('geometry')
            
            coords = [None, None]
            if geom and geom.get('type') == 'Point':
                coords = geom.get('coordinates', [None, None])
                
            gps_info = props.get('gps') or {}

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
                    'file_url': f'/api/images/{img_name}/',
                    'longitude': coords[0] if coords[0] is not None else gps_info.get('longitude'),
                    'latitude': coords[1] if coords[1] is not None else gps_info.get('latitude'),
                    'altitude': gps_info.get('altitude'),
                    'accuracy': gps_info.get('accuracy'),
                    'gps_matched': props.get('gps_matched', False),
                    'captured_timestamp': ts,
                    'detections_summary': props.get('summary', {})
                }
            )

            # Detecciones
            detections_list = props.get('detections', [])
            det_objs = []
            for det in detections_list:
                cat = det.get('category', 'desconocido')
                class_id = det.get('class_id', 0)
                sc = det.get('score', 1.0)
                box = det.get('bbox', [])
                det_objs.append(Detection(
                    campaign_image=img_obj,
                    class_id=class_id,
                    class_name=cat,
                    score=sc,
                    bbox=box
                ))

            # Si ya existían, borrarlas para evitar duplicados en re-ejecuciones parciales
            img_obj.detections.all().delete()
            Detection.objects.bulk_create(det_objs)


def reverse_data(apps, schema_editor):
    Campaign = apps.get_model('campaigns', 'Campaign')
    Campaign.objects.filter(title__in=[
        "Campaña Bruno", 
        "Campaña Pablo",
        "Campaña Usuario"
    ]).delete()


class Migration(migrations.Migration):

    dependencies = [
        # Depende de la última migración de campañas que hemos visto
        ('campaigns', '0005_campaignimage_gps_matched'),
        # Depende del seed the usuarios para asegurar que existan al correr esto
        ('users', '0002_seed_user'),
    ]

    operations = [
        migrations.RunPython(load_data, reverse_data),
    ]
