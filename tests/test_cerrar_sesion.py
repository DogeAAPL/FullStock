"""«Cerrar sesión» debe estar en todas las pantallas con sesión iniciada.

Antes el menú lateral tenía alto fijo y no se desplazaba: con el menú largo del
dueño, en pantallas de menos de ~760 px de alto, el botón quedaba fuera de vista.
"""

import os

import pytest
from django.test import Client
from django.urls import URLPattern, URLResolver, get_resolver, reverse

_SALIR = 'action="/salir/"'


def _vistas_get():
    def recorrer(patrones, prefijo=""):
        for p in patrones:
            if isinstance(p, URLResolver):
                yield from recorrer(p.url_patterns, f"{p.namespace}:" if p.namespace else prefijo)
            elif isinstance(p, URLPattern) and not p.pattern.converters:
                yield f"{prefijo}{p.name}"

    return list(recorrer(get_resolver().url_patterns))


def test_toda_pantalla_con_sesion_tiene_cerrar_sesion(cliente_web, dueno):
    web = cliente_web(dueno)
    revisadas = 0
    for nombre in _vistas_get():
        respuesta = web.get(reverse(nombre), follow=True)
        tipo = respuesta.get("Content-Type", "")
        if respuesta.status_code != 200 or "text/html" not in tipo:
            continue  # vistas solo POST, descargas o fragmentos que no son páginas
        html = respuesta.content.decode()
        if "<html" not in html:
            continue  # fragmentos de HTMX
        assert _SALIR in html, f"«Cerrar sesión» falta en {nombre}"
        revisadas += 1
    assert revisadas >= 15


def test_pagina_no_encontrada_con_sesion(cliente_web, dueno):
    respuesta = cliente_web(dueno).get("/no-existe/")
    assert respuesta.status_code == 404
    assert _SALIR in respuesta.content.decode()


def test_pagina_no_encontrada_sin_sesion(dueno):
    respuesta = Client().get("/no-existe/")
    assert respuesta.status_code == 404
    assert "Esta página no existe" in respuesta.content.decode()


# --- En un navegador real ---------------------------------------------------
# Comprueba que el botón se pueda VER y pulsar, que es lo que fallaba.

_TAMANOS = [(1456, 818), (1366, 650), (1280, 600), (1024, 560), (800, 600), (390, 700)]


@pytest.fixture(scope="module")
def navegador():
    sync_api = pytest.importorskip("playwright.sync_api")
    # Playwright deja un bucle asyncio activo en el hilo de la prueba; las consultas
    # de Django que hace la prueba son síncronas y seguras aquí.
    os.environ["DJANGO_ALLOW_ASYNC_UNSAFE"] = "true"
    ruta = os.environ.get("FULLSTOCK_CHROMIUM") or None
    with sync_api.sync_playwright() as p:
        try:
            nav = p.chromium.launch(executable_path=ruta, args=["--no-sandbox"])
        except Exception as error:  # navegador no instalado en este equipo
            if os.environ.get("FULLSTOCK_PRUEBAS_NAVEGADOR") == "1":
                raise
            pytest.skip(f"Chromium no disponible: {error}")
        yield nav
        nav.close()


@pytest.fixture
def servidor(dueno):
    """Servidor en un hilo que usa la misma conexión de la prueba.

    No se usa live_server de pytest-django porque obliga a vaciar las tablas con
    DELETE al terminar, y las tablas de solo inserción lo rechazan (a propósito).
    """
    from django.contrib.staticfiles.handlers import StaticFilesHandler
    from django.db import connections
    from django.test.testcases import LiveServerThread

    conexion = connections["default"]
    if conexion.vendor != "sqlite":
        # Solo SQLite permite compartir la conexión con la transacción abierta.
        # La prueba revisa estilos, no la base de datos: basta con correrla en SQLite.
        pytest.skip("La prueba de navegador corre con SQLite.")
    conexion.inc_thread_sharing()
    hilo = LiveServerThread("localhost", StaticFilesHandler, {"default": conexion}, port=0)
    hilo.daemon = True
    hilo.start()
    hilo.is_ready.wait()
    if hilo.error:
        raise hilo.error
    yield f"http://localhost:{hilo.port}"
    hilo.terminate()
    conexion.dec_thread_sharing()


@pytest.mark.parametrize(("ancho", "alto"), _TAMANOS, ids=[f"{a}x{h}" for a, h in _TAMANOS])
def test_cerrar_sesion_se_alcanza_en_cualquier_pantalla(navegador, servidor, ancho, alto):
    pagina = navegador.new_page(viewport={"width": ancho, "height": alto})
    try:
        pagina.goto(f"{servidor}/entrar/")
        pagina.fill("#id_usuario", "jeancarlo")
        pagina.fill("#id_pin", "1234")
        pagina.click("button[type=submit]")
        for ruta in ("/inventario/", "/reportes/estadisticas/", "/usuarios/"):
            pagina.goto(f"{servidor}{ruta}")
            boton = pagina.locator("button.boton-salir")
            caja = boton.bounding_box()
            assert caja, f"sin botón en {ruta}"
            assert caja["y"] >= 0 and caja["y"] + caja["height"] <= alto, (
                f"«Cerrar sesión» fuera de vista en {ruta} a {ancho}x{alto}"
            )
        boton.click()
        pagina.wait_for_url("**/entrar/")
    finally:
        pagina.close()
