from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from utils.email_service import EmailService
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden, JsonResponse, HttpResponse
from django.db import transaction
from django.db.models import Q, Sum, Count, F, Avg
from decimal import Decimal
from django.core.paginator import Paginator
import json
from django.urls import reverse
from .models import User, Product, Category, Order, OrderDetail
from .forms import UserRegisterForm, ProductForm, CategoryForm, CheckoutForm
from django.utils import timezone
from datetime import timedelta, datetime, date
from django.template import RequestContext
import xlsxwriter
from django.core.exceptions import ValidationError
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError



# Create your views here.

def index(request):
    productos = Product.objects.filter(
        is_active=True,
        status='disponible'
    ).order_by('-created_at')
    
    # Filtro por categoría
    categoria_id = request.GET.get('categoria')
    if categoria_id:
        productos = productos.filter(category_id=categoria_id)
    
    # Búsqueda
    query = request.GET.get('q')
    if query:
        productos = productos.filter(
            Q(name__icontains=query) | 
            Q(description__icontains=query) |
            Q(brand__icontains=query)
        )
    
    return render(request, 'index.html', {
        'productos': productos,
        'query': query
    })

def registro(request):
    if request.method == 'POST':
        form = UserRegisterForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            
            # Asegurar que el email esté en minúsculas
            user.email = user.email.lower() if user.email else user.email
            
            #  Guardar el usuario primero (para tener un ID)
            user.email_verified = False
            user.save()  
            
            #  ENVIAR CORREO DE VERIFICACIÓN
            
            EmailService.enviar_correo_verificacion(user)
            
            messages.success(
                request, 
                ' ¡Cuenta creada correctamente!'
                ' Hemos enviado un enlace de verificación a tu correo electrónico.'
                ' Por favor verifica tu email para activar tu cuenta.'
            )
            
            return redirect('iniciar')
        
    else:
        form = UserRegisterForm()
    
    return render(request, 'usuario/register.html', {'form': form})

def verificar_email(request, token):
    """
    Verifica el email del usuario usando el token
    """
    try:
        # Buscar usuario con el token
        usuario = User.objects.get(verification_token=token)
        
        # Verificar si el token es válido (menos de 7 días)
        if usuario.verificar_email(token):
            #  Email verificado correctamente
            
            # Enviar correo de bienvenida
            EmailService.enviar_bienvenida(usuario)
            
            # Iniciar sesión automáticamente si no está logueado
            if not request.user.is_authenticated:
                login(request, usuario)
            
            messages.success(
                request,
                ' ¡Email verificado correctamente!'
                ' Tu cuenta ahora está completamente activada.'
            )
            
            return redirect('index')  
        else:
            messages.error(
                request,
                ' El enlace de verificación ha expirado o no es válido.'
                ' Por favor solicita un nuevo enlace de verificación.'
            )
            
    except User.DoesNotExist:
        messages.error(
            request,
            ' Token de verificación inválido.'
            ' Asegúrate de copiar correctamente el enlace del correo.'
        )
    
    return redirect('iniciar')

def reenviar_verificacion(request):
    """Reenviar correo de verificación"""
    #  LIMPIAR MENSAJES ANTIGUOS
    storage = messages.get_messages(request)
    for message in storage:
        pass
    storage.used = True
    
    email = request.GET.get('email', '').strip().lower()
    
    if email:
        try:
            user = User.objects.get(email=email)
            
            #  GENERAR NUEVO TOKEN (invalida el viejo)
            if user.verification_token:
                # Invalidar token anterior
                user.verification_token = None
                user.token_created_at = None
                user.save()
            
            # Reenviar correo de verificación
            success = EmailService.enviar_correo_verificacion(user)
            
            if success:
                return redirect(f'{reverse("iniciar")}?reenviado=1&email={email}')
            else:
                messages.error(
                    request,
                    ' Error al enviar el correo. Intenta nuevamente.'
                )
                
        except User.DoesNotExist:
            messages.error(request, ' No existe un usuario con ese email.')
    
    return redirect('iniciar')

def iniciar(request):
    # VERIFICA SI VIENE CON TOKEN EXPIRADO
    expired_email = request.GET.get('expired_token', '')
    
    # VERIFICA SI SE ACABA DE REENVIAR UN CORREO
    reenviado = request.GET.get('reenviado', '')
    email_reenviado = request.GET.get('email', '')
    
    if expired_email:
        context = {
            'email_no_verificado': True,
            'user_email': expired_email,
            'token_expirado': True
        }
        return render(request, 'usuario/login.html', context)
    
    
    if reenviado == '1' and email_reenviado:
        
       
        # Preparar contexto para mostrar el bloque de verificación
        context = {
            'email_no_verificado': True,
            'user_email': email_reenviado,
            'correo_reenviado': True  
        }
        return render(request, 'usuario/login.html', context)
    
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')

        user = authenticate(request, username=username, password=password)

        if user is not None:
            # VERIFICAR SI EL EMAIL ESTÁ CONFIRMADO
            if not user.email_verified:
                context = {
                    'email_no_verificado': True,
                    'user_email': user.email
                }
                return render(request, 'usuario/login.html', context)
            
            if user.is_active:
                login(request, user)
                messages.success(request, f'¡Bienvenido {user.get_full_name() or user.username}!')
                return redirect('index')
            else:
                messages.error(request, 'Tu cuenta está desactivada. Contacta al administrador.')
        else:
            messages.error(request, 'Usuario o contraseña incorrectos')
    
    return render(request, 'usuario/login.html')

def cerrar_sesion(request):
    logout(request)
    messages.info(request, 'Sesión cerrada correctamente')
    return redirect('index')

#recuperar contraseña
def recuperar_password(request):
    """Vista para solicitar recuperación de contraseña"""
    
    if request.method == 'POST':
        email = request.POST.get('email')
        
        try:
            # Buscar usuario por email
            usuario = User.objects.get(email=email)  
            
            # Verificar si el email está verificado
            if not usuario.email_verified:
                messages.warning(request, 'Primero debes verificar tu email.')
                return render(request, 'usuario/recuperar_password.html')
            
            # Enviar correo de recuperación usando EmailService
            if EmailService.enviar_recuperacion_password(usuario, request):
                messages.success(request, f'Se ha enviado un enlace de recuperación a {email}. Revisa tu bandeja de entrada.')
                return redirect('iniciar')
            else:
                messages.error(request, 'Error al enviar el correo. Intenta nuevamente.')
                
        except User.DoesNotExist:
            # Por seguridad, no revelamos si el email existe o no
            messages.success(request, 'Si tu email está registrado, recibirás un enlace de recuperación en unos minutos.')
            return redirect('iniciar')
        except Exception as e:
            messages.error(request, f'Error: {str(e)}')
    
    return render(request, 'usuario/recuperar_password.html')

def reset_password(request, uidb64, token):
    """Vista para validar token y mostrar formulario de nueva contraseña"""
    
    try:
        uid = force_str(urlsafe_base64_decode(uidb64))
        usuario = User.objects.get(pk=uid)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        usuario = None
    
    if usuario is not None and default_token_generator.check_token(usuario, token):
        # Token válido, guardar en sesión para el siguiente paso
        request.session['reset_password_user_id'] = uid
        request.session['reset_password_token'] = token
        return redirect('confirmar_password')
    else:
        messages.error(request, 'El enlace de recuperación es inválido o ha expirado.')
        return redirect('recuperar_password')

def confirmar_password(request):
    """Vista para ingresar nueva contraseña"""
    
    # Verificar si hay datos de sesión
    user_id = request.session.get('reset_password_user_id')
    token = request.session.get('reset_password_token')
    
    if not user_id or not token:
        messages.error(request, 'Sesión expirada. Solicita un nuevo enlace.')
        return redirect('recuperar_password')
    
    try:
        usuario = User.objects.get(pk=user_id)
    except User.DoesNotExist:
        messages.error(request, 'Usuario no encontrado.')
        return redirect('recuperar_password')
    
    # Validar token
    if not default_token_generator.check_token(usuario, token):
        messages.error(request, 'Token inválido o expirado.')
        return redirect('recuperar_password')
    
    if request.method == 'POST':
        password1 = request.POST.get('password1')
        password2 = request.POST.get('password2')
        
        # Validaciones
        if not password1 or not password2:
            messages.error(request, 'Debes completar ambos campos.')
            return render(request, 'usuario/confirmar_password.html')
        
        if password1 != password2:
            messages.error(request, 'Las contraseñas no coinciden.')
            return render(request, 'usuario/confirmar_password.html')
        
        if len(password1) < 8:
            messages.error(request, 'La contraseña debe tener al menos 8 caracteres.')
            return render(request, 'usuario/confirmar_password.html')
        
        try:
            # Cambiar contraseña
            usuario.set_password(password1)
            usuario.save()
            
            # Limpiar sesión
            del request.session['reset_password_user_id']
            del request.session['reset_password_token']
            
            messages.success(request, '¡Contraseña actualizada exitosamente! Ya puedes iniciar sesión.')
            return redirect('iniciar')
            
        except Exception as e:
            messages.error(request, f'Error al actualizar contraseña: {str(e)}')
    
    return render(request, 'usuario/confirmar_password.html', {'usuario': usuario})

#usuario
@login_required
def perfil(request):
    return render(request, 'usuario/perfil.html')

@login_required
def cancelar_pedido(request, order_id):
    pedido = get_object_or_404(Order, id=order_id, user=request.user)
    
    # Solo se pueden cancelar pedidos pendientes o en proceso
    if pedido.order_status in ['pendiente', 'en proceso']:
        pedido.order_status = 'cancelado'
        pedido.save()
        
        # Devolver stock de los productos
        for detalle in pedido.details.all():
            producto = detalle.product
            producto.stock += detalle.quantity
            producto.save()
        
        messages.success(request, f'Pedido #{pedido.id} cancelado correctamente')
    else:
        messages.error(request, 'No se puede cancelar un pedido que ya fue enviado o entregado')
    
    return redirect('historial_pedidos')

