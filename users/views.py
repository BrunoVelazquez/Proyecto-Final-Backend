from django.conf import settings
from django.utils import timezone
from django.core.mail import send_mail
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .authentication import generate_jwt_token
from .models import User, GrupoInvestigacion, MembresiaGI, Invitacion
from .serializers import (
    GrupoInvestigacionListSerializer,
    GrupoInvestigacionDetailSerializer,
    GrupoInvestigacionWriteSerializer,
    MembresiaSerializer,
    InvitarSerializer,
    AceptarInvitacionSerializer,
    CambiarRolSerializer,
)
from .permissions import IsMiembroDelGrupo, IsIPDelGrupo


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


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _send_invitation_email(invitacion, request):
    """Envía el mail de invitación al destinatario."""
    accept_url = request.build_absolute_uri(f'/api/invitations/{invitacion.token}/accept/')
    grupo_nombre = invitacion.grupo.nombre
    rol_display = dict(MembresiaGI.ROL_CHOICES).get(invitacion.rol, invitacion.rol)
    asunto = f"Invitación al Grupo de Investigación '{grupo_nombre}'"
    cuerpo = (
        f"Has sido invitado/a a unirte al Grupo de Investigación '{grupo_nombre}' "
        f"como {rol_display}.\n\n"
        f"Haz clic en el siguiente enlace para aceptar la invitación:\n{accept_url}\n\n"
        f"El enlace expira el {invitacion.expires_at.strftime('%d/%m/%Y %H:%M')} UTC.\n\n"
        f"Si no esperabas este mensaje, puedes ignorarlo."
    )
    try:
        send_mail(
            subject=asunto,
            message=cuerpo,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[invitacion.mail],
            fail_silently=False,
        )
    except Exception as e:
        print(f"[InvitacionMail] Error al enviar mail a {invitacion.mail}: {e}")


# ---------------------------------------------------------------------------
# GET  /api/grupos/        → lista GIs del usuario
# POST /api/grupos/        → crea un GI
# ---------------------------------------------------------------------------

