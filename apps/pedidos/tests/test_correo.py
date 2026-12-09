from datetime import timedelta

import pytest
from django.core import mail
from django.core.cache import cache
from django.urls import reverse

from apps.nucleo.errores import ReglaNegocio
from apps.nucleo.fechas import hoy
from apps.nucleo.servicios import actualizar_configuracion
from apps.pedidos import correo, servicios
from apps.pedidos.models import EnvioResumen, EstadoEnvio, Proveedor


@pytest.fixture(autouse=True)
def _correo_configurado(settings):
    """Por defecto, correo configurado con el buzón de pruebas de Django."""
    settings.CORREO_CONFIGURADO = True
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    settings.TIENDA_NOMBRE = "La Tienda"
    cache.clear()


@pytest.fixture
def pepsi(dueno):
    return servicios.crear_proveedor(
        dueno,
        "Pepsi",
        correo="Pedidos@Pepsi.example",
        frecuencia_dias=7,
        proxima_visita=hoy() + timedelta(days=1),
    )


def _pedir(usuario, producto, proveedor, cantidad):
    return servicios.crear_pedido(
        usuario,
        producto_id=producto.pk,
        proveedor_id=proveedor.pk,
        cantidad=cantidad,
        costo_unitario=1_000,
    )


# --- Datos del proveedor ----------------------------------------------------


def test_proveedor_guarda_correo_y_frecuencia(pepsi):
    assert pepsi.correo == "pedidos@pepsi.example"
    assert pepsi.frecuencia_dias == 7


def test_proxima_visita_por_defecto_es_hoy_mas_frecuencia(dueno):
    p = servicios.crear_proveedor(dueno, "Postobón", frecuencia_dias=10)
    assert p.proxima_visita == hoy() + timedelta(days=10)


def test_frecuencia_fuera_de_rango(dueno):
    with pytest.raises(ReglaNegocio):
        servicios.crear_proveedor(dueno, "X", frecuencia_dias=200)


def test_recibir_un_pedido_mueve_la_proxima_visita(dueno, atun, pepsi):
    pedido = _pedir(dueno, atun, pepsi, 24)
    servicios.recibir_pedido(dueno, pedido_id=pedido.pk, cantidad_recibida=24, costo_unitario=1)
    pepsi.refresh_from_db()
    assert pepsi.proxima_visita == hoy() + timedelta(days=7)


# --- Resumen ----------------------------------------------------------------


def test_resumen_lista_los_pedidos_pendientes(dueno, atun, tomate, pepsi):
    _pedir(dueno, atun, pepsi, 48)
    _pedir(dueno, tomate, pepsi, 10_000)
    asunto, cuerpo, cantidad = correo.armar_resumen(
        pepsi, firma="Jean Carlo", fecha_visita=pepsi.proxima_visita
    )
    assert cantidad == 2
    assert "La Tienda" in asunto and "visita" in asunto
    assert "Atún lata" in cuerpo and "48 und" in cuerpo
    assert "Tomate chonto" in cuerpo and "10 kg" in cuerpo


def test_sin_pendientes_o_sin_correo_no_se_envia(dueno, atun, pepsi):
    with pytest.raises(ReglaNegocio, match="no tiene pedidos pendientes"):
        correo.encolar(dueno, pepsi)
    sin_correo = servicios.crear_proveedor(dueno, "Sin correo")
    _pedir(dueno, atun, sin_correo, 1)
    with pytest.raises(ReglaNegocio, match="no tiene correo"):
        correo.encolar(dueno, sin_correo)


def test_enviar_ahora(dueno, atun, pepsi):
    _pedir(dueno, atun, pepsi, 48)
    envio = correo.encolar(dueno, pepsi)
    assert correo.enviar(envio)
    envio.refresh_from_db()
    assert envio.estado == EstadoEnvio.ENVIADO
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["pedidos@pepsi.example"]
    assert "Atún lata" in mail.outbox[0].body


