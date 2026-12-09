from django.core.management import call_command
from django.db.models import Sum
from django.urls import reverse

from apps.catalogo.models import Producto
from apps.fiados.models import Cliente
from apps.inventario.servicios import verificar_existencias
from apps.nucleo.fechas import hoy
from apps.pedidos.models import EstadoPedido, Pedido, Proveedor
from apps.reportes import servicios as servicios_reportes
from apps.reportes.models import CierreDia
from apps.usuarios.models import Usuario
from apps.ventas.models import Venta


def test_cargar_demo_crea_datos_coherentes_una_sola_vez(db):
    call_command("cargar_demo")
    total_ventas = Venta.objects.count()
    call_command("cargar_demo")  # la segunda vez no carga nada
    assert Venta.objects.count() == total_ventas > 100
    assert Usuario.objects.count() == 3
    assert verificar_existencias() == []
    assert not Producto.objects.filter(existencia__lt=0).exists()
    # Cada proveedor tiene su próxima visita y lo que hay que pedirle.
    for proveedor in Proveedor.objects.all():
        assert proveedor.proxima_visita > hoy()
    assert Pedido.objects.filter(estado=EstadoPedido.PENDIENTE).exists()
    assert CierreDia.objects.count() == 44  # todos los días menos hoy
    assert servicios_reportes.estadisticas(30).cantidad > 100
    for c in Cliente.objects.all():
        suma = c.movimientos.aggregate(s=Sum("monto"))["s"] or 0
        assert 0 <= c.saldo == suma <= 200_000  # nadie pasa el límite de deuda
    andres = Usuario.objects.get(usuario="andres")
    assert andres.tiene_permiso("vender")
    assert not andres.tiene_permiso("inventario")
    assert not Venta.objects.filter(usuario=andres, es_fiado=True).exists()


def test_entrada_muestra_usuarios_solo_en_modo_demo(client, settings, dueno):
    settings.DEMO = False
    assert "Versión de demostración" not in client.get(reverse("usuarios:login")).content.decode()
    settings.DEMO = True
    assert "Versión de demostración" in client.get(reverse("usuarios:login")).content.decode()
