from django.urls import path
from . import views 
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path('', views.index , name='index'),
    path('registro/', views.registro, name='registro'),
    path('iniciar/', views.iniciar, name='iniciar' ),
    path('cerrar/', views.cerrar_sesion, name='cerrar'),
    path('administrador/', views.panel_admin, name='administrador'),
    path('verificar-email/<str:token>/', views.verificar_email, name='verificar_email'),
    path('reenviar-verificacion/', views.reenviar_verificacion, name='reenviar_verificacion'),

    #recuperar contraseña
    path('recuperar-password/', views.recuperar_password, name='recuperar_password'),
    path('reset-password/<uidb64>/<token>/', views.reset_password, name='reset_password'),
    path('confirmar-password/', views.confirmar_password, name='confirmar_password'),
    

    #usuario
    path('perfil/', views.perfil, name='perfil'),
    path('perfil/editar/', views.editar_perfil, name='editar_perfil'),
    path('perfil/cambiar-password/', views.cambiar_password, name='cambiar_password'),
    path('historial/', views.historial_pedidos, name='historial_pedidos'),
    path('pedido/<int:order_id>/cancelar/', views.cancelar_pedido, name='cancelar_pedido'),
    
    
    #admin
    path('administrador/usuarios/', views.lista_usuarios, name='admin_usuarios'),
    path('administrador/usuarios/toggle/<int:user_id>/', views.toggle_usuario, name='toggle_usuario'),
    path('administrador/usuarios/rol/<int:user_id>/', views.cambiar_rol, name='cambiar_rol'),
    path('administrador/usuarios/<int:user_id>', views.detalle_usuario, name='detalle_usuario'),
    
    
    #producto
    path('administrador/productos/', views.admin_productos, name='admin_productos'),
    path('administrador/productos/nuevo/', views.crear_producto, name='crear_producto'),
    path('administrador/productos/editar/<int:product_id>/', views.editar_producto, name='editar_producto'),
    path('administrador/productos/eliminar/<int:product_id>/', views.eliminar_producto, name='eliminar_producto'),
    
    
    #categoria
    path('administrador/categorias/', views.admin_categorias, name='admin_categorias'),
    path('administrador/categorias/nueva/', views.crear_categoria, name='crear_categoria'),
    path('administrador/categorias/eliminar/<int:categoria_id>/', views.eliminar_categoria, name='eliminar_categoria'),
    
    #carrito
    path('carrito/', views.ver_carrito, name='ver_carrito'),
    path('carrito/agregar/<int:product_id>/', views.agregar_al_carrito, name='agregar_carrito'),
    path('carrito/eliminar/<int:product_id>/', views.eliminar_del_carrito, name='eliminar_carrito'),
    path('carrito/vaciar/', views.vaciar_carrito, name='vaciar_carrito'),
    path('carrito/sumar/<int:product_id>/', views.sumar_cantidad, name='sumar_cantidad'),
    path('carrito/restar/<int:product_id>/', views.restar_cantidad, name='restar_cantidad'),

    #carrito ajax
    path('carrito/sumar-ajax/<int:product_id>/', views.sumar_cantidad_ajax, name='sumar_cantidad_ajax'),
    path('carrito/restar-ajax/<int:product_id>/', views.restar_cantidad_ajax, name='restar_cantidad_ajax'),
    path('carrito/eliminar-ajax/<int:product_id>/', views.eliminar_carrito_ajax, name='eliminar_carrito_ajax'),
    path('carrito/vaciar-ajax/', views.vaciar_carrito_ajax, name='vaciar_carrito_ajax'),
    path('carrito/get-carrito-ajax/', views.get_carrito_ajax, name='get_carrito_ajax'),
    
    # checkout
    path('checkout/', views.checkout, name='checkout'),

    #pedido
    path('pedido/<int:order_id>/', views.detalle_pedido, name='detalle_pedido'),
    path('pedido/subir-comprobante/', views.subir_comprobante, name='subir_comprobante'),
    
    # admin pedidos
    path('administrador/pedidos/', views.admin_pedidos, name='admin_pedidos'),
    path('administrador/pedidos/<int:order_id>/', views.detalle_pedido_admin, name='detalle_pedido_admin'),
    path('administrador/pedidos/<int:order_id>/actualizar-estado/', views.actualizar_estado_pedido, name='actualizar_estado_pedido'),
    path('administrador/pedidos/<int:order_id>/aprobar-comprobante/', views.aprobar_comprobante, name='aprobar_comprobante'),
    path('administrador/pedidos/<int:order_id>/seguimiento/', views.seguimiento_pedido_admin, name='seguimiento_pedido_admin'),

    #seguimiento del pedido
    path('pedido/<int:order_id>/seguimiento/', views.seguimiento_pedido,name='seguimiento_pedido'),

    #ventas
    path('administrador/reportes/ventas/', views.reporte_ventas, name='reporte_ventas'),





  
    

    

] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)


if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)


handler404 = 'tasks.views.pagina_no_encontrada'
handler403 = 'tasks.views.acceso_denegado'