class GrupoListView(APIView):
    """
    GET: Devuelve los GIs donde el usuario autenticado es miembro.
    POST: Crea un GI. El creador queda automáticamente como IP.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        membresias = MembresiaGI.objects.filter(user=request.user).select_related('grupo')
        grupos = [m.grupo for m in membresias]
        serializer = GrupoInvestigacionListSerializer(
            grupos, many=True, context={'request': request}
        )
        return Response({'count': len(grupos), 'grupos': serializer.data})

    def post(self, request):
        serializer = GrupoInvestigacionWriteSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        grupo = serializer.save(created_by=request.user)

        # El creador queda como IP automáticamente
        MembresiaGI.objects.create(grupo=grupo, user=request.user, rol='IP')

        detail = GrupoInvestigacionDetailSerializer(grupo, context={'request': request})
        return Response(detail.data, status=status.HTTP_201_CREATED)


# ---------------------------------------------------------------------------
# GET    /api/grupos/:grupo_id/   → detalle del GI
# PUT    /api/grupos/:grupo_id/   → editar nombre/descripción
# DELETE /api/grupos/:grupo_id/   → eliminar el GI
# ---------------------------------------------------------------------------

class GrupoDetailView(APIView):
    """
    GET: Detalle del GI (info, miembros, conteo de campañas).
         Requiere ser miembro del GI.
    PUT: Edita nombre/descripción.
         Requiere ser IP del GI.
    DELETE: Elimina el GI. Las campañas se desvinculan (grupo=NULL).
            Requiere ser IP del GI.
    """

    def _get_grupo_or_404(self, grupo_id):
        try:
            return GrupoInvestigacion.objects.prefetch_related('membresias__user').get(id=grupo_id)
        except GrupoInvestigacion.DoesNotExist:
            return None

    def get_permissions(self):
        if self.request.method == 'GET':
            return [IsAuthenticated(), IsMiembroDelGrupo()]
        return [IsAuthenticated(), IsIPDelGrupo()]

    def get(self, request, grupo_id):
        grupo = self._get_grupo_or_404(grupo_id)
        if not grupo:
            return Response({'error': 'Grupo no encontrado.'}, status=status.HTTP_404_NOT_FOUND)
        serializer = GrupoInvestigacionDetailSerializer(grupo, context={'request': request})
        return Response(serializer.data)

    def put(self, request, grupo_id):
        grupo = self._get_grupo_or_404(grupo_id)
        if not grupo:
            return Response({'error': 'Grupo no encontrado.'}, status=status.HTTP_404_NOT_FOUND)
        serializer = GrupoInvestigacionWriteSerializer(grupo, data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save()
        return Response(GrupoInvestigacionDetailSerializer(grupo, context={'request': request}).data)

    def delete(self, request, grupo_id):
        grupo = self._get_grupo_or_404(grupo_id)
        if not grupo:
            return Response({'error': 'Grupo no encontrado.'}, status=status.HTTP_404_NOT_FOUND)
        # Las campañas quedan con grupo=NULL (personales del IP creador)
        grupo.campaigns.update(grupo=None)
        grupo.delete()
        return Response({'message': 'Grupo eliminado correctamente.'}, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# GET    /api/grupos/:grupo_id/members/              → listar miembros
# DELETE /api/grupos/:grupo_id/members/:user_id/    → quitar miembro
# PATCH  /api/grupos/:grupo_id/members/:user_id/    → cambiar rol
# ---------------------------------------------------------------------------

class GrupoMembersView(APIView):
    """
    GET: Lista los miembros y sus roles. Requiere ser miembro del GI.
    """
    permission_classes = [IsAuthenticated, IsMiembroDelGrupo]

    def get(self, request, grupo_id):
        membresias = MembresiaGI.objects.filter(grupo_id=grupo_id).select_related('user')
        serializer = MembresiaSerializer(membresias, many=True)
        return Response({'count': membresias.count(), 'members': serializer.data})


class GrupoMemberDetailView(APIView):
    """
    DELETE: Quita a un miembro del GI. Requiere ser IP.
            No se puede quitar al último IP (debe eliminar el GI).
    PATCH:  Cambia el rol de un miembro (IP ↔ IA). Requiere ser IP.
            No se puede degradar al último IP.
    """
    permission_classes = [IsAuthenticated, IsIPDelGrupo]

    def _get_membresia_or_404(self, grupo_id, user_id):
        try:
            return MembresiaGI.objects.get(grupo_id=grupo_id, user_id=user_id)
        except MembresiaGI.DoesNotExist:
            return None

    def _ip_count(self, grupo_id):
        return MembresiaGI.objects.filter(grupo_id=grupo_id, rol='IP').count()

    def delete(self, request, grupo_id, user_id):
        membresia = self._get_membresia_or_404(grupo_id, user_id)
        if not membresia:
            return Response({'error': 'Miembro no encontrado en este grupo.'}, status=status.HTTP_404_NOT_FOUND)

        if membresia.rol == 'IP' and self._ip_count(grupo_id) <= 1:
            return Response(
                {'error': 'No puedes quitar al único IP del grupo. Eliminá el grupo si ya no lo necesitás.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        membresia.delete()
        return Response({'message': 'Miembro eliminado del grupo.'}, status=status.HTTP_200_OK)

    def patch(self, request, grupo_id, user_id):
        membresia = self._get_membresia_or_404(grupo_id, user_id)
        if not membresia:
            return Response({'error': 'Miembro no encontrado en este grupo.'}, status=status.HTTP_404_NOT_FOUND)

        serializer = CambiarRolSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        nuevo_rol = serializer.validated_data['rol']

        # Evitar degradar al último IP
        if membresia.rol == 'IP' and nuevo_rol == 'IA' and self._ip_count(grupo_id) <= 1:
            return Response(
                {'error': 'No puedes degradar al único IP del grupo.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        membresia.rol = nuevo_rol
        membresia.save(update_fields=['rol'])
        return Response(MembresiaSerializer(membresia).data)


# ---------------------------------------------------------------------------
# POST /api/grupos/:grupo_id/invite/
# ---------------------------------------------------------------------------

class GrupoInviteView(APIView):
    """
    POST: Invita a un usuario por mail con el rol elegido por el IP.
    - Si ya tiene cuenta: se crea la MembresiaGI directamente (no se envía mail).
    - Si no tiene cuenta: se crea una Invitacion y se envía el mail con el token.
    """
    permission_classes = [IsAuthenticated, IsIPDelGrupo]

    def post(self, request, grupo_id):
        try:
            grupo = GrupoInvestigacion.objects.get(id=grupo_id)
        except GrupoInvestigacion.DoesNotExist:
            return Response({'error': 'Grupo no encontrado.'}, status=status.HTTP_404_NOT_FOUND)

        serializer = InvitarSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        mail = serializer.validated_data['mail']
        rol  = serializer.validated_data['rol']

        # ¿El usuario ya existe en el sistema?
        usuario_existente = User.objects.filter(mail=mail).first()
        if usuario_existente:
            # Verificar que no sea ya miembro
            if MembresiaGI.objects.filter(grupo=grupo, user=usuario_existente).exists():
                return Response(
                    {'error': f'{mail} ya es miembro de este grupo.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            MembresiaGI.objects.create(grupo=grupo, user=usuario_existente, rol=rol)
            return Response(
                {'message': f'{mail} fue agregado/a al grupo como {rol}.'},
                status=status.HTTP_201_CREATED,
            )

        # Usuario no registrado: crear invitación y enviar mail
        # Si ya hay una invitación pendiente para este mail+grupo, la reutilizamos o la reemplazamos
        invitacion, created = Invitacion.objects.update_or_create(
            grupo=grupo,
            mail=mail,
            defaults={
                'rol': rol,
                'invitado_por': request.user,
                'estado': 'pending',
                'expires_at': timezone.now() + __import__('datetime').timedelta(days=7),
            }
        )
        _send_invitation_email(invitacion, request)
        return Response(
            {'message': f'Invitación enviada a {mail} como {rol}.'},
            status=status.HTTP_202_ACCEPTED,
        )


# ---------------------------------------------------------------------------
# POST /api/invitations/:token/accept/
# ---------------------------------------------------------------------------

class AceptarInvitacionView(APIView):
    """
    POST: Acepta una invitación mediante el token del mail.
    - Si el usuario ya tiene sesión iniciada: se lo agrega directamente.
    - Si no está autenticado: debe enviar nombre + password para registrarse.
    """
    permission_classes = [AllowAny]

    def post(self, request, token):
        try:
            invitacion = Invitacion.objects.select_related('grupo').get(token=token)
        except Invitacion.DoesNotExist:
            return Response({'error': 'Invitación no válida.'}, status=status.HTTP_404_NOT_FOUND)

        if not invitacion.is_valid():
            return Response(
                {'error': 'La invitación ya fue usada o expiró.'},
                status=status.HTTP_410_GONE,
            )

        # Buscar usuario existente por mail
        user = User.objects.filter(mail=invitacion.mail).first()

        if not user:
            # Necesita registrarse
            serializer = AceptarInvitacionSerializer(data=request.data)
            if not serializer.is_valid():
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
            nombre   = serializer.validated_data.get('nombre')
            password = serializer.validated_data.get('password')
            if not nombre or not password:
                return Response(
                    {'error': 'Se requieren nombre y password para registrarse.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            user = User(nombre=nombre, mail=invitacion.mail)
            user.set_password(password)
            user.save()

        # Verificar que no sea ya miembro
        if MembresiaGI.objects.filter(grupo=invitacion.grupo, user=user).exists():
            invitacion.estado = 'accepted'
            invitacion.save(update_fields=['estado'])
            return Response({'message': 'Ya sos miembro de este grupo.'}, status=status.HTTP_200_OK)

        # Crear membresía
        MembresiaGI.objects.create(grupo=invitacion.grupo, user=user, rol=invitacion.rol)
        invitacion.estado = 'accepted'
        invitacion.save(update_fields=['estado'])

        token_jwt = generate_jwt_token(user)
        return Response({
            'message': f'Bienvenido/a al grupo {invitacion.grupo.nombre}.',
            'token': token_jwt,
            'user': {'id': user.id, 'nombre': user.nombre, 'mail': user.mail},
        }, status=status.HTTP_200_OK)
