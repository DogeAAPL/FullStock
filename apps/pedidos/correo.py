"""Resumen de pedidos por correo para los proveedores.

Flujo: se arma el texto con los pedidos pendientes del proveedor, se guarda en
la cola (EnvioResumen) y se intenta enviar. Si no hay servicio de correo o
falla la conexión, queda pendiente y se reintenta en la siguiente revisión.
Guardar un proveedor o un pedido nunca depende de que el correo salga.
"""

import logging
from datetime import date, timedelta

from django.conf import settings
from django.core.cache import cache
from django.core.mail import EmailMessage
from django.db import IntegrityError, transaction
from django.db.models import Max, Q
from django.utils import timezone

from apps.nucleo import cantidades
from apps.nucleo import servicios as nucleo
from apps.nucleo.errores import ReglaNegocio
from apps.nucleo.fechas import hoy
from apps.nucleo.models import Configuracion

from .models import EnvioResumen, EstadoEnvio, EstadoPedido, Pedido, Proveedor

registro = logging.getLogger(__name__)

INTENTOS_MAXIMOS = 5
_CLAVE_REVISION = "fullstock:correos:ultima_revision"
_DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")


def fecha_legible(dia: date) -> str:
    return f"{_DIAS[dia.weekday()]} {dia:%d/%m}"


def visita_vigente(proveedor: Proveedor) -> date | None:
    """La próxima visita, si no ha pasado; una fecha vieja no se pone en el asunto."""
    if proveedor.proxima_visita and proveedor.proxima_visita >= hoy():
        return proveedor.proxima_visita
    return None


def pendientes_de(proveedor: Proveedor):
    return (
        Pedido.objects.filter(proveedor=proveedor, estado=EstadoPedido.PENDIENTE)
        .select_related("producto")
        .order_by("producto__nombre", "id")
    )


def armar_resumen(proveedor: Proveedor, *, firma: str, fecha_visita: date | None):
    """Devuelve (asunto, cuerpo, cantidad de pedidos)."""
    pedidos = list(pendientes_de(proveedor))
    if not pedidos:
        raise ReglaNegocio(f"{proveedor.nombre} no tiene pedidos pendientes.")
    negocio = settings.TIENDA_NOMBRE or "FullStock"
    if fecha_visita:
        visita = fecha_legible(fecha_visita)
        asunto = f"Pedido de {negocio} para su visita del {visita}"
        intro = f"Hola, {proveedor.nombre}. Para su próxima visita ({visita}) necesitamos:"
    else:
        asunto = f"Pedido de {negocio}"
        intro = f"Hola, {proveedor.nombre}. Necesitamos los siguientes productos:"
    ancho = max(len(p.producto.nombre) for p in pedidos) + 4
    lineas = [
        f"  - {p.producto.nombre.ljust(ancho, '.')} "
        f"{cantidades.formatear(p.cantidad, p.producto.unidad)}"
        for p in pedidos
    ]
    cuerpo = "\n".join([intro, "", *lineas, "", "Gracias,", f"{negocio} ({firma})"])
    return asunto, cuerpo, len(pedidos)


def encolar(
    por, proveedor: Proveedor, *, automatico: bool = False, fecha_visita: date | None = None
) -> EnvioResumen | None:
    """Crea el envío en la cola. En automático devuelve None si esa visita ya tiene uno."""
    if por is not None and not por.tiene_permiso("pedidos"):
        raise ReglaNegocio("No tienes permiso para enviar pedidos.")
    if not proveedor.correo:
        raise ReglaNegocio(f"{proveedor.nombre} no tiene correo registrado.")
    firma = por.nombre if por is not None else "envío automático"
    asunto, cuerpo, cantidad = armar_resumen(proveedor, firma=firma, fecha_visita=fecha_visita)
    try:
        with transaction.atomic():
            envio = EnvioResumen.objects.create(
                proveedor=proveedor,
                destinatario=proveedor.correo,
                asunto=asunto,
                cuerpo=cuerpo,
                cantidad_pedidos=cantidad,
                fecha_visita=fecha_visita,
                automatico=automatico,
                creado_por=por,
            )
    except IntegrityError:
        if automatico:
            return None  # esa visita ya se avisó
        raise
    nucleo.registrar(por, "pedidos.encolar_correo", proveedor=proveedor.pk, envio=envio.pk)
    return envio


