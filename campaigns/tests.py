from django.test import TestCase, override_settings
from django.core.mail import send_mail
from django.conf import settings

class EmailIntegrationTest(TestCase):
    
    @override_settings(EMAIL_BACKEND='django.core.mail.backends.smtp.EmailBackend')
    def test_send_dummy_email_to_bruno(self):
        """
        Envía un correo real de prueba a brunovelazquez327@gmail.com.
        Nota: Se sobrescribe el backend de correo en memoria (que Django usa 
        por defecto en tests) por el SMTP real para probar la integración con Gmail.
        """
        subject = "Test Unitario - Envío de Mail Dummy"
        message = (
            "Este es un correo de prueba enviado automáticamente por un test unitario de Django. "
            "Si estás viendo esto, significa que el servicio de emails (SMTP) está correctamente configurado."
        )
        
        result = send_mail(
            subject=subject,
            message=message,
            from_email=settings.EMAIL_HOST_USER,
            recipient_list=["brunovelazquez327@gmail.com"],
            fail_silently=False,
        )
        
        # `send_mail` retorna la cantidad de mensajes entregados exitosamente (1)
        self.assertEqual(result, 1)
