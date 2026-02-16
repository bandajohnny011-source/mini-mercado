from django import forms
from django.contrib.auth.forms import UserCreationForm
from .models import User, Product, Category, Order

class UserRegisterForm(UserCreationForm):
    email = forms.EmailField(
        label="Correo electrónico",
        widget=forms.EmailInput(attrs={
            'class': 'form-control form-control-lg'
        }),
        required=True
    )

    class Meta:
        model = User
        fields = [
            'username',
            'first_name',
            'last_name',
            'email',
            'phone',
            'address',
            'id_type',
            'id_number',
            'password1',
            'password2',
        ]

        labels = {
            'username': 'Usuario',
            'first_name': 'Nombre',
            'last_name': 'Apellido',
            'phone': 'Teléfono',
            'address': 'Dirección',
            'id_type': 'Nacionalidad',
            'id_number': 'Cédula',
            'password1': 'Contraseña',
            'password2': 'Confirmar contraseña',
        }

        widgets = {
            'username': forms.TextInput(attrs={
                'class': 'form-control form-control-lg'
            }),
            'first_name': forms.TextInput(attrs={
                'class': 'form-control form-control-lg'
            }),
            'last_name': forms.TextInput(attrs={
                'class': 'form-control form-control-lg'
            }),
            'phone': forms.TextInput(attrs={
                'class': 'form-control form-control-lg'
            }),
            'address': forms.TextInput(attrs={
                'class': 'form-control form-control-lg'
            }),
            'id_type': forms.Select(attrs={
                'class': 'form-select form-select-lg'
            }),
            'id_number': forms.TextInput(attrs={
                'class': 'form-control form-control-lg'
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields['password1'].widget.attrs.update({
            'class': 'form-control form-control-lg'
        })
        self.fields['password2'].widget.attrs.update({
            'class': 'form-control form-control-lg'
        })
        
        # ayuda para el campo email
        self.fields['email'].help_text = 'Debe ser un correo único no registrado anteriormente'

    # VALIDAR EMAIL ÚNICO
    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        
        if not email:
            raise forms.ValidationError('El correo electrónico es obligatorio.')
        
        # Verificar si ya existe un usuario con este email
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError(
                'Este correo electrónico ya está registrado. '
                '¿Olvidaste tu contraseña?'
            )
        
        return email

    # VALIDAR QUE EL USERNAME SEA ÚNICO TAMBIÉN
    def clean_username(self):
        username = self.cleaned_data.get('username', '').strip()
        
        if not username:
            raise forms.ValidationError('El nombre de usuario es obligatorio.')
        
        if User.objects.filter(username=username).exists():
            raise forms.ValidationError(
                'Este nombre de usuario ya está en uso. '
                'Por favor elige otro.'
            )
        
        return username

    # VALIDAR QUE LA CÉDULA SEA ÚNICA
    def clean_id_number(self):
        id_number = self.cleaned_data.get('id_number', '').strip()
        
        if not id_number:
            raise forms.ValidationError('La cédula es obligatoria.')
        
        if User.objects.filter(id_number=id_number).exists():
            raise forms.ValidationError(
                'Esta cédula ya está registrada. '
                'Verifica tu información.'
            )
        
        return id_number

class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = [
            'name',
            'description',
            'price',
            'category',
            'brand',
            'stock',
            'image',
            'status',
        ]

        labels = {
            'name': 'Nombre del producto',
            'description': 'Descripción',
            'price': 'Precio',
            'category': 'Categoría',
            'brand': 'Marca',
            'stock': 'Stock',
            'image': 'Imagen',
            'status': 'Estado',
            
        }

        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3
            }),
            'price': forms.NumberInput(attrs={'class': 'form-control'}),
            'category': forms.Select(attrs={'class': 'form-select'}),
            'brand': forms.TextInput(attrs={'class': 'form-control'}),
            'stock': forms.NumberInput(attrs={'class': 'form-control'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
        }

class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ['name', 'description', 'parent']
        
        labels = {
            'name': 'Nombre de la categoría',
            'description': 'Descripción',
            'parent': 'Categoría padre (opcional)',
        }
        
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ej: Frutas, Lácteos, Limpieza...',
            }),
            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'placeholder': 'Describe brevemente esta categoría...',
                'rows': 4,
            }),
            'parent': forms.Select(attrs={
                'class': 'form-control',
            }),
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        
        # Excluir la categoría actual para evitar referencias circulares
        if self.instance and self.instance.pk:
            self.fields['parent'].queryset = Category.objects.exclude(
                pk=self.instance.pk
            )
        else:
            self.fields['parent'].queryset = Category.objects.all()
        
        # Ordenar categorías por nombre
        self.fields['parent'].queryset = self.fields['parent'].queryset.order_by('name')
        
        # Añadir opción vacía al principio
        self.fields['parent'].empty_label = "--- Seleccione una categoría padre ---"
        
        # Establecer atributos adicionales
        self.fields['name'].widget.attrs.update({
            'autofocus': 'autofocus'
        })
    
    def clean_name(self):
        """Validar que el nombre sea único (case-insensitive)."""
        name = self.cleaned_data.get('name')
        if name:
            name = name.strip()
            
            # Verificar unicidad (ignorando mayúsculas/minúsculas)
            queryset = Category.objects.filter(name__iexact=name)
            if self.instance and self.instance.pk:
                queryset = queryset.exclude(pk=self.instance.pk)
            
            if queryset.exists():
                raise forms.ValidationError("Ya existe una categoría con este nombre.")
        
        return name
    
    def clean_parent(self):
        """Validar que no se cree una referencia circular."""
        parent = self.cleaned_data.get('parent')
        
        if parent and self.instance and self.instance.pk:
            # Evitar que una categoría sea padre de sí misma
            if parent.pk == self.instance.pk:
                raise forms.ValidationError("Una categoría no puede ser padre de sí misma.")
            
            # Verificar referencias circulares manualmente
            # Si el padre es descendiente de esta categoría, sería circular
            def is_descendant(category, target):
                """Verificar si category es descendiente de target"""
                current = category.parent
                while current:
                    if current.pk == target.pk:
                        return True
                    current = current.parent
                return False
            
            if is_descendant(parent, self.instance):
                raise forms.ValidationError(
                    "No se puede establecer esta categoría como padre porque "
                    "crearía una referencia circular (esta categoría es ancestro de la seleccionada)."
                )
        
        return parent
    
    def clean(self):
        """Validaciones adicionales."""
        cleaned_data = super().clean()
        name = cleaned_data.get('name')
        parent = cleaned_data.get('parent')
        
        # Validar que el nombre no sea muy corto
        if name and len(name) < 2:
            self.add_error('name', "El nombre debe tener al menos 2 caracteres.")
        
        # Validar que el nombre no sea muy largo
        if name and len(name) > 100:
            self.add_error('name', "El nombre no puede exceder los 100 caracteres.")
        
        # Si es subcategoría, mostrar advertencia si el nombre es igual al padre
        if parent and name:
            if name.lower() == parent.name.lower():
                self.add_error('name', 
                    "El nombre de la subcategoría no debe ser igual al de la categoría padre.")
        
        return cleaned_data

class CheckoutForm(forms.ModelForm):
    class Meta:
        model = Order
        fields = [
            'payment_method',
            'shipping_address',
            'lat',
            'lng',
            'payment_voucher'
        ]

        widgets = {
            'shipping_address': forms.Textarea(attrs={
                'rows': 3,
                'class': 'form-control',
                'placeholder': 'Ingresa tu dirección completa'
            }),
            'payment_method': forms.Select(attrs={'class': 'form-select'}),
            'lat': forms.HiddenInput(),
            'lng': forms.HiddenInput(),
            'payment_voucher': forms.FileInput(attrs={
                'class': 'form-control',
                'accept': 'image/*,.pdf'
            })
        }
    
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            
            self.fields['payment_voucher'].required = False
