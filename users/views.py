from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .authentication import generate_jwt_token
from .models import User


# ---------------------------------------------------------------------------
# POST /api/login/
# ---------------------------------------------------------------------------

@api_view(['POST'])
@permission_classes([AllowAny])
def login_view(request):
    """
    Endpoint para iniciar sesión y obtener un token JWT.
    Body:
    {
        "mail": "usuario@ejemplo.com",
        "password": "mypassword"
    }
    """
    mail = request.data.get('mail')
    password = request.data.get('password')

    if not mail or not password:
        return Response({'error': 'Se requieren mail y password'}, status=status.HTTP_400_BAD_REQUEST)

    user = User.objects.filter(mail=mail).first()
    if not user:
        return Response({'error': 'Credenciales inválidas'}, status=status.HTTP_401_UNAUTHORIZED)

    if not user.check_password(password):
        return Response({'error': 'Credenciales inválidas'}, status=status.HTTP_401_UNAUTHORIZED)

    # Generar token JWT
    token = generate_jwt_token(user)

    return Response({
        'token': token,
        'user': {
            'id': user.id,
            'nombre': user.nombre,
            'mail': user.mail
        }
    })
