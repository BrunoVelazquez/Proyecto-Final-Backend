from rest_framework.permissions import BasePermission

class IsIPForImage(BasePermission):
    """
    Usado en endpoints de imagen (detections/location).
    Verifica que el usuario autenticado sea el dueño de la campaña.
    """
    message = "No tienes permiso para modificar ubicaciones."

    def has_permission(self, request, view):
        from campaigns.models import CampaignImage
        image_id = view.kwargs.get('image_id')
        if not image_id:
            return True  # Deja que la view maneje el 404

        img = (
            CampaignImage.objects
            .select_related('campaign')
            .filter(id=image_id, campaign__deleted_at__isnull=True)
            .first()
        )
        if not img:
            return True  # Deja que la view maneje el 404

        return img.campaign.user == request.user


class CanEditDetections(BasePermission):
    """
    Permite editar detecciones de una imagen si el usuario es dueño de la campaña.
    """
    message = "No tienes permiso para editar detecciones en esta imagen."

    def has_permission(self, request, view):
        from campaigns.models import CampaignImage
        image_id = view.kwargs.get('image_id')
        if not image_id:
            return True  # Deja que la view maneje el 404

        img = (
            CampaignImage.objects
            .select_related('campaign')
            .filter(id=image_id, campaign__deleted_at__isnull=True)
            .first()
        )
        if not img:
            return True  # Deja que la view maneje el 404

        return img.campaign.user == request.user
