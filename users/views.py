import json

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from .models import User
from .serializers import validate_register_payload, validate_login_payload, user_to_dict
from .jwt_utils import generate_tokens, jwt_required


# ---------------------------------------------------------------------------
# POST /api/auth/register
# ---------------------------------------------------------------------------

@csrf_exempt
@require_http_methods(['POST', 'OPTIONS'])
def register_view(request):
    """
    Register a new user.

    Request body (JSON):
        { "name": "Bruno", "email": "bruno@example.com", "password": "Secret123!" }

    Response 201:
        { "user": {...}, "access_token": "...", "token_type": "Bearer" }
    """
    if request.method == 'OPTIONS':
        return _cors_preflight()

    try:
        data = json.loads(request.body)
    except (json.JSONDecodeError, ValueError):
        return JsonResponse({'error': 'Request body must be valid JSON.'}, status=400)

    errors = validate_register_payload(data)
    if errors:
        return JsonResponse({'errors': errors}, status=400)

    email = data['email'].strip().lower()

    if User.objects.filter(email=email).exists():
        return JsonResponse({'error': 'A user with this email already exists.'}, status=409)

    user = User.objects.create_user(
        email=email,
        name=data['name'].strip(),
        password=data['password'],
    )

    tokens = generate_tokens(user)

    return JsonResponse(
        {'user': user_to_dict(user), **tokens},
        status=201,
    )


# ---------------------------------------------------------------------------
# POST /api/auth/login
# ---------------------------------------------------------------------------

@csrf_exempt
@require_http_methods(['POST', 'OPTIONS'])
def login_view(request):
    """
    Authenticate an existing user and return a JWT access token.

    Request body (JSON):
        { "email": "bruno@example.com", "password": "Secret123!" }

    Response 200:
        { "user": {...}, "access_token": "...", "token_type": "Bearer" }
    """
    if request.method == 'OPTIONS':
        return _cors_preflight()

    try:
        data = json.loads(request.body)
    except (json.JSONDecodeError, ValueError):
        return JsonResponse({'error': 'Request body must be valid JSON.'}, status=400)

    errors = validate_login_payload(data)
    if errors:
        return JsonResponse({'errors': errors}, status=400)

    email = data['email'].strip().lower()

    try:
        user = User.objects.get(email=email)
    except User.DoesNotExist:
        # Generic error to avoid user enumeration
        return JsonResponse({'error': 'Invalid credentials.'}, status=401)

    if not user.check_password(data['password']):
        return JsonResponse({'error': 'Invalid credentials.'}, status=401)

    if not user.is_active:
        return JsonResponse({'error': 'User account is disabled.'}, status=403)

    tokens = generate_tokens(user)

    return JsonResponse({'user': user_to_dict(user), **tokens})


# ---------------------------------------------------------------------------
# GET /api/auth/me   (protected)
# ---------------------------------------------------------------------------

@jwt_required
@require_http_methods(['GET', 'OPTIONS'])
def me_view(request):
    """
    Return the profile of the currently authenticated user.

    Requires: Authorization: Bearer <access_token>

    Response 200:
        { "user": { "id": 1, "name": "Bruno", "email": "...", ... } }
    """
    return JsonResponse({'user': user_to_dict(request.jwt_user)})


# ---------------------------------------------------------------------------
# POST /api/auth/test-email   (protected)
# ---------------------------------------------------------------------------

@csrf_exempt
@require_http_methods(['POST', 'GET', 'OPTIONS'])
def test_email_view(request):
    """
    POST/GET /api/auth/test-email

    Envía un correo de prueba para verificar la configuración SMTP.
    No requiere autenticación — solo para desarrollo/debugging.
    """
    if request.method == 'OPTIONS':
        return _cors_preflight()

    import asyncio
    from email_service import send_analysis_complete_email

    # Destinatario de prueba: se puede pasar ?to=... como query param, o usa EMAIL_HOST_USER del .env
    import os
    recipient_email = request.GET.get('to') or os.environ.get('EMAIL_HOST_USER', '')
    recipient_name  = request.GET.get('name') or 'Usuario de Prueba'

    if not recipient_email:
        return JsonResponse({'ok': False, 'error': 'No se encontró destinatario. Pasá ?to=tu@correo.com en la URL.'}, status=400)

    # Resultados de prueba simulando la estructura real de la inferencia
    dummy_results = [
        {
            'image_name': 'IMG_001.jpg',
            'model_name': 'YOLOv8-Test',
            'total_detections': 3,
            'track_point': {
                'latitude': -38.713862,
                'longitude': -62.263390,
                'altitude': 25.4,
                'accuracy': 3.1,
                'timestamp': '2026-07-20 13:42:11',
            },
            'detections': [
                {'category': 'plástico', 'score': 0.87, 'bbox': [120, 340, 280, 490]},
                {'category': 'madera',   'score': 0.73, 'bbox': [400, 210, 530, 360]},
                {'category': 'metal',    'score': 0.91, 'bbox': [600, 150, 720, 300]},
            ],
        },
        {
            'image_name': 'IMG_002.jpg',
            'model_name': 'YOLOv8-Test',
            'total_detections': 2,
            'track_point': {
                'latitude': -38.714100,
                'longitude': -62.263750,
                'altitude': 26.1,
                'accuracy': 2.8,
                'timestamp': '2026-07-20 13:42:25',
            },
            'detections': [
                {'category': 'plástico', 'score': 0.95, 'bbox': [80, 200, 220, 380]},
                {'category': 'plástico', 'score': 0.62, 'bbox': [340, 290, 460, 420]},
            ],
        },
        {
            'image_name': 'IMG_003.jpg',
            'model_name': 'YOLOv8-Test',
            'total_detections': 0,
            'track_point': None,
            'detections': [],
        },
    ]

    try:
        asyncio.run(
            send_analysis_complete_email(
                recipient_email=recipient_email,
                recipient_name=recipient_name,
                results=dummy_results,
                model_name='YOLOv8-Test',
            )
        )
        return JsonResponse({
            'ok': True,
            'message': f'Correo de prueba enviado exitosamente a {recipient_email}.',
        })
    except Exception as exc:
        return JsonResponse({'ok': False, 'error': str(exc)}, status=500)



# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _cors_preflight():
    response = JsonResponse({}, status=204)
    response['Access-Control-Allow-Origin'] = '*'
    response['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS'
    response['Access-Control-Allow-Headers'] = 'Content-Type, Authorization'
    return response