@login_required
def editar_perfil(request):
    if request.method == 'POST':
        # Obtener los datos del formulario
        first_name = request.POST.get('first_name', '')
        last_name = request.POST.get('last_name', '')
        email = request.POST.get('email', '').strip().lower()
        phone = request.POST.get('phone', '')
        address = request.POST.get('address', '')
        
        # Validar que el email no esté vacío
        if not email:
            messages.error(request, 'El correo electrónico es obligatorio.')
            return redirect('perfil')
        
        # VALIDAR QUE EL EMAIL NO ESTÉ EN USO POR OTRO USUARIO
        if email != request.user.email:
            # Verificar si otro usuario ya tiene este email
            if User.objects.filter(email=email).exclude(id=request.user.id).exists():
                messages.error(
                    request, 
                    'Este correo electrónico ya está registrado por otro usuario. '
                    'Por favor usa un correo diferente.'
                )
                return redirect('perfil')
        
        # VALIDAR FORMATO DEL EMAIL
        from django.core.validators import validate_email
        try:
            validate_email(email)
        except ValidationError:
            messages.error(request, 'Por favor ingresa un correo electrónico válido.')
            return redirect('perfil')
        
        # Actualizar los campos del usuario
        request.user.first_name = first_name
        request.user.last_name = last_name
        request.user.email = email
        request.user.phone = phone
        request.user.address = address
        
        try:
            request.user.save()
            
            #  VERIFICAR SI CAMBIÓ EL EMAIL 
            if email != request.user.email:  
               
                pass
            
            messages.success(request, 'Perfil actualizado correctamente')
        except Exception as e:
            messages.error(request, f' Error al actualizar el perfil: {str(e)}')
        
        return redirect('perfil')
    
    return redirect('perfil')

@login_required
def cambiar_password(request):
    if request.method == 'POST':
        old_password = request.POST.get('old_password')
        new_password1 = request.POST.get('new_password1')
        new_password2 = request.POST.get('new_password2')
        
        # Verificar que la contraseña actual sea correcta
        if not request.user.check_password(old_password):
            messages.error(request, 'La contraseña actual es incorrecta')
            return redirect('perfil')
        
        # Verificar que las nuevas contraseñas coincidan
        if new_password1 != new_password2:
            messages.error(request, 'Las nuevas contraseñas no coinciden')
            return redirect('perfil')
        
        # Cambiar la contraseña
        try:
            request.user.set_password(new_password1)
            request.user.save()
            
            # Re-autenticar al usuario
            login(request, request.user)
            
            messages.success(request, 'Contraseña cambiada correctamente')
        except Exception as e:
            messages.error(request, f'Error al cambiar la contraseña: {str(e)}')
        
        return redirect('perfil')
    
    return redirect('perfil')

# admin 
@login_required
def panel_admin(request):
    if request.user.role != 'administrador':
        return HttpResponseForbidden("No tienes permiso para acceder a esta sección")

    # Estadísticas principales
    total_usuarios = User.objects.count()
    total_productos = Product.objects.filter(is_active=True).count()
    total_pedidos = Order.objects.count()
    
    # Calcular ventas totales (solo pedidos entregados)
    total_ventas = Order.objects.filter(order_status='entregado').aggregate(
        total=Sum('total_amount')
    )['total'] or 0
    
    # Estadísticas de pedidos por estado
    pedidos_pendientes = Order.objects.filter(order_status='pendiente').count()
    pedidos_proceso = Order.objects.filter(order_status='en proceso').count()
    pedidos_enviados = Order.objects.filter(order_status='enviado').count()
    pedidos_entregados = Order.objects.filter(order_status='entregado').count()
    pedidos_cancelados = Order.objects.filter(order_status='cancelado').count()
    
    # Últimos pedidos
    ultimos_pedidos = Order.objects.select_related('user').order_by('-order_date')[:10]
    
    # Productos bajos en stock
    productos_bajo_stock = Product.objects.filter(
        stock__lte=10,
        is_active=True
    ).select_related('category').order_by('stock')[:5]
    
    # Usuarios nuevos este mes
    este_mes = timezone.now() - timedelta(days=30)
    usuarios_nuevos = User.objects.filter(date_joined__gte=este_mes).count()
    
    # Métodos de pago más usados (solo pedidos entregados)
    metodos_pago = Order.objects.filter(order_status='entregado').values('payment_method').annotate(
        total=Count('id')
    ).order_by('-total')[:5]
    
    # **PRODUCTOS MÁS VENDIDOS **
    productos_mas_vendidos = []
    
    # Obtener detalles de pedidos entregados
    detalles_pedidos = OrderDetail.objects.filter(
        order__order_status='entregado'
    ).select_related('product', 'product__category')
    
    if detalles_pedidos.exists():
        # Agrupar por producto usando valores y anotaciones
        ventas_por_producto = detalles_pedidos.values(
            'product_id'
        ).annotate(
            cantidad_vendida=Sum('quantity'),
            total_ingresos=Sum(F('quantity') * F('unit_price'))
        ).order_by('-cantidad_vendida')[:5]
        
        # Formatear los resultados
        for venta in ventas_por_producto:
            try:
                # Obtener el objeto Product completo
                producto = Product.objects.get(id=venta['product_id'])
                
                # Agregar los datos de venta al objeto producto
                producto.total_vendido = venta['cantidad_vendida'] or 0
                producto.total_ingresos = venta['total_ingresos'] or 0
                
                productos_mas_vendidos.append(producto)
            except Product.DoesNotExist:
                continue
    
    # Si no hay productos vendidos, mostrar productos populares
    if not productos_mas_vendidos:
        productos_mas_vendidos = Product.objects.filter(
            is_active=True,
            status='disponible'
        ).select_related('category').order_by('-stock')[:5]
        
        # Agregar atributos de venta vacíos
        for producto in productos_mas_vendidos:
            producto.total_vendido = 0
            producto.total_ingresos = 0
    
    # **DATOS REALES PARA GRÁFICO DE VENTAS POR MES**
    # Obtener ventas de los últimos 6 meses
    seis_meses_atras = timezone.now() - timedelta(days=180)
    
    # Ventas por mes (últimos 6 meses)
    ventas_mensuales = []
    meses_labels = []
    
    for i in range(6):
        # Calcular inicio y fin del mes
        fecha_actual = timezone.now() - timedelta(days=30 * i)
        primer_dia_mes = fecha_actual.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        
        if fecha_actual.month == 12:
            ultimo_dia_mes = fecha_actual.replace(year=fecha_actual.year+1, month=1, day=1) - timedelta(days=1)
        else:
            ultimo_dia_mes = fecha_actual.replace(month=fecha_actual.month+1, day=1) - timedelta(days=1)
        
        ultimo_dia_mes = ultimo_dia_mes.replace(hour=23, minute=59, second=59)
        
        # Calcular ventas del mes
        ventas_mes = Order.objects.filter(
            order_status='entregado',
            order_date__range=[primer_dia_mes, ultimo_dia_mes]
        ).aggregate(total=Sum('total_amount'))['total'] or 0
        
        # Formatear nombre del mes
        nombre_mes = primer_dia_mes.strftime('%b')  # Abreviado: Ene, Feb, etc.
        
        ventas_mensuales.insert(0, float(ventas_mes))  # Insertar al inicio para orden correcto
        meses_labels.insert(0, nombre_mes)
    
    # **DATOS REALES PARA GRÁFICO POR SEMANA (últimas 4 semanas)**
    ventas_semanales = []
    semanas_labels = []
    
    for i in range(4):
        # Calcular inicio y fin de la semana
        fecha_actual = timezone.now() - timedelta(weeks=i)
        inicio_semana = fecha_actual - timedelta(days=fecha_actual.weekday())
        fin_semana = inicio_semana + timedelta(days=6)
        
        inicio_semana = inicio_semana.replace(hour=0, minute=0, second=0)
        fin_semana = fin_semana.replace(hour=23, minute=59, second=59)
        
        # Calcular ventas de la semana
        ventas_semana = Order.objects.filter(
            order_status='entregado',
            order_date__range=[inicio_semana, fin_semana]
        ).aggregate(total=Sum('total_amount'))['total'] or 0
        
        # Formatear label de semana
        label_semana = f"Sem {inicio_semana.strftime('%d/%m')}"
        
        ventas_semanales.insert(0, float(ventas_semana))
        semanas_labels.insert(0, label_semana)
    
    # **DATOS  PARA GRÁFICO POR DÍA (últimos 7 días)**
    ventas_diarias = []
    dias_labels = []
    
    for i in range(7):
        # Calcular fecha del día
        fecha_dia = timezone.now() - timedelta(days=i)
        inicio_dia = fecha_dia.replace(hour=0, minute=0, second=0)
        fin_dia = fecha_dia.replace(hour=23, minute=59, second=59)
        
        # Calcular ventas del día
        ventas_dia = Order.objects.filter(
            order_status='entregado',
            order_date__range=[inicio_dia, fin_dia]
        ).aggregate(total=Sum('total_amount'))['total'] or 0
        
        # Formatear label del día
        nombre_dia = fecha_dia.strftime('%a')  # Lun, Mar, etc.
        
        ventas_diarias.insert(0, float(ventas_dia))
        dias_labels.insert(0, nombre_dia)
    
    context = {
        'total_usuarios': total_usuarios,
        'total_productos': total_productos,
        'total_pedidos': total_pedidos,
        'total_ventas': total_ventas,
        'pedidos_pendientes': pedidos_pendientes,
        'pedidos_proceso': pedidos_proceso,
        'pedidos_enviados': pedidos_enviados,
        'pedidos_entregados': pedidos_entregados,
        'pedidos_cancelados': pedidos_cancelados,
        'ultimos_pedidos': ultimos_pedidos,
        'productos_bajo_stock': productos_bajo_stock,
        'usuarios_nuevos': usuarios_nuevos,
        'metodos_pago': metodos_pago,
        'productos_mas_vendidos': productos_mas_vendidos,
        # Datos para gráficos 
        'ventas_mensuales': ventas_mensuales,
        'meses_labels': meses_labels,
        'ventas_semanales': ventas_semanales,
        'semanas_labels': semanas_labels,
        'ventas_diarias': ventas_diarias,
        'dias_labels': dias_labels,
    }
    
    return render(request, 'admin/panel.html', context)