def test_sin_servicio_configurado_queda_en_cola(settings, dueno, atun, pepsi):
    settings.CORREO_CONFIGURADO = False
    _pedir(dueno, atun, pepsi, 48)
    envio = correo.encolar(dueno, pepsi)
    assert not correo.enviar(envio)
    envio.refresh_from_db()
    assert envio.estado == EstadoEnvio.PENDIENTE
    assert "no está configurado" in envio.ultimo_error
    # Cuando se configura, sale en la siguiente revisión.
    settings.CORREO_CONFIGURADO = True
    assert correo.enviar_pendientes() == 1
    assert len(mail.outbox) == 1


def test_falla_de_red_reintenta_y_luego_marca_fallido(settings, dueno, atun, pepsi):
    settings.EMAIL_BACKEND = "apps.pedidos.tests.test_correo.BuzonRoto"
    _pedir(dueno, atun, pepsi, 48)
    envio = correo.encolar(dueno, pepsi)
    for _ in range(correo.INTENTOS_MAXIMOS):
        correo.enviar(EnvioResumen.objects.get(pk=envio.pk))
    envio.refresh_from_db()
    assert envio.estado == EstadoEnvio.FALLIDO
    assert envio.intentos == correo.INTENTOS_MAXIMOS
    assert "sin conexión" in envio.ultimo_error


def test_un_envio_no_sale_dos_veces(dueno, atun, pepsi):
    _pedir(dueno, atun, pepsi, 48)
    envio = correo.encolar(dueno, pepsi)
    copia = EnvioResumen.objects.get(pk=envio.pk)
    assert correo.enviar(envio)
    assert not correo.enviar(copia)  # otro proceso con la copia vieja
    assert len(mail.outbox) == 1


# --- Automático -------------------------------------------------------------


def test_automatico_un_dia_antes_y_una_sola_vez(dueno, atun, pepsi):
    _pedir(dueno, atun, pepsi, 48)
    assert correo.revisar(forzar=True) == {"programados": 1, "enviados": 1}
    assert correo.revisar(forzar=True) == {"programados": 0, "enviados": 0}
    envio = EnvioResumen.objects.get()
    assert envio.automatico and envio.fecha_visita == pepsi.proxima_visita
    assert len(mail.outbox) == 1


def test_automatico_respeta_los_dias_de_anticipacion(dueno, atun, pepsi):
    Proveedor.objects.filter(pk=pepsi.pk).update(proxima_visita=hoy() + timedelta(days=3))
    _pedir(dueno, atun, pepsi, 48)
    assert correo.programar_automaticos() == 0
    actualizar_configuracion(dueno, {"dias_aviso_proveedor": 3})
    assert correo.programar_automaticos() == 1


def test_automatico_ignora_proveedores_sin_pendientes_o_sin_correo(dueno, atun, pepsi):
    assert correo.programar_automaticos() == 0
    sin_correo = servicios.crear_proveedor(
        dueno, "Sin correo", proxima_visita=hoy() + timedelta(days=1)
    )
    _pedir(dueno, atun, sin_correo, 1)
    assert correo.programar_automaticos() == 0


def test_revision_al_iniciar_sesion(client, dueno, atun, pepsi):
    _pedir(dueno, atun, pepsi, 48)
    client.post(reverse("usuarios:login"), {"usuario": "jeancarlo", "pin": "1234"})
    assert len(mail.outbox) == 1


def test_error_de_correo_no_impide_iniciar_sesion(settings, client, dueno, atun, pepsi):
    settings.EMAIL_BACKEND = "apps.pedidos.tests.test_correo.BuzonRoto"
    _pedir(dueno, atun, pepsi, 48)
    respuesta = client.post(reverse("usuarios:login"), {"usuario": "jeancarlo", "pin": "1234"})
    assert respuesta.status_code == 302
    assert EnvioResumen.objects.get().estado == EstadoEnvio.PENDIENTE


# --- Pantallas --------------------------------------------------------------


