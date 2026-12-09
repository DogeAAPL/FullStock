"""Los avisos se ven bien en todas las pantallas, también al cerrar la sesión."""

import pathlib
import re
import time

from django.conf import settings
from django.urls import reverse

_TEXTO = "La sesión se cerró por inactividad."


def _vencer_sesion(client):
    sesion = client.session
    sesion["ultima_actividad"] = time.time() - 3 * 60 * 60
    sesion.save()


def _aviso(html: str) -> str:
    """El <li> completo que contiene el aviso de inactividad."""
    fin = html.index(_TEXTO)
    return html[html.rindex("<li", 0, fin) : html.index("</li>", fin)]


def test_cierre_por_inactividad_muestra_el_aviso_en_la_entrada(cliente_web, dueno):
    web = cliente_web(dueno)
    _vencer_sesion(web)
    respuesta = web.get(reverse("inventario:lista"), follow=True)
    assert respuesta.redirect_chain[-1][0].startswith(reverse("usuarios:login"))
    html = respuesta.content.decode()
    aviso = _aviso(html)
    # Con estilo (ícono y botón para cerrar) y sin cerrarse solo: quien vuelve al
    # computador debe alcanzar a leerlo.
    assert 'class="mensaje info"' in aviso
    assert 'class="mensaje-icono"' in aviso and 'class="cerrar-mensaje"' in aviso
    assert "data-se-va" not in aviso and "barra-tiempo" not in aviso
    assert 'class="mensajes en-linea"' in html
    assert "js/app.js" in html  # para poder cerrarlo


def test_cierre_por_inactividad_desde_htmx(cliente_web, dueno):
    web = cliente_web(dueno)
    _vencer_sesion(web)
    respuesta = web.get(reverse("inventario:lista"), HTTP_HX_REQUEST="true")
    assert respuesta["HX-Redirect"] == reverse("usuarios:login")
    html = web.get(reverse("usuarios:login")).content.decode()
    assert 'class="mensaje info"' in _aviso(html)


def test_dentro_de_la_app_los_avisos_flotan_y_se_van(cliente_web, dueno):
    web = cliente_web(dueno)
    html = web.post(reverse("pedidos:proveedores"), {"nombre": "Postobón"}, follow=True)
    html = html.content.decode()
    assert '<ul class="mensajes" role="status">' in html
    assert "data-se-va" in html and "barra-tiempo" in html


def test_ninguna_plantilla_muestra_avisos_por_su_cuenta():
    """Todas usan _mensajes.html, para que un cambio de diseño llegue a todas."""
    carpeta = pathlib.Path(settings.BASE_DIR) / "templates"
    por_su_cuenta = [
        str(ruta.relative_to(carpeta))
        for ruta in carpeta.rglob("*.html")
        if ruta.name != "_mensajes.html"
        and re.search(r"\{%\s*(if|for)\s[^%]*\bmessages\b", ruta.read_text(encoding="utf-8"))
    ]
    assert por_su_cuenta == []
