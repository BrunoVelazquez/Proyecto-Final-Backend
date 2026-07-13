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
# Helper
# ---------------------------------------------------------------------------

def _cors_preflight():
    response = JsonResponse({}, status=204)
    response['Access-Control-Allow-Origin'] = '*'
    response['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS'
    response['Access-Control-Allow-Headers'] = 'Content-Type, Authorization'
    return response
