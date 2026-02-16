from django.db import models
from django.contrib.auth.models import AbstractUser
from django.conf import settings
from django.utils import timezone
import secrets

class User(AbstractUser):
    email = models.EmailField(unique=True, verbose_name='correo electrónico')
    phone = models.CharField(max_length=15, blank=True, null=True)
    address = models.CharField(max_length=255, blank=True, null=True)

    ID_TYPE_CHOICES = [
        ('V', 'V'),
        ('E', 'E'),
    ]
    id_number = models.CharField(max_length=20, unique=True)
    id_type = models.CharField(max_length=1, choices=ID_TYPE_CHOICES)

    ROLE_CHOICES = [
        ('cliente', 'Cliente'),
        ('administrador', 'Administrador'),
    ]
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='cliente')

    STATUS_CHOICES = [
        ('activo', 'Activo'),
        ('bloqueado', 'Bloqueado'),
    ]
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='activo')
    
    # VERIFICACIÓN DE EMAIL
    email_verified = models.BooleanField(default=False)
    verification_token = models.CharField(max_length=100, blank=True, null=True)
    token_created_at = models.DateTimeField(blank=True, null=True)
    
    # Método para generar token
    def generar_token_verificacion(self):
        """Genera y guarda un token de verificación"""
        self.verification_token = secrets.token_urlsafe(32)
        self.token_created_at = timezone.now()
        self.save()
        return self.verification_token
    
    # Método para verificar token
    def verificar_email(self, token):
        """Verifica el email si el token es válido"""
        if (self.verification_token == token and 
            self.token_created_at and
            (timezone.now() - self.token_created_at).days < 7):  
            
            self.email_verified = True
            self.verification_token = None  
            self.token_created_at = None
            self.save()
            return True
        return False

    def __str__(self):
        return self.username
    
class Category(models.Model):
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True, null=True)
    parent = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='subcategories'
    )

    def __str__(self):
        return self.name
    
    def get_ancestors(self):
        """Obtener todos los ancestros de la categoría (padre, abuelo, etc.)"""
        ancestors = []
        current = self.parent
        while current:
            ancestors.append(current)
            current = current.parent
        return ancestors
    
    def get_descendants(self):
        """Obtener todos los descendientes de la categoría"""
        descendants = []
        for child in self.subcategories.all():
            descendants.append(child)
            descendants.extend(child.get_descendants())
        return descendants
    
    def is_descendant_of(self, category):
        """Verificar si esta categoría es descendiente de otra"""
        return category in self.get_ancestors()
    
    @property
    def is_root(self):
        """Verificar si es una categoría raíz (sin padre)"""
        return self.parent is None
    
    @property
    def has_children(self):
        """Verificar si tiene subcategorías"""
        return self.subcategories.exists()
    
    @property
    def level(self):
        """Obtener el nivel de profundidad (0 para raíz)"""
        if self.parent is None:
            return 0
        return self.parent.level + 1

class Product(models.Model):
    STATUS_CHOICES = [
        ('disponible', 'Disponible'),
        ('agotado', 'Agotado'),
    ]

    name = models.CharField(max_length=100)
    description = models.TextField(blank=True, null=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    category = models.ForeignKey(Category, on_delete=models.CASCADE)
    brand = models.CharField(max_length=50, blank=True, null=True)
    stock = models.PositiveIntegerField()
    image = models.ImageField(upload_to='products/', blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='disponible')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

class Order(models.Model):
    PAYMENT_CHOICES = [
        ('efectivo', 'Efectivo'),
        ('pago movil', 'Pago Movil'),
        ('transferencia', 'Transferencia'),
    ]

    payment_voucher = models.ImageField(
        upload_to='payment_vouchers/',
        blank=True,
        null=True,
        verbose_name='Comprobante de Pago'
    )
    voucher_approved = models.BooleanField(
        default=False,
        verbose_name='Comprobante Aprobado'
    )
    

    STATUS_CHOICES = [
        ('pendiente', 'Pendiente'),
        ('en proceso', 'En proceso'),
        ('enviado', 'Enviado'),
        ('entregado', 'Entregado'),
        ('cancelado', 'Cancelado'),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    order_date = models.DateTimeField(auto_now_add=True)
    order_status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pendiente')
    total_amount = models.DecimalField(max_digits=10, decimal_places=2)
    payment_method = models.CharField(max_length=20, choices=PAYMENT_CHOICES)
    shipping_address = models.CharField(max_length=255)
    lat = models.FloatField(null=True, blank=True)
    lng = models.FloatField(null=True, blank=True)

    

    def __str__(self):
        return f"Pedido #{self.id}"

class OrderDetail(models.Model):
    order = models.ForeignKey(Order, related_name='details', on_delete=models.CASCADE)
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)

