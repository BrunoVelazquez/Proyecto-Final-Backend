import jwt
from datetime import datetime, timedelta
from django.conf import settings
from rest_framework import authentication
from rest_framework import exceptions
from .models import User

# Clave secreta para firmar los JWT
JWT_SECRET = settings.SECRET_KEY
# Algoritmo de encriptación
JWT_ALGORITHM = 'HS256'
# Tiempo de expiración del token (ej: 7 días)
JWT_EXP_DAYS = 7

def generate_jwt_token(user):
    """
    Genera un token JWT para un usuario.
    """
    payload = {
        'user_id': user.id,
        'exp': datetime.utcnow() + timedelta(days=JWT_EXP_DAYS),
        'iat': datetime.utcnow()
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


class CustomJWTAuthentication(authentication.BaseAuthentication):
    """
    Autenticación personalizada usando JWT.
    Espera un header: "Authorization: Bearer <token>"
    """
    def authenticate(self, request):
        auth_header = request.headers.get('Authorization')
        if not auth_header:
            return None # No hay token, DRF pasará al siguiente auth class o lanzará 401 si no hay ninguno.

        # Verifica el formato del header
        parts = auth_header.split()
        if parts[0] != 'Bearer' or len(parts) != 2:
            raise exceptions.AuthenticationFailed('El header de Authorization debe ser "Bearer <token>"')

        token = parts[1]

        try:
            payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        except jwt.ExpiredSignatureError:
            raise exceptions.AuthenticationFailed('El token ha expirado')
        except jwt.InvalidTokenError:
            raise exceptions.AuthenticationFailed('Token inválido')

        # Buscar al usuario
        user_id = payload.get('user_id')
        user = User.objects.filter(id=user_id).first()

        if not user:
            raise exceptions.AuthenticationFailed('Usuario no encontrado')

        # Devuelve una tupla (user, auth)
        return (user, token)
