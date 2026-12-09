"""Clave de recuperación conocida, solo en la versión de demostración."""

import pytest
from django.core.management import call_command
from django.urls import reverse

from apps.nucleo.errores import ReglaNegocio
from apps.usuarios import servicios
from apps.usuarios.models import Usuario


def test_fuera_de_la_demo_no_existe(settings, client, dueno):
    settings.DEMO = False
    with pytest.raises(ReglaNegocio):
        servicios.fijar_acceso_demo("jeancarlo", "1234")
    assert servicios.CLAVE_DEMO not in client.get(reverse("usuarios:login")).content.decode()
    assert servicios.CLAVE_DEMO not in client.get(reverse("usuarios:recuperar")).content.decode()


def test_en_la_demo_se_ve_en_la_entrada_y_en_recuperar(settings, client, dueno):
    settings.DEMO = True
    assert servicios.CLAVE_DEMO in client.get(reverse("usuarios:login")).content.decode()
    recuperar = client.get(reverse("usuarios:recuperar")).content.decode()
    assert servicios.CLAVE_DEMO in recuperar and "Usar estos datos" in recuperar


def test_recuperar_con_la_clave_de_la_demo(settings, client, dueno):
    settings.DEMO = True
    servicios.fijar_acceso_demo("jeancarlo", "1234")
    respuesta = client.post(
        reverse("usuarios:recuperar"),
        {
            "usuario": "jeancarlo",
            "clave": servicios.CLAVE_DEMO.lower(),  # sin importar mayúsculas
            "pin": "4321",
            "pin_repetido": "4321",
        },
        follow=True,
    )
    html = respuesta.content.decode()
    assert "Guarda esta clave en papel" in html  # la misma pantalla del primer arranque
    assert Usuario.objects.get(usuario="jeancarlo").check_password("4321")


def test_la_demo_restablece_el_acceso_al_arrancar(settings, db):
    settings.DEMO = True
    call_command("cargar_demo", dias=3)
    dueno = Usuario.objects.get(usuario="jeancarlo")
    servicios.recuperar_con_clave("jeancarlo", servicios.CLAVE_DEMO, "9999", "9999")
    assert not Usuario.objects.get(pk=dueno.pk).check_password("1234")
    call_command("cargar_demo")  # siguiente arranque: los datos ya existen
    dueno.refresh_from_db()
    assert dueno.check_password("1234")
    servicios.recuperar_con_clave("jeancarlo", servicios.CLAVE_DEMO, "1111", "1111")
