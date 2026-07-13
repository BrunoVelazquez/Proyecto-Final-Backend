"""
JWT utilities for the users app.

Usage
-----
# Generate tokens on login / register:
    tokens = generate_tokens(user)
    # → {'access_token': '...', 'token_type': 'Bearer'}

# Protect a view with the decorator:
    from users.jwt_utils import jwt_required

    @jwt_required
    def my_view(request):
        # request.jwt_user is the authenticated User instance
        return JsonResponse({'email': request.jwt_user.email})
"""

import datetime
import functools
import jwt
from django.conf import settings
from django.http import JsonResponse


# ---------------------------------------------------------------------------
# Token generation
# ---------------------------------------------------------------------------

def generate_tokens(user) -> dict:
    """
    Create a signed JWT access token for *user*.

    Payload claims:
        sub  – user primary key (str)
        email – user email
        name  – user display name
        iat  – issued-at  (UTC)
        exp  – expiry     (UTC, 15 minutes by default)
    """
    now = datetime.datetime.now(datetime.timezone.utc)
    lifetime = getattr(settings, 'JWT_ACCESS_TOKEN_LIFETIME', 60 * 15)  # seconds

    payload = {
        'sub':   str(user.pk),
        'email': user.email,
        'name':  user.name,
        'iat':   now,
        'exp':   now + datetime.timedelta(seconds=lifetime),
    }

    access_token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    return {
        'access_token': access_token,
        'token_type':   'Bearer',
    }


# ---------------------------------------------------------------------------
# Token decoding
# ---------------------------------------------------------------------------

def decode_token(token: str) -> dict:
    """
    Decode and validate a JWT access token.

    Returns the payload dict on success.
    Raises jwt.ExpiredSignatureError or jwt.InvalidTokenError on failure.
    """
    return jwt.decode(
        token,
        settings.JWT_SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
    )


# ---------------------------------------------------------------------------
# Decorator: @jwt_required
# ---------------------------------------------------------------------------

def jwt_required(view_func):
    """
    View decorator that enforces JWT authentication.

    Reads the token from the 'Authorization: Bearer <token>' header.
    On success, injects `request.jwt_user` (the User model instance).
    On failure, returns a 401 JSON response.

    Example
    -------
        @jwt_required
        def protected_view(request):
            return JsonResponse({'email': request.jwt_user.email})
    """
    @functools.wraps(view_func)
    def wrapper(request, *args, **kwargs):
        auth_header = request.META.get('HTTP_AUTHORIZATION', '')

        if not auth_header.startswith('Bearer '):
            return JsonResponse(
                {'error': 'Authorization header missing or malformed. Use: Bearer <token>'},
                status=401,
            )

        token = auth_header.split(' ', 1)[1].strip()

        try:
            payload = decode_token(token)
        except jwt.ExpiredSignatureError:
            return JsonResponse({'error': 'Token has expired.'}, status=401)
        except jwt.InvalidTokenError as exc:
            return JsonResponse({'error': f'Invalid token: {exc}'}, status=401)

        # Lazy import to avoid circular dependency
        from users.models import User

        try:
            user = User.objects.get(pk=payload['sub'])
        except User.DoesNotExist:
            return JsonResponse({'error': 'User not found.'}, status=401)

        if not user.is_active:
            return JsonResponse({'error': 'User account is disabled.'}, status=403)

        request.jwt_user = user
        return view_func(request, *args, **kwargs)

    return wrapper
