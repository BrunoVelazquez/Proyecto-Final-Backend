import json
import os
import urllib.request
from io import BytesIO
from PIL import Image
from django.conf import settings
from django.http import JsonResponse, HttpResponse, HttpResponseRedirect, Http404
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt
from .models import Campaign, CampaignImage

def geojson_db_view(request):
    """
    Devuelve toda la base de datos estructurada como GeoJSON FeatureCollection
    (mismo formato que geojson_example.json).
    """
    features = []
    images = CampaignImage.objects.select_related('campaign').prefetch_related('detections').all()

    for img in images:
        dets = [
            {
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
                "model_name": img.campaign.model_used if img.campaign else "ground_truth",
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

    collection = {
        "type": "FeatureCollection",
        "features": features
    }
    response = JsonResponse(collection)
    response["Access-Control-Allow-Origin"] = "*"
    response["Access-Control-Allow-Methods"] = "GET, OPTIONS"
    response["Access-Control-Allow-Headers"] = "Content-Type"
    return response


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

    # 2. Si no existe en local (ej. en producción o ignorado en git), buscar en Supabase Storage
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
            except Exception as e:
                pass
        # Si piden original y está en nube, redirigir directo al Storage para no saturar la RAM
        return HttpResponseRedirect(img_obj.file_url)

    raise Http404("Imagen no encontrada ni en local ni en Supabase Storage")


def image_urls_view(request, filename):
    """
    Devuelve un JSON con las URLs de resolución original y thumbnail.
    """
    img = CampaignImage.objects.filter(filename=filename).first()
    supabase_url = img.file_url if img and img.file_url and 'supabase.co' in img.file_url else None
    thumb_url = supabase_url.replace('/images/', '/images/thumbs/') if supabase_url else None

    base_url = request.build_absolute_uri(f'/api/db/imagenes/{filename}/')
    return JsonResponse({
        "image_name": filename,
        "original_url": supabase_url or f"{base_url}?res=orig",
        "thumbnail_url": thumb_url or f"{base_url}?res=thumb",
        "cloud_url": supabase_url
    })


@csrf_exempt
def overpass_proxy_view(request):
    """
    Proxy server-side para Overpass API (OpenStreetMap).
    Evita CORS y bloqueos de datacenter que sufren los fetches directos del navegador.
    Acepta POST con body 'data=<query>' o GET con ?data=<query>.
    """
    import urllib.parse

    if request.method == 'OPTIONS':
        response = HttpResponse()
        response['Access-Control-Allow-Origin'] = '*'
        response['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS'
        response['Access-Control-Allow-Headers'] = 'Content-Type'
        return response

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
        return JsonResponse({'error': str(e)}, status=502)

    response = HttpResponse(data, content_type=content_type)
    response['Access-Control-Allow-Origin'] = '*'
    return response


# ---------------------------------------------------------------------------
# GET /api/campaigns/   → lista todas las campañas
# POST /api/campaigns/  → crea una nueva campaña
# ---------------------------------------------------------------------------

@csrf_exempt
@require_http_methods(['GET', 'POST'])
def campaigns_list_view(request):
    """
    GET: Return a list of all campaigns.
    POST: Create a new campaign.

    POST body (JSON):
        {
            "title": "Mi Censo 2024",          ← required
            "description": "...",              ← optional
            "date": "2024-05-10",              ← optional (YYYY-MM-DD)
            "model_used": "yolov8"             ← optional, default: ground_truth
        }

    GET Response 200:
        { "count": 2, "campaigns": [...] }

    POST Response 201:
        { "campaign": { "id": 3, "title": "...", ... } }
    """
    if request.method == 'GET':
        campaigns = (
            Campaign.objects
            .prefetch_related('images')
            .order_by('-date', 'title')
        )
        data = [
            {
                'id':          c.id,
                'title':       c.title,
                'description': c.description,
                'status':      c.status,
                'date':        c.date.isoformat() if c.date else None,
                'date_uploaded': c.date_uploaded.isoformat() if c.date_uploaded else None,
                'model_used':  c.model_used,
                'image_count': c.images.count(),
            }
            for c in campaigns
        ]
        return JsonResponse({'count': len(data), 'campaigns': data})

    # POST — crear nueva campaña
    try:
        body = json.loads(request.body)
    except (json.JSONDecodeError, ValueError):
        return JsonResponse({'error': 'Request body must be valid JSON.'}, status=400)

    title = body.get('title', '').strip()
    if not title:
        return JsonResponse({'error': 'El campo "title" es obligatorio.'}, status=400)

    from django.utils import timezone
    campaign = Campaign.objects.create(
        title=title,
        description=body.get('description', ''),
        date=body.get('date') or None,
        date_uploaded=timezone.now(),
        model_used=body.get('model_used', 'ground_truth'),
        status='processing',
    )

    return JsonResponse({
        'campaign': {
            'id':          campaign.id,
            'title':       campaign.title,
            'description': campaign.description,
            'status':      campaign.status,
            'date':        campaign.date.isoformat() if campaign.date else None,
            'date_uploaded': campaign.date_uploaded.isoformat() if campaign.date_uploaded else None,
            'model_used':  campaign.model_used,
            'image_count': 0,
        }
    }, status=201)


def hello(request):
    return HttpResponse("Hello world")