def enviar(envio: EnvioResumen) -> bool:
    """Intenta enviar un envío pendiente. Devuelve True si salió."""
    if not settings.CORREO_CONFIGURADO:
        EnvioResumen.objects.filter(pk=envio.pk, estado=EstadoEnvio.PENDIENTE).update(
            ultimo_error="El servicio de correo no está configurado."
        )
        return False
    # Se reserva el envío para que dos procesos no lo manden a la vez.
    reservado = EnvioResumen.objects.filter(
        pk=envio.pk, estado=EstadoEnvio.PENDIENTE, intentos=envio.intentos
    ).update(intentos=envio.intentos + 1)
    if not reservado:
        return False
    try:
        EmailMessage(envio.asunto, envio.cuerpo, to=[envio.destinatario]).send()
    except Exception as error:  # red caída, clave inválida, cuota agotada...
        registro.warning("No se pudo enviar el correo %s: %s", envio.pk, error)
        estado = (
            EstadoEnvio.FALLIDO if envio.intentos + 1 >= INTENTOS_MAXIMOS else EstadoEnvio.PENDIENTE
        )
        EnvioResumen.objects.filter(pk=envio.pk).update(
            estado=estado, ultimo_error=str(error)[:300]
        )
        return False
    EnvioResumen.objects.filter(pk=envio.pk).update(
        estado=EstadoEnvio.ENVIADO, enviado_en=timezone.now(), ultimo_error=""
    )
    return True


def enviar_pendientes(limite: int = 20) -> int:
    enviados = 0
    for envio in EnvioResumen.objects.filter(estado=EstadoEnvio.PENDIENTE).order_by("id")[:limite]:
        enviados += enviar(envio)
    return enviados


def avisar_pedido_nuevo(por, proveedor: Proveedor) -> tuple[str, str] | None:
    """Tras registrar un pedido: le envía al proveedor la lista de lo pendiente.

    Devuelve (nivel, mensaje) para mostrar, o None si no aplica. Nunca lanza:
    el pedido ya quedó guardado aunque el correo no salga.
    """
    if not proveedor.correo or not Configuracion.cargar().enviar_al_pedir:
        return None
    try:
        envio = encolar(por, proveedor, fecha_visita=visita_vigente(proveedor))
        salio = enviar(envio)
    except Exception:
        registro.exception("No se pudo avisar al proveedor %s", proveedor.pk)
        return (
            "info",
            "El correo al proveedor no se pudo preparar; puedes enviarlo desde Proveedores.",
        )
    if salio:
        return ("success", f"Se le envió el pedido por correo ({envio.destinatario}).")
    if settings.CORREO_CONFIGURADO:
        return ("info", "El correo al proveedor quedó en cola; se reintentará automáticamente.")
    return (
        "info",
        "El correo al proveedor quedó en cola hasta que se configure el servicio de correo.",
    )


def programar_automaticos(dia: date | None = None) -> int:
    """Encola el resumen de los proveedores que vienen pronto y tienen pedidos pendientes.

    Si ya se le envió un correo después de su último pedido, no se le repite.
    """
    dia = dia or hoy()
    anticipacion = Configuracion.cargar().dias_aviso_proveedor
    proveedores = (
        Proveedor.objects.exclude(correo="")
        .filter(
            proxima_visita__gte=dia,
            proxima_visita__lte=dia + timedelta(days=anticipacion),
            pedidos__estado=EstadoPedido.PENDIENTE,
        )
        .annotate(
            ultimo_pedido=Max(
                "pedidos__creado_en", filter=Q(pedidos__estado=EstadoPedido.PENDIENTE)
            ),
            ultimo_envio=Max("envios__creado_en", filter=~Q(envios__estado=EstadoEnvio.FALLIDO)),
        )
        .distinct()
    )
    creados = 0
    for proveedor in proveedores:
        if proveedor.ultimo_envio and proveedor.ultimo_envio >= proveedor.ultimo_pedido:
            continue  # ya tiene todo lo pendiente en su correo
        envio = encolar(None, proveedor, automatico=True, fecha_visita=proveedor.proxima_visita)
        creados += envio is not None
    return creados


def revisar(forzar: bool = False) -> dict:
    """Programa y envía. Se llama al iniciar sesión; corre como mucho una vez por hora.

    Nunca lanza errores: el correo no puede impedir usar la tienda.
    """
    if not forzar and cache.get(_CLAVE_REVISION):
        return {"omitido": True}
    cache.set(_CLAVE_REVISION, True, 60 * 60)
    try:
        programados = programar_automaticos()
        enviados = enviar_pendientes()
    except Exception:
        registro.exception("Falló la revisión de correos a proveedores")
        return {"error": True}
    return {"programados": programados, "enviados": enviados}
