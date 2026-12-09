from django.urls import reverse

from apps.nucleo.models import Configuracion


def test_panel_sin_funciones_descartadas(cliente_web, dueno):
    html = cliente_web(dueno).get(reverse("usuarios:configuracion")).content.decode().lower()
    assert "respaldo" not in html and "usb" not in html
    assert not hasattr(Configuracion, "horas_respaldo")
    assert not hasattr(Configuracion, "carpeta_usb")


def test_panel_por_secciones_con_interruptores(cliente_web, dueno):
    html = cliente_web(dueno).get(reverse("usuarios:configuracion")).content.decode()
    for seccion in ("Sesiones y seguridad", "Ventas y fiados", "Pedidos por correo", "Apariencia"):
        assert seccion in html
    assert html.count('class="interruptor"') == 2
    assert "Entre 2 y 120." in html  # rango de los minutos de inactividad
    assert "data-avisar-cambios" in html


def test_guardar_configuracion(cliente_web, dueno):
    respuesta = cliente_web(dueno).post(
        reverse("usuarios:configuracion"),
        {
            "minutos_inactividad": "15",
            "intentos_pin": "5",
            "minutos_bloqueo": "10",
            "limite_deuda": "150000",
            "dias_aviso_proveedor": "2",
            "enviar_al_pedir": "on",
        },
        follow=True,
    )
    assert "Configuración guardada." in respuesta.content.decode()
    config = Configuracion.cargar()
    assert (config.minutos_inactividad, config.limite_deuda, config.dias_aviso_proveedor) == (
        15,
        150_000,
        2,
    )
    assert config.enviar_al_pedir and not config.vender_sin_existencia