def test_pantallas(cliente_web, dueno, atun, pepsi):
    _pedir(dueno, atun, pepsi, 48)
    web = cliente_web(dueno)
    lista = web.get(reverse("pedidos:proveedores")).content.decode()
    assert "Enviar pedido" in lista and "cada 7 días" in lista
    pagina = web.get(reverse("pedidos:editar_proveedor", args=[pepsi.pk])).content.decode()
    assert "Atún lata" in pagina and "pedidos@pepsi.example" in pagina
    web.post(reverse("pedidos:enviar_pedido", args=[pepsi.pk]))
    assert len(mail.outbox) == 1
    assert "Enviado" in web.get(reverse("pedidos:proveedores")).content.decode()
    web.post(
        reverse("pedidos:editar_proveedor", args=[pepsi.pk]),
        {"nombre": "Pepsi", "correo": "nuevo@pepsi.example", "frecuencia_dias": "14"},
    )
    pepsi.refresh_from_db()
    assert (pepsi.correo, pepsi.frecuencia_dias) == ("nuevo@pepsi.example", 14)


def test_correo_invalido_en_formulario(cliente_web, dueno):
    respuesta = cliente_web(dueno).post(
        reverse("pedidos:proveedores"), {"nombre": "Pepsi", "correo": "no-es-correo"}
    )
    assert respuesta.status_code == 200
    assert not Proveedor.objects.exists()


class BuzonRoto:
    """Backend de correo que siempre falla, como si no hubiera internet."""

    def __init__(self, *args, **kwargs):
        pass

    def send_messages(self, mensajes):
        raise ConnectionError("sin conexión")


# --- Envío al registrar un pedido -------------------------------------------


def _pedir_en_pantalla(web, producto, proveedor, cantidad):
    return web.post(
        reverse("pedidos:nuevo"),
        {
            "producto_id": producto.pk,
            "proveedor_id": proveedor.pk,
            "cantidad": str(cantidad),
            "costo_unitario": "1000",
            "fecha_pedido": hoy().isoformat(),
        },
        follow=True,
    )


def test_al_pedir_se_le_envia_lo_pendiente(cliente_web, dueno, atun, tomate, pepsi):
    web = cliente_web(dueno)
    respuesta = _pedir_en_pantalla(web, atun, pepsi, 24)
    assert "Se le envió el pedido por correo" in respuesta.content.decode()
    assert len(mail.outbox) == 1 and "Atún lata" in mail.outbox[0].body
    _pedir_en_pantalla(web, tomate, pepsi, 5)
    # El segundo correo trae la lista completa, no solo lo nuevo.
    assert len(mail.outbox) == 2
    assert "Atún lata" in mail.outbox[1].body and "Tomate chonto" in mail.outbox[1].body


def test_al_pedir_sin_correo_o_apagado_no_se_envia(cliente_web, dueno, atun, pepsi):
    web = cliente_web(dueno)
    sin_correo = servicios.crear_proveedor(dueno, "Sin correo")
    _pedir_en_pantalla(web, atun, sin_correo, 1)
    actualizar_configuracion(dueno, {"enviar_al_pedir": False})
    _pedir_en_pantalla(web, atun, pepsi, 1)
    assert mail.outbox == [] and not EnvioResumen.objects.exists()


def test_al_pedir_con_falla_de_correo_el_pedido_queda_guardado(
    settings, cliente_web, dueno, atun, pepsi
):
    settings.EMAIL_BACKEND = "apps.pedidos.tests.test_correo.BuzonRoto"
    respuesta = _pedir_en_pantalla(cliente_web(dueno), atun, pepsi, 24)
    assert "quedó en cola" in respuesta.content.decode()
    assert servicios.pendientes().count() == 1


def test_automatico_no_repite_lo_que_ya_se_envio(cliente_web, dueno, atun, tomate, pepsi):
    _pedir_en_pantalla(cliente_web(dueno), atun, pepsi, 24)
    assert correo.programar_automaticos() == 0  # ya lo tiene en su correo
    _pedir(dueno, tomate, pepsi, 1_000)  # pedido nuevo que no se le ha enviado
    assert correo.programar_automaticos() == 1