# admin usuarios
@login_required
def lista_usuarios(request):
    if request.user.role != 'administrador':
        return HttpResponseForbidden("Acceso denegado")

    usuarios = User.objects.all().order_by('-date_joined')
    
    # Filtros
    estado = request.GET.get('estado')
    rol = request.GET.get('rol')
    
    if estado == 'activo':
        usuarios = usuarios.filter(is_active=True)
    elif estado == 'inactivo':
        usuarios = usuarios.filter(is_active=False)
    
    if rol:
        usuarios = usuarios.filter(role=rol)
    
    # Estadísticas
    usuarios_active = User.objects.filter(is_active=True).count()
    usuarios_inactive = User.objects.filter(is_active=False).count()
    
    # Paginación
    paginator = Paginator(usuarios, 15)
    page = request.GET.get('page')
    usuarios_paginados = paginator.get_page(page)

    return render(request, 'admin/usuarios.html', {
        'usuarios': usuarios_paginados,
        'usuarios_active': usuarios_active,
        'usuarios_inactive': usuarios_inactive,
    })

@login_required
def toggle_usuario(request, user_id):
    if request.user.role != 'administrador':
        return HttpResponseForbidden("Acceso denegado")

    usuario = get_object_or_404(User, id=user_id)

    if usuario == request.user:
        
        return redirect('admin_usuarios')

    usuario.is_active = not usuario.is_active
    usuario.save()

    action = "activado" if usuario.is_active else "desactivado"
    

    return redirect('admin_usuarios')

@login_required
def cambiar_rol(request, user_id):
    if request.user.role != 'administrador':
        return HttpResponseForbidden("Acceso denegado")

    usuario = get_object_or_404(User, id=user_id)

    if usuario.role == 'administrador':
        usuario.role = 'cliente'
        action = "cliente"
    else:
        usuario.role = 'administrador'
        action = "administrador"

    usuario.save()
    

    return redirect('admin_usuarios')

@login_required
def detalle_usuario(request, user_id):
    if request.user.role != 'administrador':
        return HttpResponseForbidden("Acceso denegado")

    usuario = get_object_or_404(User, id=user_id)
    
    # Pedidos del usuario
    pedidos_usuario = Order.objects.filter(user=usuario).order_by('-order_date')[:10]
    
    # Calcular total gastado
    total_gastado = Order.objects.filter(
        user=usuario, 
        order_status='entregado'
    ).aggregate(total=Sum('total_amount'))['total'] or 0
    

    # Calcular ticket promedio
    total_pedidos = Order.objects.filter(user=usuario).count()
    ticket_promedio = total_gastado / total_pedidos if total_pedidos > 0 else 0

    return render(request, 'admin/detalle_usuario.html', {
        'usuario': usuario,
        'pedidos_usuario': pedidos_usuario,
        'total_gastado': total_gastado,
        'ticket_promedio': ticket_promedio,
        'total_pedidos': total_pedidos,
    })

#admin productos
@login_required
def admin_productos(request):
    if request.user.role != 'administrador':
        return HttpResponseForbidden()

    productos = Product.objects.all().order_by('-created_at')
    
    status_filter = request.GET.get('status')
    categoria_filter = request.GET.get('categoria')
    
    if status_filter:
        productos = productos.filter(status=status_filter)
    
    if categoria_filter:
        productos = productos.filter(category_id=categoria_filter)
    
    paginator = Paginator(productos, 15)
    page = request.GET.get('page')
    productos_paginados = paginator.get_page(page)
    
    categorias = Category.objects.all()

    return render(request, 'admin/productos.html', {
        'productos': productos_paginados,
        'categorias': categorias,
        'status_filter': status_filter,
        'categoria_filter': categoria_filter
    })

@login_required
def crear_producto(request):
    if request.user.role != 'administrador':
        return HttpResponseForbidden()

    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES)
        if form.is_valid():
            producto = form.save()
            return redirect('admin_productos')
        else:
            for error in form.errors.values():
                messages.error(request, error)
    else:
        form = ProductForm()

    return render(request, 'admin/producto_form.html', {
        'form': form,
        'titulo': 'Nuevo Producto'
    })

@login_required
def editar_producto(request, product_id):
    if request.user.role != 'administrador':
        return HttpResponseForbidden()
    
    producto = get_object_or_404(Product, id=product_id)

    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES, instance=producto)
        if form.is_valid():
            producto = form.save()
            
            return redirect('admin_productos')
    else:
        form = ProductForm(instance=producto)

    return render(request, 'admin/editar_producto.html', {
        'form': form,
        'producto': producto,
        'titulo': f'Editar: {producto.name}'
    })

@login_required
def eliminar_producto(request, product_id):
    if request.user.role != 'administrador':
        return HttpResponseForbidden()
    
    producto = get_object_or_404(Product, id=product_id)

    if request.method == 'POST':
        nombre_producto = producto.name
        producto.delete()
        return redirect('admin_productos')

    return render(request, 'admin/eliminar_producto.html', {
        'producto': producto
    })



#admin categorias
@login_required
def admin_categorias(request):
    if request.user.role != 'administrador':
        return HttpResponseForbidden()
    
    # Obtener categorías con conteo de productos usando annotate 
    categorias = Category.objects.all().order_by('name').annotate(
        product_count=Count('product')
    )
    
    # Calcular cuántas categorías tienen productos
    categorias_con_productos = categorias.filter(product_count__gt=0).count()
    
    return render(request, 'admin/categorias.html', {
        'categorias': categorias,
        'categorias_con_productos': categorias_con_productos
    })

@login_required
def crear_categoria(request):
    if request.user.role != 'administrador':
        return HttpResponseForbidden()

    if request.method == 'POST':
        form = CategoryForm(request.POST)
        if form.is_valid():
            categoria = form.save()
            
            return redirect('admin_categorias')
    else:
        form = CategoryForm()

    return render(request, 'admin/crear_categoria.html', {
        'form': form,
        'titulo': 'Nueva Categoría'
    })

@login_required
def eliminar_categoria(request, categoria_id):
    if request.user.role != 'administrador':
        return HttpResponseForbidden()

    categoria = get_object_or_404(Category, id=categoria_id)
    productos_count = Product.objects.filter(category=categoria).count()
    
    if request.method == 'POST':
        if productos_count > 0:
            pass
        else:
            categoria.delete()
            
        return redirect('admin_categorias')

    return render(request, 'admin/eliminar_categoria.html', {
        'categoria': categoria,
        'productos_count': productos_count
    })

# Vistas del carrito
def agregar_al_carrito(request, product_id):
    if not request.user.is_authenticated:
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({
                'success': False,
                'message': 'Debes iniciar sesión para agregar productos al carrito',
                'login_url': reverse('iniciar')
            })
        messages.warning(request, 'Debes iniciar sesión para agregar productos al carrito')
        return redirect('iniciar')
    
    producto = get_object_or_404(Product, id=product_id, is_active=True)
    
    if producto.status != 'disponible' or producto.stock <= 0:
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({
                'success': False,
                'message': f'El producto "{producto.name}" no está disponible'
            })
        messages.error(request, f'El producto "{producto.name}" no está disponible')
        return redirect('index')
    
    carrito = request.session.get('carrito', {})
    product_id_str = str(product_id)
    
    cantidad_actual = carrito.get(product_id_str, {}).get('cantidad', 0)
    
    if cantidad_actual + 1 > producto.stock:
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({
                'success': False,
                'message': f'No hay suficiente stock disponible de "{producto.name}"'
            })
        messages.error(request, f'No hay suficiente stock disponible de "{producto.name}"')
        return redirect('index')
    
    if product_id_str in carrito:
        carrito[product_id_str]['cantidad'] += 1
    else:
        carrito[product_id_str] = {
            'nombre': producto.name,
            'precio': str(producto.price),
            'cantidad': 1,
            'imagen': producto.image.url if producto.image else '',
            'categoria': producto.category.name if producto.category else 'Sin categoría',
            'product_id': product_id
        }
    
    request.session['carrito'] = carrito
    request.session.modified = True
    
    # Calcular total del carrito
    total_items = sum(item['cantidad'] for item in carrito.values())
    total_precio = sum(float(item['precio']) * item['cantidad'] for item in carrito.values())
    
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({
            'success': True,
            'message': f'"{producto.name}" agregado al carrito',
            'total_items': total_items,
            'total_precio': total_precio,
            'producto_nombre': producto.name,
            'producto_precio': str(producto.price),
            'producto_id': product_id,
            'carrito_html': get_carrito_html(carrito, total_precio)

        })
    
    messages.success(request, f'"{producto.name}" agregado al carrito')
    
    if request.GET.get('continue'):
        return redirect('index')
    return redirect('ver_carrito')

def ver_carrito(request):
    if not request.user.is_authenticated:
        messages.warning(request, 'Debes iniciar sesión para ver el carrito')
        return redirect('iniciar')
    
    carrito = request.session.get('carrito', {})
    total = Decimal('0')
    
    for key, item in carrito.items():
        try:
            precio = Decimal(item['precio'])
            cantidad = int(item['cantidad'])
            item['subtotal'] = precio * cantidad
            total += item['subtotal']
            item['subtotal_formatted'] = f"{item['subtotal']:.2f}"
        except (ValueError, KeyError):
            continue
    
    return render(request, 'carrito/ver_carrito.html', {
        'carrito': carrito,
        'total': total,
        'total_formatted': f"{total:.2f}"
    })

