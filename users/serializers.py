from rest_framework import serializers
from .models import User

# ---------------------------------------------------------------------------
# Usuario (lectura simplificada)
# ---------------------------------------------------------------------------

class UserPublicSerializer(serializers.ModelSerializer):
    """Representación pública/mínima de un usuario (sin password)."""
    class Meta:
        model = User
        fields = ['id', 'nombre', 'mail']
