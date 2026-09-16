from rest_framework.permissions import BasePermission
from .models import MembresiaGI


def _get_membresia(user, grupo_id):
    """Retorna la MembresiaGI del usuario en el grupo, o None si no es miembro."""
    try:
        return MembresiaGI.objects.get(grupo_id=grupo_id, user=user)
    except MembresiaGI.DoesNotExist:
        return None


class IsMiembroDelGrupo(BasePermission):
    """
    Permite acceso si el usuario autenticado es miembro (cualquier rol: IP o IA)
    del GI identificado por `grupo_id` en los kwargs de la URL.
    """
    message = "No eres miembro de este grupo de investigación."

    def has_permission(self, request, view):
        grupo_id = view.kwargs.get('grupo_id')
        if not grupo_id:
            return False
        return _get_membresia(request.user, grupo_id) is not None


class IsIPDelGrupo(BasePermission):
    """
    Permite acceso solo si el usuario autenticado tiene rol IP en el GI
    identificado por `grupo_id` en los kwargs de la URL.
    """
    message = "Solo los Investigadores Principales pueden realizar esta acción."

    def has_permission(self, request, view):
        grupo_id = view.kwargs.get('grupo_id')
        if not grupo_id:
            return False
        membresia = _get_membresia(request.user, grupo_id)
        return membresia is not None and membresia.rol == 'IP'


class IsIPForImage(BasePermission):
    """
    Usado en endpoints de imagen (detections/location).
    Verifica el rol del usuario en el GI al que pertenece la campaña de la imagen.
    - Detections: IP o IA pueden acceder (se verifica en la view con is_ip_or_ia).
    - Location:   Solo IP puede acceder (se usa esta clase con require_ip=True en la view).

    Esta clase es la guardia para PUT /images/:id/location/ → solo IP o dueño personal.
    """
    message = "Los Investigadores Asistentes no pueden modificar ubicaciones."

    def has_permission(self, request, view):
        from campaigns.models import CampaignImage
        image_id = view.kwargs.get('image_id')
        if not image_id:
            return True  # Deja que la view maneje el 404

        img = CampaignImage.objects.select_related('campaign').filter(id=image_id).first()
        if not img:
            return True  # Deja que la view maneje el 404

        campaign = img.campaign

        # Campaña personal: solo el dueño puede modificar la ubicación
        if campaign.grupo is None:
            return campaign.user == request.user

        # Campaña de un GI: solo IP del GI puede modificar la ubicación
        membresia = _get_membresia(request.user, campaign.grupo_id)
        return membresia is not None and membresia.rol == 'IP'


class CanEditDetections(BasePermission):
    """
    Permite editar detecciones de una imagen si:
    - El usuario es dueño de la campaña personal, O
    - El usuario es IP o IA del GI al que pertenece la campaña.
    """
    message = "No tienes permiso para editar detecciones en esta imagen."

    def has_permission(self, request, view):
        from campaigns.models import CampaignImage
        image_id = view.kwargs.get('image_id')
        if not image_id:
            return True  # Deja que la view maneje el 404

        img = CampaignImage.objects.select_related('campaign').filter(id=image_id).first()
        if not img:
            return True  # Deja que la view maneje el 404

        campaign = img.campaign

        # Campaña personal: solo el dueño
        if campaign.grupo is None:
            return campaign.user == request.user

        # Campaña de un GI: cualquier miembro (IP o IA)
        return _get_membresia(request.user, campaign.grupo_id) is not None