def eliminar_del_carrito(request, product_id):
    carrito = request.session.get('carrito', {})
    product_id_str = str(product_id)
    
    if product_id_str in carrito:
        producto_nombre = carrito[product_id_str]['nombre']
        del carrito[product_id_str]
        request.session['carrito'] = carrito
        request.session.modified = True
        messages.success(request, f'"{producto_nombre}" eliminado del carrito')
    
    return redirect('ver_carrito')

def vaciar_carrito(request):
    if 'carrito' in request.session:
        del request.session['carrito']
        messages.info(request, 'Carrito vaciado correctamente')
    
    return redirect('ver_carrito')

def sumar_cantidad(request, product_id):
    carrito = request.session.get('carrito', {})
    product_id_str = str(product_id)
    
    if product_id_str in carrito:
        try:
            producto = Product.objects.get(id=product_id)
            if carrito[product_id_str]['cantidad'] + 1 > producto.stock:
                messages.error(request, f'No hay suficiente stock disponible de "{producto.name}"')
                return redirect('ver_carrito')
        except Product.DoesNotExist:
            pass
        
        carrito[product_id_str]['cantidad'] += 1
        request.session['carrito'] = carrito
        request.session.modified = True
    
    return redirect('ver_carrito')

def restar_cantidad(request, product_id):
    carrito = request.session.get('carrito', {})
    product_id_str = str(product_id)
    
    if product_id_str in carrito:
        carrito[product_id_str]['cantidad'] -= 1
        
        if carrito[product_id_str]['cantidad'] <= 0:
            producto_nombre = carrito[product_id_str]['nombre']
            del carrito[product_id_str]
            messages.info(request, f'"{producto_nombre}" eliminado del carrito')
        
        request.session['carrito'] = carrito
        request.session.modified = True
    
    return redirect('ver_carrito')

def debug_context(request):
    """
    Vista para depurar qué variables están disponibles en el template
    """
    
    
    # Crear un contexto manualmente
    context = RequestContext(request)
    
    # Mostrar todas las variables disponibles
    debug_info = {
        'variables_disponibles': list(context.flatten().keys()),
        'carrito_cantidad': context.get('carrito_cantidad', 'NO DISPONIBLE'),
        'carrito_total': context.get('carrito_total', 'NO DISPONIBLE'),
        'carrito_items': context.get('carrito_items', 'NO DISPONIBLE'),
        'categorias_menu': context.get('categorias_menu', 'NO DISPONIBLE'),
    }
    
    return JsonResponse(debug_info)

# html del carrito 
def get_carrito_html(carrito, total_precio):
    """Genera HTML para el dropdown del carrito"""
    if not carrito:
        return '''
        <div class="text-center py-3">
            <i class="fas fa-shopping-cart fa-2x text-muted mb-3"></i>
            <p class="mb-0">Tu carrito está vacío</p>
        </div>
        '''
    
    html = '''
    <div class="d-flex justify-content-between align-items-center mb-2">
        <h6 class="dropdown-header mb-0">Tu Carrito</h6>
        <button type="button" class="btn btn-link btn-sm text-danger p-0 vaciar-carrito-btn" 
                title="Vaciar carrito" data-bs-toggle="tooltip">
            <i class="fas fa-trash-alt"></i>
        </button>
    </div>
    '''
    
    for key, item in carrito.items():
        imagen_html = ''
        if item.get('imagen'):
            imagen_html = f'<img src="{item["imagen"]}" alt="{item["nombre"]}" class="me-2" style="width: 40px; height: 40px; object-fit: cover;">'
        
        html += f'''
        <div class="d-flex justify-content-between align-items-center mb-2 cart-item" data-product-id="{key}">
            <div class="d-flex align-items-center">
                {imagen_html}
                <div>
                    <small class="d-block">{item.get('nombre', '')[:20]}</small>
                    <small class="text-muted">${item.get('precio', '0')} c/u</small>
                </div>
            </div>
            
            <div class="d-flex align-items-center">
                <button type="button" class="btn btn-outline-secondary btn-sm restar-cantidad-btn p-1" 
                        style="width: 30px; height: 30px;" title="Reducir cantidad">
                    <i class="fas fa-minus"></i>
                </button>
                
                <span class="mx-2 cantidad-actual" style="min-width: 20px; text-align: center;">
                    {item.get('cantidad', 0)}
                </span>
                
                <button type="button" class="btn btn-outline-secondary btn-sm sumar-cantidad-btn p-1" 
                        style="width: 30px; height: 30px;" title="Aumentar cantidad">
                    <i class="fas fa-plus"></i>
                </button>
                
                <button type="button" class="btn btn-link btn-sm text-danger eliminar-producto-btn ms-2 p-0" 
                        title="Eliminar producto" data-product-id="{key}">
                    <i class="fas fa-times"></i>
                </button>
            </div>
        </div>
        '''
    
    html += f'''
    <hr>
    <div class="d-flex justify-content-between mb-3">
        <strong>Total:</strong>
        <strong class="text-success">$<span id="cart-total-dropdown">{total_precio:.2f}</span></strong>
    </div>
    
    <div class="d-grid gap-2">
        <a href="/carrito/" class="btn btn-primary btn-sm">
            <i class="fas fa-shopping-cart me-1"></i>Ver Carrito Completo
        </a>
        <a href="/checkout/" class="btn btn-success btn-sm">
            <i class="fas fa-credit-card me-1"></i>Finalizar Compra
        </a>
    </div>
    '''
    
    return html

#carrito ajax
def sumar_cantidad_ajax(request, product_id):
    """Sumar cantidad de un producto en el carrito (AJAX) - Sin mensajes"""
    if not request.user.is_authenticated:
        return JsonResponse({
            'success': False,
            'message': ''
        })
    
    carrito = request.session.get('carrito', {})
    product_id_str = str(product_id)
    
    if product_id_str not in carrito:
        return JsonResponse({
            'success': False,
            'message': ''
        })
    
    try:
        producto = Product.objects.get(id=product_id, is_active=True)
        
        # Verificar stock disponible
        if carrito[product_id_str]['cantidad'] + 1 > producto.stock:
            return JsonResponse({
                'success': False,
                'message': ''
            })
        
        # Sumar cantidad
        carrito[product_id_str]['cantidad'] += 1
        
        request.session['carrito'] = carrito
        request.session.modified = True
        
        # Calcular nuevos totales
        total_items = sum(item['cantidad'] for item in carrito.values())
        total_precio = sum(float(item['precio']) * item['cantidad'] for item in carrito.values())
        
        return JsonResponse({
            'success': True,
            'nueva_cantidad': carrito[product_id_str]['cantidad'],
            'total_items': total_items,
            'total_precio': total_precio,
            'carrito_html': get_carrito_html(carrito, total_precio)
        })
        
    except Product.DoesNotExist:
        return JsonResponse({
            'success': False,
            'message': ''
        })

def restar_cantidad_ajax(request, product_id):
    """Restar cantidad de un producto en el carrito (AJAX) - Sin mensajes"""
    if not request.user.is_authenticated:
        return JsonResponse({
            'success': False,
            'message': ''
        })
    
    carrito = request.session.get('carrito', {})
    product_id_str = str(product_id)
    
    if product_id_str not in carrito:
        return JsonResponse({
            'success': False,
            'message': ''
        })
    
    # Restar cantidad
    carrito[product_id_str]['cantidad'] -= 1
    
    eliminado = False
    
    # Si la cantidad llega a 0, eliminar del carrito
    if carrito[product_id_str]['cantidad'] <= 0:
        del carrito[product_id_str]
        eliminado = True
    
    request.session['carrito'] = carrito
    request.session.modified = True
    
    # Calcular nuevos totales
    total_items = sum(item['cantidad'] for item in carrito.values())
    total_precio = sum(float(item['precio']) * item['cantidad'] for item in carrito.values())
    
    return JsonResponse({
        'success': True,
        'nueva_cantidad': 0 if eliminado else carrito.get(product_id_str, {}).get('cantidad', 0),
        'eliminado': eliminado,
        'total_items': total_items,
        'total_precio': total_precio,
        'carrito_html': get_carrito_html(carrito, total_precio)
    })

def eliminar_carrito_ajax(request, product_id):
    """Eliminar un producto específico del carrito (AJAX) - Sin mensajes"""
    if not request.user.is_authenticated:
        return JsonResponse({
            'success': False,
            'message': ''
        })
    
    carrito = request.session.get('carrito', {})
    product_id_str = str(product_id)
    
    if product_id_str in carrito:
        del carrito[product_id_str]
        
        request.session['carrito'] = carrito
        request.session.modified = True
        
        # Calcular nuevos totales
        total_items = sum(item['cantidad'] for item in carrito.values())
        total_precio = sum(float(item['precio']) * item['cantidad'] for item in carrito.values())
        
        return JsonResponse({
            'success': True,
            'total_items': total_items,
            'total_precio': total_precio,
            'carrito_html': get_carrito_html(carrito, total_precio)
        })
    
    return JsonResponse({
        'success': False,
        'message': ''
    })

def vaciar_carrito_ajax(request):
    """Vaciar completamente el carrito (AJAX) - Sin mensajes"""
    if not request.user.is_authenticated:
        return JsonResponse({
            'success': False,
            'message': ''
        })
    
    if 'carrito' in request.session:
        del request.session['carrito']
        request.session.modified = True
        
        # Carrito vacío
        carrito_vacio = {}
        total_precio = 0
        
        return JsonResponse({
            'success': True,
            'total_items': 0,
            'total_precio': total_precio,
            'carrito_html': get_carrito_html(carrito_vacio, total_precio)
        })
    
    return JsonResponse({
        'success': False,
        'message': ''
    })

