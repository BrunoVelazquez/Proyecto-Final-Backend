import os
import tempfile
import urllib.request
import threading
import shutil
import traceback
from io import BytesIO
from pathlib import Path
from django.contrib.auth import get_user_model
from PIL import Image
from django.conf import settings
from django.db import transaction
from django.http import HttpResponse, HttpResponseRedirect, Http404
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Campaign, CampaignImage, Detection
from .serializers import CampaignSerializer, CampaignCreateSerializer
from inference import run_campaign
from users.models import User as CustomUser
from users.permissions import IsIPForImage, CanEditDetections


def _validate_model_upload(uploaded_file):
    """
    Valida el archivo de pesos .pt opcional subido por el usuario.
    Retorna un mensaje de error (str) si es inválido, o None si es válido.
    """
    filename = getattr(uploaded_file, 'name', '') or ''
    if Path(filename).suffix.lower() != '.pt':
        return 'El archivo de modelo debe tener extensión .pt.'

    max_mb = getattr(settings, 'MAX_MODEL_UPLOAD_MB', 200)
    max_bytes = max_mb * 1024 * 1024
    if uploaded_file.size == 0:
        return 'El archivo de modelo está vacío.'
    if uploaded_file.size > max_bytes:
        return f'El archivo de modelo supera el límite máximo permitido de {max_mb} MB.'

    pos = uploaded_file.tell() if hasattr(uploaded_file, 'tell') else 0
    header = uploaded_file.read(4)
    uploaded_file.seek(pos)
    if header != b'PK\x03\x04':
        return 'El archivo .pt no tiene un formato de pesos PyTorch válido (ZIP).'

    return None


def process_campaign_background(
    campaign_id,
    tmpdir_path,
    gps_log_path,
    img_paths,
    user_id,
    model_path=None,
):
    """
    Proceso pesado de inferencia de ML que corre en segundo plano usando threading.
    Si `model_path` está presente, el modelo se usa únicamente para esta campaña
    y se elimina junto con `tmpdir_path` al finalizar.
    """
    try:
        campaign = Campaign.objects.get(id=campaign_id)
        user = CustomUser.objects.get(id=user_id)
        
        # Delegar inferencia al módulo ML
        results = run_campaign(img_paths, gps_log_path, model_path=model_path)

        # Persistir resultados en la base de datos de forma atómica
        total_campaign_summary = {}
        with transaction.atomic():
            for r in results:
                tp = r['track_point']

                summary = {}
                for d in r['detections']:
                    summary[d.category] = summary.get(d.category, 0) + 1
                    total_campaign_summary[d.category] = total_campaign_summary.get(d.category, 0) + 1

                cam_img = CampaignImage.objects.create(
                    campaign=campaign,
                    filename=r['image_name'],
                    file_url='',
                    latitude=tp['latitude']   if tp else None,
                    longitude=tp['longitude'] if tp else None,
                    altitude=tp['altitude']   if tp else None,
                    accuracy=tp.get('accuracy') if tp else None,
                    gps_matched=tp.get('gps_matched', False) if tp else False,
                    captured_timestamp=tp['timestamp'] if tp and tp.get('timestamp') else None,
                    detections_summary=summary,
                )

                Detection.objects.bulk_create([
                    Detection(
                        campaign_image=cam_img,
                        class_id=d.class_id,
                        class_name=d.category,
                        score=d.score,
                        bbox=d.bbox,
                    )
                    for d in r['detections']
                ])

            campaign.status = 'completed'
            campaign.save()

        # Enviar mail de notificacion
        from .services import MailSender
        MailSender.send_campaign_completed_email(
            user=user,
            campaign=campaign,
            total_images=len(results),
            summary_data=total_campaign_summary
        )

    except Exception as exc:
        print(f"Error procesando campaña {campaign_id}: {exc}")
        traceback.print_exc()
        try:
            campaign = Campaign.objects.get(id=campaign_id)
            campaign.status = 'error'
            campaign.save()
        except:
            pass
    finally:
        # Limpiar directorio temporal (gps_log / custom_model.pt) sin tocar data/images/
        if tmpdir_path:
            try:
                shutil.rmtree(tmpdir_path)
            except Exception as e:
                print(f"Error borrando directorio temporal {tmpdir_path}: {e}")


