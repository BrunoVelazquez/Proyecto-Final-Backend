import uuid
from django.db import models
from django.utils import timezone
from datetime import timedelta
from django.contrib.auth.hashers import make_password, check_password


class User(models.Model):
    nombre = models.CharField(max_length=200)
    mail = models.EmailField(unique=True, db_index=True)
    password = models.CharField(max_length=255)

    # Required by DRF's IsAuthenticated permission class
    @property
    def is_authenticated(self):
        return True

    def set_password(self, raw_password):
        self.password = make_password(raw_password)

    def check_password(self, raw_password):
        return check_password(raw_password, self.password)

    def __str__(self):
        return f"{self.nombre} <{self.mail}>"


# ---------------------------------------------------------------------------
# Grupos de Investigación
# ---------------------------------------------------------------------------

class GrupoInvestigacion(models.Model):
    """
    Grupo de Investigación (GI). Puede tener cero o más campañas asignadas.
    El creador queda registrado automáticamente como IP en MembresiaGI.
    """
    nombre      = models.CharField(max_length=200)
    descripcion = models.TextField(blank=True, null=True)
    created_by  = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='grupos_creados',
    )
    created_at  = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.nombre


class MembresiaGI(models.Model):
    """
    Membresía de un usuario en un GI con su rol contextual (IP o IA).
    Un mismo usuario puede tener distintos roles en distintos GIs.
    """
    ROL_CHOICES = [
        ('IP', 'Investigador Principal'),
        ('IA', 'Investigador Asistente'),
    ]

    grupo     = models.ForeignKey(
        GrupoInvestigacion,
        on_delete=models.CASCADE,
        related_name='membresias',
    )
    user      = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='membresias',
    )
    rol       = models.CharField(max_length=2, choices=ROL_CHOICES)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('grupo', 'user')

    def __str__(self):
        return f"{self.user} — {self.rol} en {self.grupo}"


def _default_expiry():
    return timezone.now() + timedelta(days=7)


class Invitacion(models.Model):
    """
    Invitación a un GI enviada por mail.
    - Si el destinatario ya tiene cuenta: se crea la MembresiaGI directamente.
    - Si no tiene cuenta: se envía un mail con el token para que se registre y acepte.
    """
    ESTADO_CHOICES = [
        ('pending',  'Pendiente'),
        ('accepted', 'Aceptada'),
        ('expired',  'Expirada'),
    ]

    grupo      = models.ForeignKey(
        GrupoInvestigacion,
        on_delete=models.CASCADE,
        related_name='invitaciones',
    )
    invitado_por = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name='invitaciones_enviadas',
    )
    mail       = models.EmailField(db_index=True)
    rol        = models.CharField(max_length=2, choices=MembresiaGI.ROL_CHOICES)
    token      = models.UUIDField(default=uuid.uuid4, unique=True, db_index=True)
    estado     = models.CharField(max_length=10, choices=ESTADO_CHOICES, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(default=_default_expiry)

    def is_valid(self):
        """Retorna True si la invitación está pendiente y no expiró."""
        return self.estado == 'pending' and timezone.now() < self.expires_at

    def __str__(self):
        return f"Invitación a {self.mail} ({self.rol}) → {self.grupo}"