def get_carrito_ajax(request):
    """Obtener el estado actual del carrito via AJAX"""
    if not request.user.is_authenticated:
        return JsonResponse({
            'success': False,
            'message': 'Debes iniciar sesión'
        })
    
    carrito = request.session.get('carrito', {})
    
    # Calcular totales
    total_items = sum(item.get('cantidad', 0) for item in carrito.values())
    total_precio = sum(float(item.get('precio', 0)) * item.get('cantidad', 0) for item in carrito.values())
    
    return JsonResponse({
        'success': True,
        'total_items': total_items,
        'total_precio': total_precio,
        'carrito_html': get_carrito_html(carrito, total_precio)
    })

# Pedido
@login_required
def checkout(request):
    carrito = request.session.get('carrito', {})
    
    if not carrito:
        messages.warning(request, 'Tu carrito está vacío')
        return redirect('index')
    
    # Validar productos y stock (tu código existente)
    productos_sin_stock = []
    for product_id_str, item in carrito.items():
        try:
            producto = Product.objects.get(id=int(product_id_str))
            if producto.stock < item['cantidad']:
                productos_sin_stock.append(producto.name)
        except (Product.DoesNotExist, ValueError):
            productos_sin_stock.append(f"Producto ID: {product_id_str}")
    
    if productos_sin_stock:
        messages.error(request, f'Stock insuficiente para: {", ".join(productos_sin_stock)}')
        return redirect('ver_carrito')
    
    # Calcular total (tu código existente)
    total = Decimal('0')
    for item in carrito.values():
        try:
            precio = Decimal(item['precio'])
            cantidad = int(item['cantidad'])
            item['subtotal'] = precio * cantidad
            item['subtotal_formatted'] = f"{item['subtotal']:.2f}"
            total += item['subtotal']
        except (ValueError, KeyError):
            continue
    
    initial_data = {}
    if request.user.address:
        initial_data['shipping_address'] = request.user.address
    
    if request.method == 'POST':
        form = CheckoutForm(request.POST, request.FILES, initial=initial_data)
        
        if form.is_valid():
            # VALIDACIÓN ADICIONAL: Verificar que haya coordenadas
            lat = form.cleaned_data.get('lat')
            lng = form.cleaned_data.get('lng')
            shipping_address = form.cleaned_data.get('shipping_address', '').strip()
            
            if not lat or not lng:
                messages.error(request, 'Por favor selecciona tu ubicación en el mapa')
                return render(request, 'carrito/checkout.html', {
                    'form': form,
                    'total': total,
                    'total_formatted': f"{total:.2f}",
                    'carrito': carrito
                })
            
            if not shipping_address:
                messages.error(request, 'Por favor ingresa tu dirección completa')
                return render(request, 'carrito/checkout.html', {
                    'form': form,
                    'total': total,
                    'total_formatted': f"{total:.2f}",
                    'carrito': carrito
                })
            
            # Validar y arreglar coordenadas
            valid_lat, valid_lng = validate_and_fix_coordinates(lat, lng, shipping_address)
            
            if not valid_lat or not valid_lng:
                messages.error(request, 
                    'Las coordenadas de ubicación no son válidas para Maracay. '
                    'Por favor, selecciona tu ubicación en el mapa nuevamente o '
                    'escribe una dirección más específica en Maracay.')
                return render(request, 'carrito/checkout.html', {
                    'form': form,
                    'total': total,
                    'total_formatted': f"{total:.2f}",
                    'carrito': carrito
                })
            
            # Usar clean_venezuelan_address completamente
            shipping_address = clean_venezuelan_address(shipping_address)
            
            # Coordenadas de la tienda para comparar
            TIENDA_COORDS = {
                'lat': 10.25219,
                'lng': -67.60662,
            }
            
            # Verificar que las coordenadas no sean las mismas que la tienda
            if abs(valid_lat - TIENDA_COORDS['lat']) < 0.0001 and abs(valid_lng - TIENDA_COORDS['lng']) < 0.0001:
                messages.error(request, 
                    'La ubicación seleccionada es la misma que nuestra tienda. '
                    'Por favor, selecciona tu dirección real en el mapa.')
                return render(request, 'carrito/checkout.html', {
                    'form': form,
                    'total': total,
                    'total_formatted': f"{total:.2f}",
                    'carrito': carrito
                })
            
            with transaction.atomic():
                order = Order.objects.create(
                    user=request.user,
                    total_amount=Decimal('0'),
                    payment_method=form.cleaned_data['payment_method'],
                    shipping_address=shipping_address,  # Usar la dirección limpia
                    lat=valid_lat,  #  Usar coordenadas validadas
                    lng=valid_lng,  #  Usar coordenadas validadas
                    order_status='pendiente'
                )
                
                # Si hay comprobante, guardarlo
                if form.cleaned_data.get('payment_voucher'):
                    order.payment_voucher = form.cleaned_data['payment_voucher']
                    order.save()
                
                total_order = Decimal('0')
                
                # Crear detalles del pedido
                for product_id_str, item in carrito.items():
                    producto = Product.objects.select_for_update().get(id=int(product_id_str))
                    
                    OrderDetail.objects.create(
                        order=order,
                        product=producto,
                        quantity=item['cantidad'],
                        unit_price=Decimal(item['precio'])
                    )
                    
                    # Actualizar stock
                    producto.stock -= item['cantidad']
                    if producto.stock <= 0:
                        producto.status = 'agotado'
                    producto.save()
                    
                    total_order += Decimal(item['precio']) * item['cantidad']
                
                # Actualizar total del pedido
                order.total_amount = total_order
                order.save()
                
                # Limpiar carrito
                if 'carrito' in request.session:
                    del request.session['carrito']
                
                messages.success(request, f'¡Pedido #{order.id} realizado con éxito!')
                return redirect('detalle_pedido', order_id=order.id)
    
    else:
        form = CheckoutForm(initial=initial_data)
    
    return render(request, 'carrito/checkout.html', {
        'form': form,
        'total': total,
        'total_formatted': f"{total:.2f}",
        'carrito': carrito
    })

@login_required
def detalle_pedido(request, order_id):
    order = get_object_or_404(Order, id=order_id, user=request.user)
    
    detalles = order.details.select_related('product').all()
    
    for d in detalles:
        d.subtotal = d.quantity * d.unit_price
        d.subtotal_formatted = f"{d.subtotal:.2f}"

    return render(request, 'pedido/detalle.html', {
        'order': order,
        'detalles': detalles,
        'total_formatted': f"{order.total_amount:.2f}"
    })

def clean_venezuelan_address(address):
    """
    Limpia direcciones venezolanas eliminando información redundante
    """
    if not address:
        return address
    
    # Eliminar "Venezuela" al final
    if address.endswith(', Venezuela'):
        address = address[:-11].strip()
    
    # Eliminar códigos postales al final (4 dígitos)
    import re
    address = re.sub(r', \d{4}$', '', address)
    
    # Simplificar términos
    replacements = {
        'Avenida': 'Av.',
        'Carretera': 'Carr.',
        'Urbanización': 'Urb.',
        'Sector': 'Sect.',
        'Municipio': 'Mcpio.',
        'Parroquia': 'Pq.',
        'Estado': 'Edo.',
    }
    
    for old, new in replacements.items():
        address = address.replace(old, new)
    
    return address.strip()

def validate_and_fix_coordinates(lat, lng, shipping_address):
    """
    Valida y corrige coordenadas si es necesario
    """
    try:
        lat_float = float(lat) if lat else None
        lng_float = float(lng) if lng else None
        
        # Coordenadas de referencia para Maracay, Venezuela
        MARACAY_BOUNDS = {
            'min_lat': 10.1,
            'max_lat': 10.3,
            'min_lng': -67.7,
            'max_lng': -67.5
        }
        
        # Validar que las coordenadas estén dentro de un rango razonable para Maracay
        if lat_float and lng_float:
            # Verificar que no sean coordenadas (0,0) o nulas
            if lat_float == 0 and lng_float == 0:
                print(f"Coordenadas (0,0): {lat_float}, {lng_float}")
                return None, None
            
            # Verificar que estén dentro del rango de Maracay
            if (MARACAY_BOUNDS['min_lat'] <= lat_float <= MARACAY_BOUNDS['max_lat'] and
                MARACAY_BOUNDS['min_lng'] <= lng_float <= MARACAY_BOUNDS['max_lng']):
                return lat_float, lng_float
            else:
                print(f"Coordenadas fuera de rango de Maracay: {lat_float}, {lng_float}")
                # Intentar con un rango más amplio para Venezuela
                VENEZUELA_BOUNDS = {
                    'min_lat': 0.6,   # Punto más al sur
                    'max_lat': 12.2,  # Punto más al norte
                    'min_lng': -73.4, # Punto más al oeste  
                    'max_lng': -59.8  # Punto más al este
                }
                
                if (VENEZUELA_BOUNDS['min_lat'] <= lat_float <= VENEZUELA_BOUNDS['max_lat'] and
                    VENEZUELA_BOUNDS['min_lng'] <= lng_float <= VENEZUELA_BOUNDS['max_lng']):
                    print(f"Coordenadas dentro de Venezuela: {lat_float}, {lng_float}")
                    return lat_float, lng_float
                else:
                    print(f"Coordenadas fuera de Venezuela: {lat_float}, {lng_float}")
                    return None, None
        
        return lat_float, lng_float
        
    except (ValueError, TypeError) as e:
        print(f"Error convirtiendo coordenadas: {e}")
        return None, None
    
