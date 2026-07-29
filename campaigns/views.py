import os
import tempfile
import urllib.request
from io import BytesIO
from pathlib import Path

from PIL import Image
from django.conf import settings
from django.http import HttpResponse, HttpResponseRedirect, Http404
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Campaign, CampaignImage, Detection
from .serializers import CampaignSerializer, CampaignCreateSerializer
from inference import run_campaign


# ---------------------------------------------------------------------------
# GET /api/hello
# ---------------------------------------------------------------------------

@api_view(['GET'])
def hello(request):
    return Response({"message": "Hello world!"})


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
        model_used  – str                    (optional, default: "yolov8")
        gps_log     – archivo TXT/CSV GPS    (optional)
    """

    def get(self, request):
        campaigns = (
            Campaign.objects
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

        title       = request.POST.get('title', '').strip() or 'Nueva Campaña'
        description = request.POST.get('description', '')
        date        = request.POST.get('date') or None
        model_used  = request.POST.get('model_used', 'yolov8')
        gps_log     = request.FILES.get('gps_log')

        # Crear campaña con estado 'processing'
        campaign = Campaign.objects.create(
            title=title,
            description=description,
            date=date,
            date_uploaded=timezone.now(),
            model_used=model_used,
            status='processing',
        )

        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                tmp = Path(tmpdir)

                # Guardar GPS log si se adjuntó
                gps_log_path = None
                if gps_log:
                    gps_log_path = str(tmp / gps_log.name)
                    with open(gps_log_path, 'wb') as f:
                        for chunk in gps_log.chunks():
                            f.write(chunk)

                # Guardar imágenes temporalmente
                img_paths = []
                for upload in imagenes:
                    p = tmp / upload.name
                    with open(p, 'wb') as f:
                        for chunk in upload.chunks():
                            f.write(chunk)
                    img_paths.append(str(p))

                # Delegar inferencia al módulo ML
                results = run_campaign(img_paths, gps_log_path)

            # Persistir resultados en la base de datos
            geojson_features = []
            for r in results:
                tp = r['track_point']

                summary = {}
                for d in r['detections']:
                    summary[d.category] = summary.get(d.category, 0) + 1

                cam_img = CampaignImage.objects.create(
                    campaign=campaign,
                    filename=r['image_name'],
                    file_url='',
                    latitude=tp['latitude']   if tp else None,
                    longitude=tp['longitude'] if tp else None,
                    altitude=tp['altitude']   if tp else None,
                    captured_timestamp=tp['timestamp'] if tp and tp.get('timestamp') else None,
                    detections_summary=summary,
                )

                Detection.objects.bulk_create([
                    Detection(
                        campaign_image=cam_img,
                        class_id=0,
                        class_name=d.category,
                        score=d.score,
                        bbox=d.bbox,
                    )
                    for d in r['detections']
                ])

                geojson_features.append({
                    'type': 'Feature',
                    'geometry': {
                        'type': 'Point',
                        'coordinates': [tp['longitude'], tp['latitude']]
                    } if tp else None,
                    'properties': {
                        'image_name':       r['image_name'],
                        'total_detections': r['total_detections'],
                        'model_name':       r['model_name'],
                        'detections':       [d.to_dict() for d in r['detections']],
                        'summary':          summary,
                        'gps':              tp,
                        'gps_matched':      tp is not None,
                    },
                })

            campaign.status = 'completed'
            campaign.save()

        except Exception as exc:
            campaign.status = 'error'
            campaign.save()
            return Response({'error': str(exc)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        return Response({
            'campaign': {
                'id':          campaign.id,
                'title':       campaign.title,
                'status':      campaign.status,
                'image_count': len(results),
            },
            'geojson': {'type': 'FeatureCollection', 'features': geojson_features},
        }, status=status.HTTP_201_CREATED)


# ---------------------------------------------------------------------------
# GET /api/campaigns/<campaign_id>/
# ---------------------------------------------------------------------------

@api_view(['GET'])
def campaign_detail_view(request, campaign_id):
    """
    Devuelve las detecciones de una campaña estructuradas como GeoJSON FeatureCollection,
    compatible con Leaflet/OpenStreetMap.
    Devuelve 404 si la campaña no existe.
    """
    campaign = Campaign.objects.filter(id=campaign_id).first()
    if not campaign:
        return Response({'error': f'Campaña {campaign_id} no encontrada.'}, status=status.HTTP_404_NOT_FOUND)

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
                "category": d.class_name,
                "score": d.score,
                "bbox": d.bbox
            }
            for d in img.detections.all()
        ]

        base_img_url = request.build_absolute_uri(f'/api/db/imagenes/{img.filename}/')
        feature = {
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [img.longitude, img.latitude]
            },
            "properties": {
                "image_name": img.filename,
                "file_url": f"{base_img_url}?res=orig",
                "thumbnail_url": f"{base_img_url}?res=thumb",
                "cloud_url": img.file_url,
                "total_detections": len(dets),
                "model_name": campaign.model_used,
                "detections": dets,
                "summary": img.detections_summary,
                "gps": {
                    "latitude": img.latitude,
                    "longitude": img.longitude,
                    "altitude": img.altitude,
                    "accuracy": 2.6,
                    "timestamp": img.captured_timestamp.strftime('%Y-%m-%d %H:%M:%S') if img.captured_timestamp else None
                },
                "gps_matched": True
            }
        }
        features.append(feature)

    return Response({
        "type": "FeatureCollection",
        "features": features
    })


# ---------------------------------------------------------------------------
# GET /api/db/imagenes/<filename>/
# ---------------------------------------------------------------------------

@api_view(['GET'])
def serve_image_view(request, filename):
    """
    Sirve la imagen desde data/images/ o desde Supabase Storage si no está en local.
    Genera thumbnails al vuelo en memoria cuando se pide ?res=thumb.
    """
    res = request.GET.get('res', 'orig')
    image_path = os.path.join(settings.BASE_DIR, 'data', 'images', filename)

    # 1. Si existe localmente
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

    # 2. Si no existe en local, buscar en Supabase Storage
    img_obj = CampaignImage.objects.filter(filename=filename).first()
    if img_obj and img_obj.file_url:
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
# GET /api/db/imagenes/<filename>/urls/
# ---------------------------------------------------------------------------

@api_view(['GET'])
def image_urls_view(request, filename):
    """
    Devuelve un JSON con las URLs de resolución original y thumbnail.
    """
    img = CampaignImage.objects.filter(filename=filename).first()
    supabase_url = img.file_url if img and img.file_url and 'supabase.co' in img.file_url else None
    thumb_url = supabase_url.replace('/images/', '/images/thumbs/') if supabase_url else None

    base_url = request.build_absolute_uri(f'/api/db/imagenes/{filename}/')
    return Response({
        "image_name": filename,
        "original_url": supabase_url or f"{base_url}?res=orig",
        "thumbnail_url": thumb_url or f"{base_url}?res=thumb",
        "cloud_url": supabase_url
    })


# ---------------------------------------------------------------------------
# GET/POST /api/overpass/
# ---------------------------------------------------------------------------

class OverpassProxyView(APIView):
    """
    Proxy server-side para Overpass API (OpenStreetMap).
    Evita CORS y bloqueos de datacenter que sufren los fetches directos del navegador.
    Acepta POST con body 'data=<query>' o GET con ?data=<query>.
    """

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

        overpass_url = 'https://overpass-api.de/api/interpreter'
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
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = resp.read()
                content_type = resp.headers.get('Content-Type', 'application/json')
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_502_BAD_GATEWAY)

        response = HttpResponse(data, content_type=content_type)
        response['Access-Control-Allow-Origin'] = '*'
        return response