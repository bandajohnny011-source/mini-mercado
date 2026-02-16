from .models import Category
from decimal import Decimal
from django.conf import settings

def contexto_global(request):
    """
    Proporciona información global para todos los templates
    """
    context = {}
    
    # ===== 1. CARGAR CATEGORÍAS =====
    categorias_menu = Category.objects.all().order_by('name')
    context['categorias_menu'] = categorias_menu
    
    # ===== 2. CARGAR CARRITO =====
    carrito = request.session.get('carrito', {})
    
    # Calcular cantidad de items
    carrito_cantidad = sum(item.get('cantidad', 0) for item in carrito.values())
    context['carrito_cantidad'] = carrito_cantidad
    
    # Calcular total monetario
    carrito_total = Decimal('0.00')
    for item in carrito.values():
        try:
            precio = Decimal(str(item.get('precio', '0')))
            cantidad = int(item.get('cantidad', 0))
            carrito_total += precio * cantidad
        except (ValueError, TypeError, KeyError):
            continue
    
    context['carrito_total'] = carrito_total
    
    # Guardar el carrito completo
    context['carrito_items'] = carrito
    
    return context

def google_maps_key(request):
    """
    Proporciona la API key de Google Maps a todos los templates
    """
    return {
        'google_maps_api_key': settings.GOOGLE_MAPS_API_KEY,
    }