def validate_venezuelan_address(address):
    """
    Valida que una dirección sea probablemente venezolana
    """
    if not address or len(address) < 10:
        return False
    
    address_lower = address.lower()
    
    # Patrones típicos de direcciones venezolanas
    patterns = [
        r'av\.?\s',
        r'urb\.?\s',
        r'calle\s',
        r'sect\.?\s',
        r'carr\.?\s',
        r'edificio',
        r'torre\s',
        r'piso\s',
        r'apartamento',
        r'casa\s#',
        r'quinta\s',
        r'manzana',
        r'lote\s',
        r'residencias',
        r'conjunto\s',
    ]
    
    import re
    for pattern in patterns:
        if re.search(pattern, address_lower):
            return True
    
    # Verificar si contiene Maracay o ciudades cercanas
    venezuelan_cities = [
        'maracay', 'turmero', 'cagua', 'villa de cura', 'san sebastián',
        'el limón', 'santa rita', 'la victoria', 'palo negro'
    ]
    
    for city in venezuelan_cities:
        if city in address_lower:
            return True
    
    # Si no coincide con patrones pero tiene al menos 15 caracteres, aceptar
    return len(address) >= 15

@login_required
def seguimiento_pedido(request, order_id):
    order = get_object_or_404(Order, id=order_id, user=request.user)
    
    estados = {
        'pendiente': {
            'porcentaje': 20, 
            'icono': 'fas fa-clock', 
            'color': 'warning',
            'mensaje': 'Pedido recibido, estamos verificando el pago'
        },
        'en proceso': {
            'porcentaje': 40, 
            'icono': 'fas fa-cogs', 
            'color': 'info',
            'mensaje': 'Preparando tu pedido'
        },
        'enviado': {
            'porcentaje': 70, 
            'icono': 'fas fa-shipping-fast', 
            'color': 'primary',
            'mensaje': 'Tu pedido está en camino'
        },
        'entregado': {
            'porcentaje': 100, 
            'icono': 'fas fa-check-circle', 
            'color': 'success',
            'mensaje': '¡Pedido entregado!'
        },
        'cancelado': {
            'porcentaje': 0, 
            'icono': 'fas fa-times-circle', 
            'color': 'danger',
            'mensaje': 'Pedido cancelado'
        }
    }
    
    estado_actual = estados.get(order.order_status, estados['pendiente'])
    
    # Verificar si tiene coordenadas válidas
    tiene_coordenadas = order.lat is not None and order.lng is not None
    
    # Coordenadas de la tienda (Galería Plaza, Maracay)
    tienda_coords = {
        'lat': 10.25219,
        'lng': -67.60662,
        'direccion': 'Av. Bolívar, Galería Plaza, Maracay'
    }
    
    #DEBUG: Imprimir coordenadas para verificar
    print(f"DEBUG - Order ID: {order.id}")
    print(f"DEBUG - Cliente coordenadas: {order.lat}, {order.lng}")
    print(f"DEBUG - Tienda coordenadas: {tienda_coords['lat']}, {tienda_coords['lng']}")

    # Validar mejor las coordenadas
    tiene_coordenadas = False
    
    if order.lat is not None and order.lng is not None:
        # Validar que no sean (0,0) o nulas
        if order.lat != 0 and order.lng != 0:
            # Validar que no sean las mismas que la tienda
            if abs(float(order.lat) - tienda_coords['lat']) > 0.001 or \
               abs(float(order.lng) - tienda_coords['lng']) > 0.001:
                tiene_coordenadas = True
    
    # Calcular distancia aproximada si tiene coordenadas
    distancia_km = None
    tiempo_estimado = None
    
    if tiene_coordenadas:
        # Fórmula de Haversine para calcular distancia 
        from math import radians, sin, cos, sqrt, atan2
        
        lat1 = radians(float(tienda_coords['lat']))
        lon1 = radians(float(tienda_coords['lng']))
        lat2 = radians(float(order.lat))
        lon2 = radians(float(order.lng))
        
        # Radio de la Tierra en kilómetros
        R = 6371.0
        
        dlon = lon2 - lon1
        dlat = lat2 - lat1
        
        a = sin(dlat / 2)**2 + cos(lat1) * cos(lat2) * sin(dlon / 2)**2
        c = 2 * atan2(sqrt(a), sqrt(1 - a))
        
        distancia_km = round(R * c, 1)
        
        # Estimación de tiempo (promedio 30 km/h en ciudad)
        if distancia_km > 0:
            tiempo_estimado = round((distancia_km / 30) * 60)  # en minutos
            if tiempo_estimado < 15:
                tiempo_estimado = 15  # Mínimo 15 minutos
    
    # Limpiar la dirección antes de pasarla al template
    if order.shipping_address:
        order.shipping_address = clean_venezuelan_address(order.shipping_address)
    
    # Agregar información de debug para desarrollo
    debug_info = {
        'tiene_coordenadas': tiene_coordenadas,
        'coordenadas_cliente': f"{order.lat}, {order.lng}" if order.lat and order.lng else "No disponible",
        'coordenadas_tienda': f"{tienda_coords['lat']}, {tienda_coords['lng']}",
        'distancia_calculada': distancia_km,
        'es_misma_ubicacion': tiene_coordenadas and (abs(float(order.lat) - tienda_coords['lat']) < 0.001 and 
                                                      abs(float(order.lng) - tienda_coords['lng']) < 0.001)
    }

    context = {
        'order': order,
        'estado_actual': estado_actual,
        'estados': estados,
        'tiene_coordenadas': tiene_coordenadas,
        'tienda_coords': tienda_coords,
        'distancia_km': distancia_km,
        'tiempo_estimado': tiempo_estimado,
        'debug_info': debug_info,  
    }
    
    return render(request, 'pedido/seguimiento.html', context)

@login_required
def historial_pedidos(request):
    # Obtener todos los pedidos del usuario
    pedidos = Order.objects.filter(user=request.user).order_by('-order_date')
    
    # Filtrar por estado si se especifica
    estado = request.GET.get('estado')
    if estado:
        pedidos = pedidos.filter(order_status=estado)
    
    # Paginación
    paginator = Paginator(pedidos, 10)  # 10 pedidos por página
    page = request.GET.get('page')
    pedidos_paginados = paginator.get_page(page)
    
    # Calcular estadísticas
    total_pedidos = Order.objects.filter(user=request.user).count()
    total_gastado = Order.objects.filter(
        user=request.user, 
        order_status='entregado'
    ).aggregate(total=Sum('total_amount'))['total'] or 0
    
    pedidos_entregados = Order.objects.filter(
        user=request.user, 
        order_status='entregado'
    ).count()
    
    pedidos_pendientes = Order.objects.filter(
        user=request.user
    ).exclude(
        order_status__in=['entregado', 'cancelado']
    ).count()
    
    context = {
        'pedidos': pedidos_paginados,
        'total_pedidos': total_pedidos,
        'total_gastado': total_gastado,
        'pedidos_entregados': pedidos_entregados,
        'pedidos_pendientes': pedidos_pendientes,
    }
    
    return render(request, 'usuario/historial_pedidos.html', context)

#admin pedidos
@login_required
def admin_pedidos(request):
    if request.user.role != 'administrador':
        return HttpResponseForbidden("Acceso denegado")

    # Obtener todos los pedidos
    pedidos = Order.objects.select_related('user').order_by('-order_date')
    
    # Aplicar filtros
    estado = request.GET.get('estado')
    fecha_desde = request.GET.get('fecha_desde')
    fecha_hasta = request.GET.get('fecha_hasta')
    query = request.GET.get('q')
    
    if estado:
        pedidos = pedidos.filter(order_status=estado)
    
    if fecha_desde:
        pedidos = pedidos.filter(order_date__gte=fecha_desde)
    
    if fecha_hasta:
        pedidos = pedidos.filter(order_date__lte=fecha_hasta)
    
    if query:
        pedidos = pedidos.filter(
            Q(id__icontains=query) |
            Q(user__username__icontains=query) |
            Q(user__first_name__icontains=query) |
            Q(user__last_name__icontains=query) |
            Q(user__email__icontains=query)
        )
    
    # Calcular estadísticas
    total_pedidos = Order.objects.count()
    pedidos_pendientes = Order.objects.filter(order_status='pendiente').count()
    pedidos_proceso = Order.objects.filter(order_status='en proceso').count()
    pedidos_enviados = Order.objects.filter(order_status='enviado').count()
    pedidos_entregados = Order.objects.filter(order_status='entregado').count()
    pedidos_cancelados = Order.objects.filter(order_status='cancelado').count()
    
    # Paginación
    paginator = Paginator(pedidos, 20)
    page = request.GET.get('page')
    pedidos_paginados = paginator.get_page(page)
    
    context = {
        'pedidos': pedidos_paginados,
        'total_pedidos': total_pedidos,
        'pedidos_pendientes': pedidos_pendientes,
        'pedidos_proceso': pedidos_proceso,
        'pedidos_enviados': pedidos_enviados,
        'pedidos_entregados': pedidos_entregados,
        'pedidos_cancelados': pedidos_cancelados,
    }
    
    return render(request, 'admin/pedidos.html', context)

@login_required
def detalle_pedido_admin(request, order_id):
    if request.user.role != 'administrador':
        return HttpResponseForbidden("Acceso denegado")

    order = get_object_or_404(Order, id=order_id)
    detalles = order.details.select_related('product').all()
    
    # Calcular subtotales
    for d in detalles:
        d.subtotal = d.quantity * d.unit_price
        d.subtotal_formatted = f"{d.subtotal:.2f}"
    
    # Verificar si existe comprobante
    tiene_comprobante = order.payment_voucher and order.payment_voucher.name
    
    # Obtener estados disponibles (excluyendo el actual)
    estados_disponibles = [
        (key, value) for key, value in Order.STATUS_CHOICES 
        if key != order.order_status
    ]
    
    context = {
        'order': order,
        'detalles': detalles,
        'estados_disponibles': estados_disponibles,
        'tiene_comprobante': tiene_comprobante,
    }
    
    return render(request, 'admin/detalle_pedido_admin.html', context)

