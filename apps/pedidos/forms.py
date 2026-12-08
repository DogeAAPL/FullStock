from django import forms

from apps.nucleo.fechas import hoy

_NUM = {"inputmode": "decimal", "autocomplete": "off"}


class ProveedorForm(forms.Form):
    nombre = forms.CharField(label="Nombre", max_length=120)
    telefono = forms.CharField(label="Teléfono (opcional)", max_length=30, required=False)
    correo = forms.EmailField(
        label="Correo (opcional)",
        required=False,
        help_text="Aquí le llega el pedido antes de cada visita.",
        widget=forms.EmailInput(
            attrs={"autocomplete": "off", "placeholder": "pedidos@proveedor.com"}
        ),
    )
    frecuencia_dias = forms.IntegerField(
        label="Viene cada (días)",
        required=False,
        min_value=1,
        max_value=90,
        widget=forms.NumberInput(attrs={"placeholder": "Por ejemplo 7"}),
    )
    proxima_visita = forms.DateField(
        label="Próxima visita",
        required=False,
        help_text="Si la dejas vacía, se calcula desde hoy.",
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )


class PedidoForm(forms.Form):
    producto_id = forms.IntegerField(widget=forms.HiddenInput)
    cantidad = forms.CharField(label="Cantidad", widget=forms.TextInput(attrs=_NUM))
    costo_unitario = forms.CharField(label="Costo unitario ($)", widget=forms.TextInput(attrs=_NUM))
    proveedor_id = forms.TypedChoiceField(label="Proveedor", coerce=int)
    fecha_pedido = forms.DateField(
        label="Fecha del pedido", widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")
    )

    def __init__(self, *args, proveedores=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["proveedor_id"].choices = [
            ("", "Elige…"),
            *[(p.pk, p.nombre) for p in proveedores],
        ]
        self.fields["fecha_pedido"].widget.attrs["max"] = hoy().isoformat()


class RecibirForm(forms.Form):
    cantidad_recibida = forms.CharField(
        label="Cantidad recibida", widget=forms.TextInput(attrs=_NUM)
    )
    costo_unitario = forms.CharField(label="Costo unitario ($)", widget=forms.TextInput(attrs=_NUM))
    fecha_llegada = forms.DateField(
        label="Fecha de llegada", widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")
    )
