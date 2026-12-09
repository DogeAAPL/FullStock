"""Filtros de las listas y mensajes que se cierran solos."""

import uuid
from datetime import timedelta
from unittest import mock

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.nucleo.fechas import hoy
from apps.pedidos import servicios as pedidos
from apps.ventas import servicios as ventas
from apps.ventas.servicios import LineaNueva


def _html(web, nombre, **parametros):
    return web.get(reverse(nombre), parametros).content.decode()


def _vender(usuario, producto, cantidad, cliente=None):
    return ventas.registrar_venta(
        usuario=usuario,
        lineas=[LineaNueva(producto.pk, cantidad, producto.precio)],
        token=uuid.uuid4(),
        cliente_id=cliente.pk if cliente else None,
    )


@pytest.fixture
def proveedores(dueno):
    return (
        pedidos.crear_proveedor(dueno, "Postobón"),
        pedidos.crear_proveedor(dueno, "La Cosecha"),
    )


def _pedir(usuario, producto, proveedor, cantidad=10, dias=0):
    return pedidos.crear_pedido(
        usuario,
        producto_id=producto.pk,
        proveedor_id=proveedor.pk,
        cantidad=cantidad,
        costo_unitario=1_000,
        fecha_pedido=hoy() - timedelta(days=dias),
    )


# --- Inventario -------------------------------------------------------------


def test_inventario_por_estado_proveedor_y_unidad(cliente_web, dueno, atun, tomate, proveedores):
    _pedir(dueno, atun, proveedores[0])
    web = cliente_web(dueno)
    con_pedido = _html(web, "inventario:lista", estado="pendiente")
    assert "Atún lata" in con_pedido and "Tomate chonto" not in con_pedido
    del_proveedor = _html(web, "inventario:lista", proveedor=proveedores[0].pk)
    assert "Atún lata" in del_proveedor and "Tomate chonto" not in del_proveedor
    por_kilo = _html(web, "inventario:lista", unidad="kg")
    assert "Tomate chonto" in por_kilo and "Atún lata" not in por_kilo
    assert "<strong>1</strong> producto" in por_kilo
    # Valores raros no rompen la pantalla.
    assert (
        web.get(reverse("inventario:lista"), {"proveedor": "x", "unidad": "?"}).status_code == 200
    )


def test_inventario_agotados(cliente_web, dueno, atun, tomate):
    _vender(dueno, atun, 20)  # se acaba el atún
    agotados = _html(cliente_web(dueno), "inventario:lista", estado="agotados")
    assert "Atún lata" in agotados and "Tomate chonto" not in agotados


def test_inventario_htmx_devuelve_solo_la_tabla(cliente_web, dueno, atun):
    respuesta = cliente_web(dueno).get(
        reverse("inventario:lista"), {"q": "atun"}, HTTP_HX_REQUEST="true"
    )
    assert "<html" not in respuesta.content.decode()
    assert "Atún lata" in respuesta.content.decode()


def test_filtros_activos_se_muestran_y_se_pueden_quitar(cliente_web, dueno, atun, proveedores):
    _pedir(dueno, atun, proveedores[0])
    html = _html(
        cliente_web(dueno), "inventario:lista", proveedor=proveedores[0].pk, unidad="und", q=""
    )
    assert '<span class="chip-etiqueta">Lo trae:</span> Postobón' in html
    assert '<span class="chip-etiqueta">Por:</span> Unidad' in html
    # Quitar el proveedor deja el resto de filtros (y no arrastra los vacíos).
    assert 'href="/inventario/?unidad=und"' in html
    assert "Quitar todos" in html
    # Un id que no existe no se muestra como filtro.
    assert "Lo trae:" not in _html(cliente_web(dueno), "inventario:lista", proveedor=999)


# --- Pedidos ----------------------------------------------------------------


def test_pendientes_por_proveedor_producto_y_espera(cliente_web, dueno, atun, tomate, proveedores):
    _pedir(dueno, atun, proveedores[0], dias=10)
    _pedir(dueno, tomate, proveedores[1], cantidad=5_000)
    web = cliente_web(dueno)
    del_proveedor = _html(web, "pedidos:pendientes", proveedor=proveedores[1].pk)
    assert "Tomate chonto" in del_proveedor and "Atún lata" not in del_proveedor
    por_nombre = _html(web, "pedidos:pendientes", q="atun")
    assert "Atún lata" in por_nombre and "Tomate chonto" not in por_nombre
    viejos = _html(web, "pedidos:pendientes", espera="7")
    assert "Atún lata" in viejos and "Tomate chonto" not in viejos
    assert "2 por llegar" in viejos  # el contador muestra el total, no lo filtrado