@login_required
def subir_comprobante(request):
    """Vista para que el cliente suba o actualice el comprobante de pago"""
    if request.method == 'POST':
        order_id = request.POST.get('order_id')
        comprobante = request.FILES.get('comprobante')
        
        if not order_id or not comprobante:
            return JsonResponse({
                'success': False,
                'message': 'Faltan datos requeridos'
            })
        
        # Verificar que el pedido pertenezca al usuario
        try:
            order = Order.objects.get(id=order_id, user=request.user)
        except Order.DoesNotExist:
            return JsonResponse({
                'success': False,
                'message': 'Pedido no encontrado'
            })
        
        # Validar que no sea pago en efectivo
        if order.payment_method == 'efectivo':
            return JsonResponse({
                'success': False,
                'message': 'Este pedido es de pago en efectivo'
            })
        
        # Validar que el pedido no esté cancelado
        if order.order_status == 'cancelado':
            return JsonResponse({
                'success': False,
                'message': 'No puedes subir comprobante a un pedido cancelado'
            })
        
        # Validar que el comprobante no esté ya aprobado
        if order.voucher_approved:
            return JsonResponse({
                'success': False,
                'message': 'El comprobante ya fue aprobado y no se puede modificar'
            })
        
        # Validar tipo de archivo
        allowed_types = ['image/jpeg', 'image/png', 'image/jpg', 'application/pdf']
        if comprobante.content_type not in allowed_types:
            return JsonResponse({
                'success': False,
                'message': 'Formato no válido. Solo JPG, PNG o PDF.'
            })
        
        # Validar tamaño (5MB)
        if comprobante.size > 5 * 1024 * 1024:
            return JsonResponse({
                'success': False,
                'message': 'El archivo es demasiado grande. Máximo 5MB.'
            })
        
        try:
            # Guardar el comprobante
            order.payment_voucher = comprobante
            order.voucher_approved = False  # Resetear aprobación
            order.save()
            
            # Crear mensaje de log
            if order.payment_voucher:
                action = "actualizado" if order.payment_voucher else "subido"
            else:
                action = "subido"
            
            # Aquí podrías agregar notificación al administrador si quieres
            
            return JsonResponse({
                'success': True,
                'message': f'Comprobante {action} correctamente. El administrador lo revisará pronto.'
            })
            
        except Exception as e:
            return JsonResponse({
                'success': False,
                'message': f'Error al guardar el comprobante: {str(e)}'
            })
    
    return JsonResponse({
        'success': False,
        'message': 'Método no permitido'
    })

@login_required
def aprobar_comprobante(request, order_id):
    """Vista para aprobar el comprobante de pago de un pedido"""
    if request.user.role != 'administrador':
        return HttpResponseForbidden("Acceso denegado")
    
    order = get_object_or_404(Order, id=order_id)
    
    if request.method == 'POST':
        # Solo aprobar si existe comprobante y no está ya aprobado
        if order.payment_voucher and not order.voucher_approved:
            order.voucher_approved = True
            order.save()
            
            return JsonResponse({
                'success': True,
                'message': f'Comprobante del pedido #{order.id} aprobado correctamente'
            })
        else:
            return JsonResponse({
                'success': False,
                'message': 'No se puede aprobar el comprobante (ya está aprobado o no existe)'
            })
    
    return JsonResponse({
        'success': False,
        'message': 'Método no permitido'
    })

@login_required
def actualizar_estado_pedido(request, order_id):
    """Actualizar el estado de un pedido individual"""
    if request.user.role != 'administrador':
        return HttpResponseForbidden("Acceso denegado")
    
    pedido = get_object_or_404(Order, id=order_id)
    
    if request.method == 'POST':
        nuevo_estado = request.POST.get('estado')
        confirmar = request.POST.get('confirmar', 'false') == 'true'
        
        # Validar que el estado sea válido
        estados_validos = dict(Order.STATUS_CHOICES).keys()
        if nuevo_estado not in estados_validos:
            return JsonResponse({'success': False, 'message': 'Estado no válido'})
        
        # Si se está cancelando, pedir confirmación
        if nuevo_estado == 'cancelado' and not confirmar:
            return JsonResponse({
                'success': False, 
                'needs_confirmation': True,
                'message': f'¿Estás seguro de cancelar el pedido #{pedido.id}?'
            })
        
        # Si se está cancelando y ya fue entregado, no permitir
        if nuevo_estado == 'cancelado' and pedido.order_status == 'entregado':
            return JsonResponse({
                'success': False,
                'message': 'No se puede cancelar un pedido ya entregado'
            })
        
        # Guardar el estado anterior
        estado_anterior = pedido.order_status
        
        # Actualizar el estado
        pedido.order_status = nuevo_estado
        
        # Si se cancela un pedido que estaba en proceso o enviado, devolver stock
        if nuevo_estado == 'cancelado' and estado_anterior in ['pendiente', 'en proceso', 'enviado']:
            for detalle in pedido.details.all():
                producto = detalle.product
                producto.stock += detalle.quantity
                
                # Si el producto estaba agotado y ahora tiene stock, cambiar estado
                if producto.status == 'agotado' and producto.stock > 0:
                    producto.status = 'disponible'
                
                producto.save()
        
        # Si se marca como entregado, registrar fecha de entrega
        if nuevo_estado == 'entregado' and estado_anterior != 'entregado':
            from django.utils import timezone
            # Aquí podrías agregar un campo 'fecha_entrega' si lo necesitas
            # pedido.fecha_entrega = timezone.now()
        
        pedido.save()
        
        # Preparar respuesta
        response_data = {
            'success': True,
            'message': f'Estado del pedido #{pedido.id} actualizado a "{pedido.get_order_status_display()}"',
            'nuevo_estado': nuevo_estado,
            'nuevo_estado_display': pedido.get_order_status_display(),
            'color_clase': {
                'pendiente': 'warning',
                'en proceso': 'info', 
                'enviado': 'primary',
                'entregado': 'success',
                'cancelado': 'danger'
            }.get(nuevo_estado, 'secondary')
        }
        
        return JsonResponse(response_data)
    
    return JsonResponse({'success': False, 'message': 'Método no permitido'})

@login_required
def seguimiento_pedido_admin(request, order_id):
    """Vista de seguimiento para administradores - SOLO MAPA"""
    if request.user.role != 'administrador':
        return HttpResponseForbidden("Acceso denegado")

    order = get_object_or_404(Order, id=order_id)
    
    # Información básica del estado
    estados_display = {
        'pendiente': {'color': 'warning', 'icono': 'fas fa-clock'},
        'en proceso': {'color': 'info', 'icono': 'fas fa-cogs'},
        'enviado': {'color': 'primary', 'icono': 'fas fa-shipping-fast'},
        'entregado': {'color': 'success', 'icono': 'fas fa-check-circle'},
        'cancelado': {'color': 'danger', 'icono': 'fas fa-times-circle'}
    }
    
    estado_info = estados_display.get(order.order_status, estados_display['pendiente'])
    
    # Verificar si tiene coordenadas válidas
    tiene_coordenadas = order.lat is not None and order.lng is not None
    
    # Coordenadas de la tienda (Galería Plaza, Maracay)
    tienda_coords = {
        'lat': 10.25219,
        'lng': -67.60662,
        'direccion': 'Galería Plaza, Maracay'
    }
    
    # Calcular distancia aproximada si tiene coordenadas
    distancia_km = None
    tiempo_estimado = None
    
    if tiene_coordenadas and order.lat != 0 and order.lng != 0:
        # Fórmula de Haversine para calcular distancia
        from math import radians, sin, cos, sqrt, atan2
        
        lat1 = radians(float(tienda_coords['lat']))
        lon1 = radians(float(tienda_coords['lng']))
        lat2 = radians(float(order.lat))
        lon2 = radians(float(order.lng))
        
        R = 6371.0  # Radio de la Tierra en kilómetros
        
        dlon = lon2 - lon1
        dlat = lat2 - lat1
        
        a = sin(dlat / 2)**2 + cos(lat1) * cos(lat2) * sin(dlon / 2)**2
        c = 2 * atan2(sqrt(a), sqrt(1 - a))
        
        distancia_km = round(R * c, 1)
        
        # Estimación de tiempo (promedio 30 km/h en ciudad)
        if distancia_km > 0:
            tiempo_estimado = round((distancia_km / 30) * 60)
            if tiempo_estimado < 15:
                tiempo_estimado = 15

    context = {
        'order': order,
        'estado_info': estado_info,
        'tiene_coordenadas': tiene_coordenadas,
        'tienda_coords': tienda_coords,
        'distancia_km': distancia_km,
        'tiempo_estimado': tiempo_estimado,
    }
    
    return render(request, 'admin/seguimiento_admin.html', context)

