from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.html import strip_tags
from django.conf import settings
from django.utils.http import urlsafe_base64_encode
from django.contrib.auth.tokens import default_token_generator
from django.utils.encoding import force_bytes

class EmailService:
    
    @staticmethod
    def enviar_correo_verificacion(usuario):
        """Envía correo para verificar email a un usuario"""
        
        # Generar token usando el método del modelo
        token = usuario.generar_token_verificacion()
        
        # Crear enlace de verificación
        # Asegúrate de que SITE_URL esté en settings.py
        site_url = getattr(settings, 'SITE_URL', 'http://localhost:8000')
        verification_url = f"{site_url}/verificar-email/{token}/"
        
        context = {
            'nombre': usuario.get_full_name() or usuario.username,
            'verification_url': verification_url,
            'email': usuario.email,
            'sitio_nombre': 'Mini Mercado'
        }
        
        # Renderizar template HTML
        html_content = render_to_string('emails/verificacion_email.html', context)
        text_content = strip_tags(html_content)
        
        # Enviar correo
        email = EmailMultiAlternatives(
            subject=' Verifica tu email - Mini Mercado',
            body=text_content,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[usuario.email],
            reply_to=['soporte@minimercado.com']
        )
        email.attach_alternative(html_content, "text/html")
        
        try:
            email.send()
            return True
        except Exception as e:
            print(f"Error enviando correo de verificación: {e}")
            return False
    
    @staticmethod
    def enviar_bienvenida(usuario):
        """Envía correo de bienvenida después de verificar"""
        context = {
            'nombre': usuario.get_full_name() or usuario.username,
            'email': usuario.email
        }
        
        html_content = render_to_string('emails/bienvenida.html', context)
        text_content = strip_tags(html_content)
        
        email = EmailMultiAlternatives(
            subject=' ¡Bienvenido a Mini Mercado!',
            body=text_content,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[usuario.email]
        )
        email.attach_alternative(html_content, "text/html")
        
        try:
            email.send()
            return True
        except Exception as e:
            print(f"Error enviando bienvenida: {e}")
            return False
        
    @staticmethod
    def enviar_recuperacion_password(usuario, request=None):
        """Envía correo para recuperación de contraseña"""
        
        # Generar token
        token = default_token_generator.make_token(usuario)
        uid = urlsafe_base64_encode(force_bytes(usuario.pk))
        
        # Crear enlace de recuperación
        if request:
            site_url = request.build_absolute_uri('/')[:-1]
        else:
            site_url = getattr(settings, 'SITE_URL', 'http://localhost:8000')
        
        reset_url = f"{site_url}/reset-password/{uid}/{token}/"
        
        context = {
            'nombre': usuario.get_full_name() or usuario.username,
            'reset_url': reset_url,
            'email': usuario.email,
            'sitio_nombre': 'Mini Mercado',
            'tiempo_expiracion': 24  # horas
        }
        
        # Renderizar template HTML
        html_content = render_to_string('emails/recuperacion_password.html', context)
        text_content = strip_tags(html_content)
        
        # Enviar correo
        email = EmailMultiAlternatives(
            subject=' Recupera tu contraseña - Mini Mercado',
            body=text_content,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[usuario.email],
            reply_to=['soporte@minimercado.com']
        )
        email.attach_alternative(html_content, "text/html")
        
        try:
            email.send()
            return True
        except Exception as e:
            print(f"Error enviando correo de recuperación: {e}")
            return False