# ---------------------------------------------------------------------------
# GET /api/hello
# ---------------------------------------------------------------------------

@api_view(['GET'])
def hello(request):
    return Response({"message": "Hello world!"})

import json

def mock_process_campaign_background(campaign_id, user_id):
    """
    Simula el procesamiento de ML usando los datos estáticos de seed_user_3.json.
    """
    import time
    time.sleep(2) # Simular carga
    try:
        campaign = Campaign.objects.get(id=campaign_id)
        user = CustomUser.objects.get(id=user_id)
        
        seed_path = settings.BASE_DIR / 'seed_user_3.json'
        with open(seed_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            
        total_campaign_summary = {}
        for feature in data.get('features', []):
            props = feature.get('properties', {})
            geom = feature.get('geometry', {})
            coords = geom.get('coordinates', [None, None]) if geom else [None, None]
            
            summary = {}
            for d in props.get('detections', []):
                cat = d.get('category')
                summary[cat] = summary.get(cat, 0) + 1
                total_campaign_summary[cat] = total_campaign_summary.get(cat, 0) + 1
                
            filename = props.get('image_name', 'mock.jpg')
            cam_img = CampaignImage.objects.create(
                campaign=campaign,
                filename=filename,
                file_url=f"/api/images/{filename}/",
                latitude=coords[1] if len(coords) > 1 else None,
                longitude=coords[0] if len(coords) > 0 else None,
                altitude=None,
                accuracy=None,
                gps_matched=props.get('gps_matched', True if geom else False),
                captured_timestamp=None,
                detections_summary=summary,
            )
            
            Detection.objects.bulk_create([
                Detection(
                    campaign_image=cam_img,
                    class_id=d.get('class_id', 0),
                    class_name=d.get('category', 'unknown'),
                    score=d.get('score', 1.0),
                    bbox=d.get('bbox', []),
                )
                for d in props.get('detections', [])
            ])
            
        campaign.status = 'completed'
        campaign.save()

        # Enviar mail de notificacion
        from .services import MailSender
        MailSender.send_campaign_completed_email(
            user=user,
            campaign=campaign,
            total_images=len(data.get('features', [])),
            summary_data=total_campaign_summary
        )
        
    except Exception as exc:
        print(f"Error procesando mock: {exc}")
        traceback.print_exc()
        try:
            campaign = Campaign.objects.get(id=campaign_id)
            campaign.status = 'error'
            campaign.save()
        except:
            pass

class MockCampaignListView(APIView):
    """
    POST /api/campaigns/mock/
    Simula la subida y procesamiento de imágenes, forzando el usuario de prueba 
    y usando los datos de seed_user_3.json sin correr ML.
    """
    permission_classes = [] # Permitimos sin token para pruebas fáciles

    def post(self, request):
        # Forzar al usuario Bruno Velazquez
        user = CustomUser.objects.filter(mail='brunovelazquez327@gmail.com').first()
        if not user:
            return Response({'error': 'El usuario brunovelazquez327@gmail.com no existe.'}, status=404)
            
        title = request.POST.get('title', 'Campaña Mock (Desde JSON)')
        description = request.POST.get('description', 'Campaña de prueba generada a partir de seed_user_3.json')
        
        campaign = Campaign.objects.create(
            user=user,
            title=title,
            description=description,
            date=timezone.now(),
            date_uploaded=timezone.now(),
            model_used='mock-json',
            status='processing',
        )
        
        # Lanzar en segundo plano
        thread = threading.Thread(
            target=mock_process_campaign_background,
            args=(campaign.id, user.id)
        )
        thread.start()
        
        return Response({
            'campaign': {
                'id':          campaign.id,
                'title':       campaign.title,
                'status':      campaign.status,
            },
            'message': 'Campaña mock iniciada. Recibirás el correo en breve.',
        }, status=status.HTTP_202_ACCEPTED)


# ---------------------------------------------------------------------------
# GET  /api/campaigns/  → lista todas las campañas
# POST /api/campaigns/  → crea campaña + corre inferencia ML sobre las imágenes
# ---------------------------------------------------------------------------

class CampaignListView(APIView):
    """
    GET: Devuelve la lista de todas las campañas ordenadas por fecha descendente.

    POST: Crea una campaña y ejecuta el modelo de ML sobre las imágenes enviadas.
          Devuelve la campaña creada junto con el GeoJSON de detecciones.

    POST body (multipart/form-data):
        imagenes    – archivo(s) de imagen   (required, múltiple)
        title       – str                    (optional, default: "Nueva Campaña")
        description – str                    (optional)
        date        – YYYY-MM-DD             (optional)
        model_used  – str                    (optional, default: "yolov10x" o "custom:<nombre>.pt")
        gps_log     – archivo TXT/CSV GPS    (optional)
        modelo      – archivo .pt de pesos   (optional, un solo uso; se borra al terminar)
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        # Campañas del usuario
        campaigns = (
            Campaign.objects
            .filter(user=request.user)
            .prefetch_related('images')
            .order_by('-date', 'title')
        )
        serializer = CampaignSerializer(campaigns, many=True)
        return Response({'count': campaigns.count(), 'campaigns': serializer.data})

    def post(self, request):
        imagenes = request.FILES.getlist('imagenes')
        if not imagenes:
            return Response(
                {'error': 'Se debe subir al menos una imagen.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        modelo = request.FILES.get('modelo')
        if modelo:
            validation_error = _validate_model_upload(modelo)
            if validation_error:
                return Response(
                    {'error': validation_error},
                    status=status.HTTP_400_BAD_REQUEST
                )

        title       = request.POST.get('title', '').strip() or 'Nueva Campaña'
        description = request.POST.get('description', '')
        date        = request.POST.get('date') or timezone.now()
        explicit_model_used = request.POST.get('model_used', '').strip()
        if explicit_model_used:
            model_used = explicit_model_used
        elif modelo:
            model_used = f'custom:{Path(modelo.name).name}'
        else:
            model_used = 'yolov10x'
        gps_log     = request.FILES.get('gps_log')

        # Crear campaña con estado 'processing'
        campaign = Campaign.objects.create(
            user=request.user,
            title=title,
            description=description,
            date=date,
            date_uploaded=timezone.now(),
            model_used=model_used,
            status='processing',
        )

        tmpdir_path = None
        img_paths = []
        try:
            # Directorio temporal solo para archivos efímeros (gps_log y modelo .pt)
            gps_log_path = None
            model_path = None
            if gps_log or modelo:
                tmpdir_path = tempfile.mkdtemp()
                tmp = Path(tmpdir_path)

                if gps_log:
                    gps_log_path = str(tmp / Path(gps_log.name).name)
                    with open(gps_log_path, 'wb') as f:
                        for chunk in gps_log.chunks():
                            f.write(chunk)

                if modelo:
                    model_path = str(tmp / 'custom_model.pt')
                    with open(model_path, 'wb') as f:
                        for chunk in modelo.chunks():
                            f.write(chunk)

            # Persistir imágenes en data/images/ antes de lanzar la detección
            images_dir = Path(settings.BASE_DIR) / 'data' / 'images'
            images_dir.mkdir(parents=True, exist_ok=True)
            used_names = set()
            for upload in imagenes:
                safe_name = Path(upload.name).name or 'image.jpg'
                stored_name = f'c{campaign.id}_{safe_name}'
                if stored_name in used_names:
                    stem, suffix = Path(safe_name).stem, Path(safe_name).suffix
                    idx = 1
                    while f'c{campaign.id}_{stem}_{idx}{suffix}' in used_names:
                        idx += 1
                    stored_name = f'c{campaign.id}_{stem}_{idx}{suffix}'
                used_names.add(stored_name)

                dest = images_dir / stored_name
                with open(dest, 'wb') as f:
                    for chunk in upload.chunks():
                        f.write(chunk)
                img_paths.append(str(dest))

            # Lanzar proceso en segundo plano
            thread = threading.Thread(
                target=process_campaign_background,
                args=(campaign.id, tmpdir_path, gps_log_path, img_paths, request.user.id, model_path)
            )
            thread.start()

        except Exception as exc:
            if tmpdir_path:
                shutil.rmtree(tmpdir_path, ignore_errors=True)
            for p in img_paths:
                try:
                    os.remove(p)
                except OSError:
                    pass
            campaign.status = 'error'
            campaign.save()
            return Response({'error': str(exc)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        return Response({
            'campaign': {
                'id':           campaign.id,
                'title':        campaign.title,
                'status':       campaign.status,
                'image_count':  len(imagenes),
                'model_used':   campaign.model_used,
                'custom_model': bool(modelo),
            },
            'message': 'La campaña está siendo procesada en segundo plano.',
        }, status=status.HTTP_202_ACCEPTED)


# ---------------------------------------------------------------------------
# GET    /api/campaigns/<campaign_id>/ → GeoJSON FeatureCollection
# DELETE /api/campaigns/<campaign_id>/ → soft delete (solo completed o error)
# ---------------------------------------------------------------------------

_DELETABLE_STATUSES = {'completed', 'error'}


def _soft_delete_campaign(campaign):
    if campaign.status not in _DELETABLE_STATUSES:
        return Response(
            {
                'error': (
                    f"No se puede eliminar una campaña en estado '{campaign.status}'. "
                    "Solo se pueden eliminar campañas en estado 'completed' o 'error'."
                )
            },
            status=status.HTTP_409_CONFLICT,
        )

    campaign.soft_delete()
    return Response(
        {
            'deleted_campaign_id': campaign.id,
            'title': campaign.title,
            'deleted_at': campaign.deleted_at.isoformat(),
            'message': 'Campaña eliminada correctamente.',
        },
        status=status.HTTP_200_OK,
    )


@api_view(['GET', 'DELETE'])
@permission_classes([IsAuthenticated])
def campaign_detail_view(request, campaign_id):
    """
    GET: Devuelve las detecciones de una campaña estructuradas como GeoJSON
    FeatureCollection, compatible con Leaflet/OpenStreetMap.

    DELETE: Realiza eliminación lógica (soft delete) de la campaña si pertenece
    al usuario autenticado y está en estado 'completed' o 'error'.
    """
    campaign = Campaign.objects.filter(id=campaign_id).first()
    if not campaign:
        return Response({'error': f'Campaña {campaign_id} no encontrada.'}, status=status.HTTP_404_NOT_FOUND)

    # Validar permisos: solo el dueño de la campaña
    if campaign.user != request.user:
        return Response({'error': 'No tienes permiso para acceder a esta campaña.'}, status=status.HTTP_403_FORBIDDEN)

    if request.method == 'DELETE':
        return _soft_delete_campaign(campaign)

    features = []
    images = (
        CampaignImage.objects
        .filter(campaign=campaign)
        .prefetch_related('detections')
    )

    for img in images:
        dets = [
            {
                "id": d.id,
                "class_id": d.class_id,
                "category": d.class_name,
                "score": d.score,
                "bbox": d.bbox
            }
            for d in img.detections.all()
        ]

        base_img_url = request.build_absolute_uri(f'/api/images/{img.filename}/')
        feature = {
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [img.longitude, img.latitude]
            },
            "properties": {
                "image_id": img.id,
                "image_name": img.filename,
                "file_url": f"{base_img_url}?res=orig",
                "thumbnail_url": f"{base_img_url}?res=thumb",
                "total_detections": len(dets),
                "model_name": campaign.model_used,
                "summary": img.detections_summary,
                "gps": {
                    "latitude": img.latitude,
                    "longitude": img.longitude,
                    "altitude": img.altitude,
                    "accuracy": img.accuracy,
                    "timestamp": img.captured_timestamp.strftime('%Y-%m-%d %H:%M:%S') if img.captured_timestamp else None
                },
                "gps_matched": img.gps_matched,
                "detections": dets
            }
        }
        features.append(feature)

    return Response({
        "type": "FeatureCollection",
        "features": features
    })


# ---------------------------------------------------------------------------
# GET /api/images/<filename>/
# ---------------------------------------------------------------------------

@api_view(['GET'])
@permission_classes([AllowAny])
def serve_image_view(request, filename):
    """
    Sirve la imagen desde data/images/ o desde Supabase Storage si no está en local.
    Genera thumbnails al vuelo en memoria cuando se pide ?res=thumb.
    """
    # 1. Validar que la imagen exista
    # Nota: Quitamos la validación de usuario (campaign__user=request.user) para permitir
    # que las etiquetas <img> (sin token) puedan cargar la imagen (es un compromiso común en prototipos).
    img_obj = CampaignImage.objects.filter(
        filename=filename,
        campaign__deleted_at__isnull=True,
    ).first()
    if not img_obj:
        raise Http404("Imagen no encontrada.")

    res = request.GET.get('res', 'orig')
    image_path = os.path.join(settings.BASE_DIR, 'data', 'images', filename)

    # 2. Si existe localmente
    if os.path.exists(image_path):
        if res == 'thumb':
            try:
                with Image.open(image_path) as img:
                    img.thumbnail((400, 400))
                    buffer = BytesIO()
                    img.save(buffer, format='JPEG', quality=80)
                    return HttpResponse(buffer.getvalue(), content_type='image/jpeg')
            except Exception:
                pass
        with open(image_path, 'rb') as f:
            return HttpResponse(f.read(), content_type='image/jpeg')

    # 3. Si no existe en local, buscar en Supabase Storage
    if img_obj.file_url:
        if res == 'thumb':
            try:
                req = urllib.request.urlopen(img_obj.file_url)
                img_bytes = req.read()
                with Image.open(BytesIO(img_bytes)) as img:
                    img.thumbnail((400, 400))
                    buffer = BytesIO()
                    img.save(buffer, format='JPEG', quality=80)
                    return HttpResponse(buffer.getvalue(), content_type='image/jpeg')
            except Exception:
                pass
        # Si piden original y está en nube, redirigir directo al Storage
        return HttpResponseRedirect(img_obj.file_url)

    raise Http404("Imagen no encontrada ni en local ni en Supabase Storage")


# ---------------------------------------------------------------------------
# PUT /api/images/<image_id>/detections/
# ---------------------------------------------------------------------------

@api_view(['PUT'])
@permission_classes([IsAuthenticated, CanEditDetections])
def bulk_replace_detections_view(request, image_id):
    """
    Reemplaza masivamente todas las detecciones de una imagen.

    Recibe el estado final de las detecciones (el arreglo completo tal cual
    lo tiene el editor del frontend), borra las viejas, crea las nuevas en bulk
    y recalcula el detections_summary de la imagen.

    PUT body (JSON):
        [
            {"category": "Ballena", "score": 0.95, "bbox": [10, 20, 100, 200]},
            {"category": "Lobo", "score": 1.0, "bbox": [15, 30, 40, 50]}
        ]
    """
    img = CampaignImage.objects.filter(
        id=image_id,
        campaign__deleted_at__isnull=True,
    ).first()
    if not img:
        return Response(
            {'error': f'Imagen con ID {image_id} no encontrada en la base de datos.'},
            status=status.HTTP_404_NOT_FOUND
        )

    new_detections_data = request.data
    if not isinstance(new_detections_data, list):
        return Response(
            {'error': 'El body debe ser un arreglo JSON de detecciones.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    with transaction.atomic():
        # 1. Borrar todas las detecciones viejas de esta imagen
        Detection.objects.filter(campaign_image=img).delete()

        # 2. Crear las nuevas en bulk
        to_create = []
        summary = {}
        for d in new_detections_data:
            cat = d.get('category', 'unknown')
            to_create.append(Detection(
                campaign_image=img,
                class_id=0,
                class_name=cat,
                score=d.get('score', 1.0),
                bbox=d.get('bbox', []),
            ))
            summary[cat] = summary.get(cat, 0) + 1

        Detection.objects.bulk_create(to_create)

        # 3. Actualizar el resumen de la imagen
        img.detections_summary = summary
        img.save(update_fields=['detections_summary'])

    return Response({
        'image_id': image_id,
        'image_name': img.filename,
        'total_detections': len(to_create),
        'summary': summary,
    })


# ---------------------------------------------------------------------------
# PUT /api/images/<image_id>/location/
# ---------------------------------------------------------------------------

@api_view(['PUT'])
@permission_classes([IsAuthenticated, IsIPForImage])
def update_image_location_view(request, image_id):
    """
    Actualiza las coordenadas GPS de una imagen.
    
    PUT body (JSON):
        {
            "latitude": -42.123,
            "longitude": -64.456
        }
    """
    img = CampaignImage.objects.filter(
        id=image_id,
        campaign__deleted_at__isnull=True,
    ).first()
    if not img:
        return Response(
            {'error': f'Imagen con ID {image_id} no encontrada.'},
            status=status.HTTP_404_NOT_FOUND
        )

    lat = request.data.get('latitude')
    lon = request.data.get('longitude')

    if lat is None or lon is None:
        return Response(
            {'error': 'Se requieren latitude y longitude en el body.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        img.latitude = float(lat)
        img.longitude = float(lon)
        img.save(update_fields=['latitude', 'longitude'])
    except ValueError:
        return Response(
            {'error': 'Las coordenadas deben ser números válidos.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    return Response({
        'image_id': image_id,
        'image_name': img.filename,
        'latitude': img.latitude,
        'longitude': img.longitude,
        'status': 'ok'
    })


# ---------------------------------------------------------------------------
# GET/POST /api/overpass/
# ---------------------------------------------------------------------------

class OverpassProxyView(APIView):
    """
    Proxy server-side para Overpass API (OpenStreetMap).
    Evita CORS y bloqueos de datacenter que sufren los fetches directos del navegador.
    Acepta POST con body 'data=<query>' o GET con ?data=<query>.

    Usa múltiples servidores públicos de Overpass con fallback automático para
    mitigar el rate-limiting y caídas eventuales del servidor principal.
    """

    # Servidores públicos de Overpass en orden de preferencia
    OVERPASS_SERVERS = [
        'https://overpass-api.de/api/interpreter',
        'https://overpass.kumi.systems/api/interpreter',
        'https://maps.mail.ru/osm/tools/overpass/api/interpreter',
    ]

    def get(self, request):
        return self._proxy(request)

    def post(self, request):
        return self._proxy(request)

    def _proxy(self, request):
        import urllib.parse

        if request.method == 'POST':
            body = request.body
        else:
            query = request.GET.get('data', '')
            body = urllib.parse.urlencode({'data': query}).encode('utf-8')

        last_error = None
        for overpass_url in self.OVERPASS_SERVERS:
            req = urllib.request.Request(
                overpass_url,
                data=body,
                method='POST',
                headers={
                    'Content-Type': 'application/x-www-form-urlencoded',
                    'User-Agent': 'ProyectoFinal/1.0 (university project)',
                    'Accept': 'application/json',
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=40) as resp:
                    data = resp.read()
                    content_type = resp.headers.get('Content-Type', 'application/json')
                response = HttpResponse(data, content_type=content_type)
                response['Access-Control-Allow-Origin'] = '*'
                return response
            except Exception as e:
                last_error = e
                continue  # Intentar con el siguiente servidor

        return Response(
            {'error': f'Todos los servidores Overpass fallaron. Último error: {last_error}'},
            status=status.HTTP_502_BAD_GATEWAY
        )