#Ventas
@login_required
def reporte_ventas(request):
    if request.user.role != 'administrador':
        return HttpResponseForbidden("Acceso denegado")
    
    # Obtener parámetros de filtro
    fecha_inicio_str = request.GET.get('fecha_inicio', '')
    fecha_fin_str = request.GET.get('fecha_fin', '')
    periodo = request.GET.get('periodo', 'dia')  # día, semana, mes, año
    
    # Establecer fechas por defecto (últimos 30 días)
    if not fecha_inicio_str:
        fecha_inicio = timezone.now() - timedelta(days=30)
        fecha_inicio_str = fecha_inicio.date().strftime('%Y-%m-%d')
        fecha_inicio = timezone.make_aware(datetime.combine(fecha_inicio.date(), datetime.min.time()))
    else:
        # Convertir string a fecha con timezone
        fecha_inicio_naive = datetime.strptime(fecha_inicio_str, '%Y-%m-%d')
        fecha_inicio = timezone.make_aware(datetime.combine(fecha_inicio_naive, datetime.min.time()))
    
    if not fecha_fin_str:
        fecha_fin = timezone.now()
        fecha_fin_str = fecha_fin.date().strftime('%Y-%m-%d')
        fecha_fin = timezone.make_aware(datetime.combine(fecha_fin.date(), datetime.max.time()))
    else:
        # Convertir string a fecha con timezone
        fecha_fin_naive = datetime.strptime(fecha_fin_str, '%Y-%m-%d')
        fecha_fin = timezone.make_aware(datetime.combine(fecha_fin_naive, datetime.max.time()))
    
    print(f"DEBUG: Fecha inicio: {fecha_inicio}")
    print(f"DEBUG: Fecha fin: {fecha_fin}")
    
    # Filtrar pedidos entregados en el rango de fechas
    pedidos = Order.objects.filter(
        order_status='entregado',
        order_date__range=[fecha_inicio, fecha_fin]
    )
    
    print(f"DEBUG: Total pedidos encontrados: {pedidos.count()}")
    
    # Estadísticas generales
    total_ventas = pedidos.aggregate(total=Sum('total_amount'))['total'] or 0
    total_pedidos = pedidos.count()
    promedio_venta = total_ventas / total_pedidos if total_pedidos > 0 else 0
    
    print(f"DEBUG: Total ventas: {total_ventas}")
    print(f"DEBUG: Total pedidos: {total_pedidos}")
    
    # Ventas por período - CORREGIDO
    ventas_por_periodo = []
    
    if periodo == 'dia':
        # Agrupar por día - VERSIÓN CORREGIDA
        # Crear un diccionario para acumular ventas por día
        ventas_por_dia = {}
        
        # Inicializar el diccionario con todos los días en el rango
        current_date = fecha_inicio.date()
        end_date = fecha_fin.date()
        delta = timedelta(days=1)
        
        while current_date <= end_date:
            ventas_por_dia[current_date.strftime('%Y-%m-%d')] = {
                'fecha': current_date.strftime('%Y-%m-%d'),
                'venta': 0,
                'pedidos': 0
            }
            current_date += delta
        
        # Ahora procesar los pedidos reales
        for pedido in pedidos:
            fecha_pedido = pedido.order_date.date()
            fecha_str = fecha_pedido.strftime('%Y-%m-%d')
            
            if fecha_str in ventas_por_dia:
                ventas_por_dia[fecha_str]['venta'] += float(pedido.total_amount)
                ventas_por_dia[fecha_str]['pedidos'] += 1
        
        # Convertir a lista ordenada
        ventas_por_periodo = sorted(
            ventas_por_dia.values(),
            key=lambda x: x['fecha']
        )
        
        print(f"DEBUG: Ventas por día: {ventas_por_periodo}")
    
    elif periodo == 'semana':
        # Agrupar por semana - VERSIÓN SIMPLIFICADA
        # Crear diccionario para semanas
        ventas_por_semana = {}
        
        for pedido in pedidos:
            fecha_pedido = pedido.order_date
            año, semana, dia_semana = fecha_pedido.isocalendar()
            
            # Obtener el lunes de esta semana
            lunes = fecha_pedido - timedelta(days=dia_semana - 1)
            domingo = lunes + timedelta(days=6)
            
            clave = f"Semana {semana} ({lunes.strftime('%d/%m')} - {domingo.strftime('%d/%m')})"
            
            if clave not in ventas_por_semana:
                ventas_por_semana[clave] = {
                    'periodo': clave,
                    'venta': 0,
                    'pedidos': 0
                }
            
            ventas_por_semana[clave]['venta'] += float(pedido.total_amount)
            ventas_por_semana[clave]['pedidos'] += 1
        
        # Convertir a lista ordenada por semana
        ventas_por_periodo = sorted(
            ventas_por_semana.values(),
            key=lambda x: int(x['periodo'].split()[1])  # Extraer número de semana
        )
    
    elif periodo == 'mes':
        # Agrupar por mes - VERSIÓN SIMPLIFICADA
        ventas_por_mes = {}
        
        for pedido in pedidos:
            fecha_pedido = pedido.order_date
            mes_key = fecha_pedido.strftime('%B %Y')  # Ej: "January 2024"
            
            if mes_key not in ventas_por_mes:
                ventas_por_mes[mes_key] = {
                    'periodo': mes_key,
                    'venta': 0,
                    'pedidos': 0
                }
            
            ventas_por_mes[mes_key]['venta'] += float(pedido.total_amount)
            ventas_por_mes[mes_key]['pedidos'] += 1
        
        # Convertir a lista ordenada por fecha
        ventas_por_periodo = sorted(
            ventas_por_mes.values(),
            key=lambda x: datetime.strptime(x['periodo'], '%B %Y')
        )
    
    # Métodos de pago más populares
    metodos_pago = pedidos.values('payment_method').annotate(
        total=Count('id'),
        monto_total=Sum('total_amount')
    ).order_by('-monto_total')
    
    print(f"DEBUG: Métodos de pago: {list(metodos_pago)}")
    
    # Productos más vendidos
    productos_mas_vendidos = OrderDetail.objects.filter(
        order__in=pedidos
    ).values(
        'product__name', 'product__category__name'
    ).annotate(
        cantidad_vendida=Sum('quantity'),
        total_vendido=Sum(F('unit_price') * F('quantity'))
    ).order_by('-cantidad_vendida')[:10]
    
    print(f"DEBUG: Productos más vendidos: {list(productos_mas_vendidos)}")
    
    # Clientes con más compras
    mejores_clientes = pedidos.values(
        'user__id', 'user__first_name', 'user__last_name', 'user__email'
    ).annotate(
        total_pedidos=Count('id'),
        total_gastado=Sum('total_amount')
    ).order_by('-total_gastado')[:10]
    
    print(f"DEBUG: Mejores clientes: {list(mejores_clientes)}")
    
    # Generar exportación a Excel si se solicita
    if request.GET.get('exportar') == 'excel':
        return exportar_reporte_excel(pedidos, fecha_inicio_str, fecha_fin_str)
    
    context = {
        'fecha_inicio': fecha_inicio_str,
        'fecha_fin': fecha_fin_str,
        'periodo': periodo,
        'total_ventas': total_ventas,
        'total_pedidos': total_pedidos,
        'promedio_venta': promedio_venta,
        'ventas_por_periodo': ventas_por_periodo,
        'ventas_por_periodo_json': json.dumps(ventas_por_periodo),
        'metodos_pago': metodos_pago,
        'productos_mas_vendidos': productos_mas_vendidos,
        'mejores_clientes': mejores_clientes,
    }
    
    return render(request, 'admin/reportes/ventas.html', context)

# Función para exportar a Excel
def exportar_reporte_excel(pedidos, fecha_inicio, fecha_fin):
    # Crear la respuesta HTTP con el tipo de archivo Excel
    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = f'attachment; filename="reporte_ventas_{fecha_inicio}_al_{fecha_fin}.xlsx"'
    
    # Crear el workbook y worksheet
    workbook = xlsxwriter.Workbook(response, {'in_memory': True})
    worksheet = workbook.add_worksheet('Reporte Ventas')
    
    # Formato de moneda
    money_format = workbook.add_format({'num_format': '$#,##0.00'})
    
    # Formato de encabezados
    header_format = workbook.add_format({
        'bold': True,
        'bg_color': '#2c3e50',
        'font_color': 'white',
        'align': 'center',
        'valign': 'vcenter',
        'border': 1
    })
    
    # Escribir encabezados
    encabezados = [
        'ID Pedido', 'Fecha', 'Cliente', 'Email', 
        'Total', 'Método Pago', 'Estado', 'Dirección'
    ]
    
    for col, encabezado in enumerate(encabezados):
        worksheet.write(0, col, encabezado, header_format)
    
    # Escribir datos de los pedidos
    row = 1
    for pedido in pedidos:
        worksheet.write(row, 0, pedido.id)
        worksheet.write(row, 1, pedido.order_date.strftime('%Y-%m-%d %H:%M'))
        worksheet.write(row, 2, pedido.user.get_full_name() or pedido.user.username)
        worksheet.write(row, 3, pedido.user.email)
        worksheet.write(row, 4, float(pedido.total_amount), money_format)
        worksheet.write(row, 5, pedido.get_payment_method_display())
        worksheet.write(row, 6, pedido.get_order_status_display())
        worksheet.write(row, 7, pedido.shipping_address or 'N/A')
        row += 1
    
    # Ajustar anchos de columnas
    worksheet.set_column('A:A', 10)  # ID
    worksheet.set_column('B:B', 16)  # Fecha
    worksheet.set_column('C:C', 25)  # Cliente
    worksheet.set_column('D:D', 25)  # Email
    worksheet.set_column('E:E', 15)  # Total
    worksheet.set_column('F:F', 15)  # Método Pago
    worksheet.set_column('G:G', 12)  # Estado
    worksheet.set_column('H:H', 40)  # Dirección
    
    # Agregar resumen
    worksheet.write(row + 2, 0, 'RESUMEN DEL REPORTE', workbook.add_format({'bold': True, 'font_size': 14}))
    worksheet.write(row + 3, 0, 'Total Pedidos:')
    worksheet.write(row + 3, 1, pedidos.count())
    worksheet.write(row + 4, 0, 'Total Ventas:')
    worksheet.write(row + 4, 1, pedidos.aggregate(total=Sum('total_amount'))['total'] or 0, money_format)
    
    workbook.close()
    return response


# Vistas de error
def pagina_no_encontrada(request, exception):
    return render(request, 'errors/404.html', status=404)

def acceso_denegado(request, exception):
    return render(request, 'errors/403.html', status=403)



