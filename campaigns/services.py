import logging
import time
from django.core.mail import send_mail
from django.conf import settings

logger = logging.getLogger(__name__)

class MailSender:
    @staticmethod
    def send_campaign_completed_email(user, campaign, total_images, summary_data):
        """
        Envía un correo al usuario notificando que su campaña ha terminado de procesarse,
        con un texto plano indicando el resumen y un link de inicio de sesión.
        """
        subject = f"Campaña '{campaign.title}' Finalizada Exitosamente"
        
        # Construir el resumen de texto
        summary_lines = []
        for class_name, count in summary_data.items():
            summary_lines.append(f"  - {class_name}: {count}")
        
        summary_text = "\n".join(summary_lines) if summary_lines else "  No se detectaron objetos en esta campaña."

        message = f"""Hola {user.nombre or user.mail},

Tu campaña '{campaign.title}' ha terminado de procesarse.

Resumen de la campaña:
- Imágenes procesadas: {total_images}
- Detecciones encontradas:
{summary_text}

Para ver los resultados detallados en el mapa, por favor inicia sesión en nuestra plataforma:
http://localhost:5173/login

¡Gracias!
"""
        
        from_email = settings.EMAIL_HOST_USER or 'noreply@example.com'

        try:
            send_mail(
                subject=subject,
                message=message,
                from_email=from_email,
                recipient_list=[user.mail],
                fail_silently=False,
            )
            logger.info(f"Correo de finalización de campaña enviado exitosamente a {user.mail}")
            return True
        except Exception as e:
            logger.error(f"Error al enviar correo a {user.mail} para la campaña {campaign.id}: {e}")
            return False