def test_historial_por_estado_y_fechas(cliente_web, dueno, atun, tomate, proveedores):
    corto = _pedir(dueno, atun, proveedores[0], cantidad=24, dias=3)
    pedidos.recibir_pedido(dueno, pedido_id=corto.pk, cantidad_recibida=20, costo_unitario=1_000)
    cancelado = _pedir(dueno, tomate, proveedores[1], cantidad=5_000, dias=3)
    pedidos.cancelar_pedido(dueno, pedido_id=cancelado.pk)
    web = cliente_web(dueno)
    faltante = _html(web, "pedidos:historial", estado="faltante")
    assert "Atún lata" in faltante and "Tomate chonto" not in faltante
    cancelados = _html(web, "pedidos:historial", estado="cancelado")
    assert "Tomate chonto" in cancelados and "Atún lata" not in cancelados
    manana = (hoy() + timedelta(days=1)).isoformat()
    assert "No hay pedidos con estos filtros" in _html(web, "pedidos:historial", desde=manana)
    assert web.get(reverse("pedidos:historial"), {"desde": "no-es-fecha"}).status_code == 200


# --- Ventas -----------------------------------------------------------------


def test_ventas_por_tipo_persona_y_producto(
    cliente_web, dueno, crear_colaborador, atun, tomate, cliente
):
    colaboradora = crear_colaborador(nombre="Marta")
    _vender(dueno, atun, 1)
    fiada = _vender(colaboradora, tomate, 1_000, cliente=cliente)
    anulada = _vender(dueno, atun, 2)
    ventas.anular_venta(por=dueno, venta_id=anulada.pk, motivo="Se registró dos veces")
    web = cliente_web(dueno)
    assert "Fiado · Cliente 1" in _html(web, "ventas:hoy", tipo="fiado")
    assert "Anulada por" not in _html(web, "ventas:hoy", tipo="fiado")
    assert "Anulada por" in _html(web, "ventas:hoy", tipo="anuladas")
    de_marta = _html(web, "ventas:hoy", quien=colaboradora.pk)
    assert "<strong>1</strong> venta" in de_marta
    con_tomate = _html(web, "ventas:hoy", q="tomate")
    assert f"{fiada.total:,}".replace(",", ".") in con_tomate
    assert "<strong>1</strong> venta" in con_tomate


def test_ventas_de_otro_dia_solo_para_quien_cierra_caja(
    cliente_web, dueno, crear_colaborador, atun
):
    ayer = timezone.now() - timedelta(days=1)
    with mock.patch("django.utils.timezone.now", return_value=ayer):
        _vender(dueno, atun, 3)
    dia = (hoy() - timedelta(days=1)).isoformat()
    pagina = _html(cliente_web(dueno), "ventas:hoy", dia=dia)
    assert "Ventas del" in pagina and "Atún lata" in pagina
    assert ">Anular<" not in pagina  # un día pasado no se anula desde aquí
    vendedor = crear_colaborador(permisos={"vender"}, nombre="Andrés")
    pagina = _html(cliente_web(vendedor), "ventas:hoy", dia=dia)
    assert "Ventas de hoy" in pagina and "Atún lata" not in pagina


# --- Fiados -----------------------------------------------------------------


def test_fiados_por_nombre(cliente_web, dueno, crear_cliente_con_deuda):
    crear_cliente_con_deuda("Zoila", 50_000)
    crear_cliente_con_deuda("Ana", 10_000)
    web = cliente_web(dueno)
    por_deuda = _html(web, "fiados:lista")
    assert por_deuda.index("Zoila") < por_deuda.index("Ana")
    por_nombre = _html(web, "fiados:lista", orden="nombre")
    assert por_nombre.index("Ana") < por_nombre.index("Zoila")


@pytest.fixture
def crear_cliente_con_deuda(dueno, atun):
    from apps.fiados import servicios as fiados

    def _crear(nombre, monto):
        cliente = fiados.crear_cliente(dueno, nombre)
        fiados.registrar_cargo(cliente_id=cliente.pk, monto=monto, usuario=dueno, origen="prueba")
        return cliente

    return _crear


# --- Mensajes ---------------------------------------------------------------


def test_mensajes_de_exito_se_van_y_los_errores_se_quedan(rf, dueno):
    from django.contrib.messages import constants
    from django.contrib.messages.storage.base import Message
    from django.template.loader import render_to_string

    peticion = rf.get("/")
    peticion.user = dueno
    from apps.nucleo.models import Configuracion

    peticion.configuracion = Configuracion.cargar()
    html = render_to_string(
        "base.html",
        {
            "messages": [
                Message(constants.SUCCESS, "Pedido recibido."),
                Message(constants.ERROR, "No se pudo guardar."),
            ],
            "DEFAULT_MESSAGE_LEVELS": constants.DEFAULT_LEVELS,
        },
        request=peticion,
    )
    exito = html[html.index('<li class="mensaje success"') : html.index("Pedido recibido.")]
    error = html[html.index('<li class="mensaje error"') : html.index("No se pudo guardar.")]
    assert "data-se-va" in exito and "data-se-va" not in error
    assert html.count('class="cerrar-mensaje"') == 2


@pytest.mark.parametrize(
    "nombre", ["inventario:lista", "pedidos:pendientes", "pedidos:historial", "ventas:hoy"]
)
def test_ninguna_opcion_de_filtro_se_repite(cliente_web, dueno, nombre):
    import re

    html = _html(cliente_web(dueno), nombre)
    for select in re.findall(r"<select[^>]*>(.*?)</select>", html, re.S):
        opciones = re.findall(r"<option[^>]*>([^<]*)</option>", select)
        assert len(opciones) == len(set(opciones)), opciones
