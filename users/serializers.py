from rest_framework import serializers
from .models import User, GrupoInvestigacion, MembresiaGI, Invitacion


# ---------------------------------------------------------------------------
# Usuario (lectura simplificada)
# ---------------------------------------------------------------------------

class UserPublicSerializer(serializers.ModelSerializer):
    """Representación pública/mínima de un usuario (sin password)."""
    class Meta:
        model = User
        fields = ['id', 'nombre', 'mail']


# ---------------------------------------------------------------------------
# MembresiaGI
# ---------------------------------------------------------------------------

class MembresiaSerializer(serializers.ModelSerializer):
    user = UserPublicSerializer(read_only=True)

    class Meta:
        model = MembresiaGI
        fields = ['id', 'user', 'rol', 'joined_at']


# ---------------------------------------------------------------------------
# GrupoInvestigacion
# ---------------------------------------------------------------------------

class GrupoInvestigacionListSerializer(serializers.ModelSerializer):
    """Serializer liviano para listar GIs (sin detalle de miembros)."""
    member_count = serializers.SerializerMethodField()
    mi_rol       = serializers.SerializerMethodField()

    class Meta:
        model = GrupoInvestigacion
        fields = ['id', 'nombre', 'descripcion', 'created_at', 'member_count', 'mi_rol']

    def get_member_count(self, obj):
        return obj.membresias.count()

    def get_mi_rol(self, obj):
        request = self.context.get('request')
        if not request:
            return None
        membresia = obj.membresias.filter(user=request.user).first()
        return membresia.rol if membresia else None


class GrupoInvestigacionDetailSerializer(serializers.ModelSerializer):
    """Serializer detallado para el detalle de un GI (incluye miembros y campañas resumidas)."""
    membresias   = MembresiaSerializer(many=True, read_only=True)
    created_by   = UserPublicSerializer(read_only=True)
    campaign_count = serializers.SerializerMethodField()
    mi_rol       = serializers.SerializerMethodField()

    class Meta:
        model = GrupoInvestigacion
        fields = [
            'id', 'nombre', 'descripcion',
            'created_by', 'created_at',
            'campaign_count', 'mi_rol', 'membresias',
        ]

    def get_campaign_count(self, obj):
        return obj.campaigns.count()

    def get_mi_rol(self, obj):
        request = self.context.get('request')
        if not request:
            return None
        membresia = obj.membresias.filter(user=request.user).first()
        return membresia.rol if membresia else None


class GrupoInvestigacionWriteSerializer(serializers.ModelSerializer):
    """Serializer para crear y editar un GI."""
    class Meta:
        model = GrupoInvestigacion
        fields = ['nombre', 'descripcion']
        extra_kwargs = {
            'nombre': {'required': True},
            'descripcion': {'required': False, 'allow_blank': True, 'allow_null': True},
        }


# ---------------------------------------------------------------------------
# Invitacion
# ---------------------------------------------------------------------------

class InvitacionSerializer(serializers.ModelSerializer):
    grupo_nombre = serializers.CharField(source='grupo.nombre', read_only=True)
    invitado_por_nombre = serializers.CharField(source='invitado_por.nombre', read_only=True)

    class Meta:
        model = Invitacion
        fields = [
            'id', 'grupo', 'grupo_nombre',
            'invitado_por', 'invitado_por_nombre',
            'mail', 'rol', 'estado', 'created_at', 'expires_at',
        ]
        read_only_fields = ['id', 'estado', 'created_at', 'expires_at', 'grupo', 'invitado_por']


class InvitarSerializer(serializers.Serializer):
    """Valida el body de POST /grupos/:id/invite/"""
    mail = serializers.EmailField()
    rol  = serializers.ChoiceField(choices=MembresiaGI.ROL_CHOICES)


class AceptarInvitacionSerializer(serializers.Serializer):
    """
    Valida el body de POST /invitations/:token/accept/
    Solo es necesario si el usuario no está registrado aún.
    """
    nombre   = serializers.CharField(max_length=200, required=False)
    password = serializers.CharField(min_length=6, write_only=True, required=False)


class CambiarRolSerializer(serializers.Serializer):
    """Valida el body de PATCH /grupos/:id/members/:user_id/"""
    rol = serializers.ChoiceField(choices=MembresiaGI.ROL_CHOICES)
