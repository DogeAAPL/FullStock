from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.catalogo.models import Producto
from apps.nucleo.texto import normalizar


class Proveedor(models.Model):
    nombre = models.CharField(max_length=120)
    nombre_normalizado = models.CharField(max_length=120, db_index=True, editable=False)
    telefono = models.CharField(max_length=30, blank=True)
    correo = models.EmailField("correo", blank=True)
    # Cada cuántos días pasa el proveedor por la tienda (p. ej. Pepsi cada 7).
    frecuencia_dias = models.PositiveSmallIntegerField(
        "cada cuántos días viene", null=True, blank=True
    )
    # Se recalcula sola al recibir un pedido: fecha de llegada + frecuencia.
    proxima_visita = models.DateField("próxima visita", null=True, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["nombre"]
        verbose_name_plural = "proveedores"
        constraints = [
            models.CheckConstraint(
                condition=Q(frecuencia_dias__isnull=True)
                | Q(frecuencia_dias__gte=1, frecuencia_dias__lte=90),
                name="proveedor_frecuencia_rango",
            ),
        ]

    def __str__(self) -> str:
        return self.nombre

    def save(self, *args, **kwargs):
        self.nombre_normalizado = normalizar(self.nombre)
        super().save(*args, **kwargs)


class EstadoPedido(models.TextChoices):
    PENDIENTE = "pendiente", "Pendiente"
    RECIBIDO = "recibido", "Recibido"
    CANCELADO = "cancelado", "Cancelado"


class Pedido(models.Model):
    """Un producto pedido a un proveedor. Nunca se borra: se recibe o se cancela.

    Un pedido se recibe una sola vez. Si llega menos de lo pedido, el pedido se
    cierra con la cantidad que llegó y el faltante queda registrado.
    """

    producto = models.ForeignKey(Producto, on_delete=models.PROTECT, related_name="pedidos")
    proveedor = models.ForeignKey(Proveedor, on_delete=models.PROTECT, related_name="pedidos")
    # Unidad mínima del producto (unidades o gramos).
    cantidad = models.PositiveBigIntegerField()
    # Costo por unidad de venta del producto (por kilo, por libra o por unidad).
    costo_unitario = models.PositiveIntegerField()
    fecha_pedido = models.DateField()
    estado = models.CharField(
        max_length=10, choices=EstadoPedido.choices, default=EstadoPedido.PENDIENTE
    )
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="pedidos_creados"
    )
    creado_en = models.DateTimeField(auto_now_add=True)

    cantidad_recibida = models.PositiveBigIntegerField(null=True, blank=True)
    costo_recibido = models.PositiveIntegerField(null=True, blank=True)
    gasto = models.PositiveBigIntegerField(null=True, blank=True)
    fecha_llegada = models.DateField(null=True, blank=True)
    recibido_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="pedidos_recibidos",
    )
    recibido_en = models.DateTimeField(null=True, blank=True)

    cancelado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="pedidos_cancelados",
    )
    cancelado_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["fecha_pedido", "id"]
        indexes = [
            models.Index(fields=["estado", "fecha_pedido"], name="pedido_estado_fecha"),
            models.Index(fields=["producto", "estado"], name="pedido_producto_estado"),
            models.Index(fields=["recibido_en"], name="pedido_recibido_en"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(cantidad__gt=0), name="pedido_cantidad_positiva"),
            models.CheckConstraint(
                condition=~Q(estado="recibido")
                | Q(cantidad_recibida__isnull=False, gasto__isnull=False),
                name="pedido_recibido_completo",
            ),
        ]

    def __str__(self) -> str:
        return f"Pedido {self.pk} de {self.producto_id}"

    @property
    def faltante(self) -> int:
        if self.cantidad_recibida is None:
            return 0
        return max(self.cantidad - self.cantidad_recibida, 0)


class EstadoEnvio(models.TextChoices):
    PENDIENTE = "pendiente", "En cola"
    ENVIADO = "enviado", "Enviado"
    FALLIDO = "fallido", "No se pudo enviar"


class EnvioResumen(models.Model):
    """Correo con los pedidos pendientes para un proveedor.

    Funciona como cola: se crea pendiente y se envía cuando hay internet y un
    servicio de correo configurado. Guarda el texto tal como se envió. Un envío
    automático se hace una sola vez por visita.
    """

    proveedor = models.ForeignKey(Proveedor, on_delete=models.PROTECT, related_name="envios")
    destinatario = models.EmailField()
    asunto = models.CharField(max_length=200)
    cuerpo = models.TextField()
    cantidad_pedidos = models.PositiveSmallIntegerField()
    fecha_visita = models.DateField(null=True, blank=True)
    automatico = models.BooleanField(default=False)
    estado = models.CharField(
        max_length=10, choices=EstadoEnvio.choices, default=EstadoEnvio.PENDIENTE
    )
    intentos = models.PositiveSmallIntegerField(default=0)
    ultimo_error = models.CharField(max_length=300, blank=True)
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT
    )
    creado_en = models.DateTimeField(auto_now_add=True)
    enviado_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-creado_en", "-id"]
        indexes = [models.Index(fields=["estado", "creado_en"], name="envio_estado_creado")]
        constraints = [
            models.UniqueConstraint(
                fields=["proveedor", "fecha_visita"],
                condition=Q(automatico=True),
                name="envio_automatico_unico_por_visita",
            ),
        ]

    def __str__(self) -> str:
        return f"Envío {self.pk} a {self.destinatario}"
