from django.shortcuts import render, redirect
from django.contrib import messages
import sys

class ForceErrorPagesMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
    
    def __call__(self, request):
        response = self.get_response(request)
        
        # Forzar páginas personalizadas
        if response.status_code == 404 and 'admin' not in request.path:
            from .views import pagina_no_encontrada
            return pagina_no_encontrada(request, None)
        
        if response.status_code == 403 and 'admin' not in request.path:
            from .views import acceso_denegado
            return acceso_denegado(request, None)
        
        return response
    

class RequerirVerificacionMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
    
    def __call__(self, request):
        # Lista de URLs que no requieren verificación
        urls_excluidas = [
            '/iniciar/',
            '/cerrar/',
            '/registro/',
            '/reenviar-verificacion/',
            '/verificar-email/',
             
        ]
        
        # Solo aplicar a usuarios autenticados
        if request.user.is_authenticated and not request.user.email_verified:
            # Verificar si la ruta actual está excluida
            path = request.path
            
            # Verificar si comienza con alguna URL excluida
            if not any(path.startswith(url) for url in urls_excluidas):
                
                return redirect('iniciar')
        
        response = self.get_response(request)
        return response