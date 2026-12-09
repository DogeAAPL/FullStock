import contextlib
from datetime import date, timedelta

from django.conf import settings
from django.contrib import messages
from django.db.models import F, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST

from apps.catalogo import servicios as catalogo
from apps.catalogo.models import Producto
from apps.nucleo.cantidades import a_base, desde_base
from apps.nucleo.decoradores import requiere_permiso
from apps.nucleo.dinero import formatear_pesos, leer_pesos, subtotal
from apps.nucleo.errores import ReglaNegocio
from apps.nucleo.fechas import hoy
from apps.nucleo.filtros import citado, filtros_activos, nombre_de
from apps.nucleo.numeros import formatear_decimal, leer_numero
from apps.nucleo.texto import normalizar
from apps.usuarios.models import Usuario

from . import correo, servicios
from .forms import PedidoForm, ProveedorForm, RecibirForm
from .models import EstadoPedido, Pedido, Proveedor

# --- Pedidos ----------------------------------------------------------------


ESPERAS = (("3", "Más de 3 días"), ("7", "Más de una semana"))
ESTADOS_HISTORIAL = (
    ("recibido", "Recibidos"),
    ("faltante", "Llegó menos de lo pedido"),
    ("cancelado", "Cancelados"),
)
_LIMITE_HISTORIAL = 200


def _filtro_comun(pedidos, datos):
    if texto := normalizar(datos.get("q", "")):
        pedidos = pedidos.filter(producto__nombre_normalizado__contains=texto)
    if (proveedor := datos.get("proveedor", "")).isdigit():
        pedidos = pedidos.filter(proveedor_id=int(proveedor))
    return pedidos


def _opciones(consulta) -> list[tuple[str, str]]:
    return [
        (str(pk), nombre) for pk, nombre in consulta.order_by("nombre").values_list("pk", "nombre")
    ]


def _fecha_legible(texto: str) -> str | None:
    dia = _fecha(texto)
    return f"{dia:%d/%m/%Y}" if dia else None


def _fecha(texto: str):
    with contextlib.suppress(ValueError):
        return date.fromisoformat(texto)
    return None


@requiere_permiso("pedidos")
def pendientes(request):
    datos = request.GET
    pedidos = _filtro_comun(servicios.pendientes(), datos)
    if (quien := datos.get("quien", "")).isdigit():
        pedidos = pedidos.filter(creado_por_id=int(quien))
    dia = hoy()
    if (espera := datos.get("espera", "")).isdigit():
        pedidos = pedidos.filter(fecha_pedido__lt=dia - timedelta(days=int(espera)))
    lista = list(pedidos)
    for pedido in lista:
        pedido.dias_espera = (dia - pedido.fecha_pedido).days
    contexto = {
        "pedidos": lista,
        "total_pendientes": servicios.pendientes().count(),
        "costo_texto": "costo estimado "
        + formatear_pesos(
            sum(subtotal(p.costo_unitario, p.cantidad, p.producto.unidad) for p in lista)
        ),
        "f": datos,
        "chips": (
            chips := filtros_activos(
                request,
                {
                    "q": ("Producto", citado),
                    "proveedor": ("Proveedor", nombre_de(Proveedor)),
                    "quien": ("Lo pidió", nombre_de(Usuario)),
                    "espera": ("Esperando", dict(ESPERAS)),
                },
            )
        ),
        "filtrado": bool(chips),
        "proveedores": _opciones(
            Proveedor.objects.filter(pedidos__estado=EstadoPedido.PENDIENTE).distinct()
        ),
        "personas": _opciones(
            Usuario.objects.filter(pedidos_creados__estado=EstadoPedido.PENDIENTE).distinct()
        ),
        "esperas": ESPERAS,
    }
    if request.headers.get("HX-Request"):
        return render(request, "pedidos/_tabla_pendientes.html", contexto)
    return render(request, "pedidos/pendientes.html", contexto)


@requiere_permiso("pedidos")
def historial(request):
    datos = request.GET
    pedidos = _filtro_comun(servicios.historial(), datos)
    estado = datos.get("estado", "")
    if estado in (EstadoPedido.RECIBIDO, EstadoPedido.CANCELADO):
        pedidos = pedidos.filter(estado=estado)
    elif estado == "faltante":
        pedidos = pedidos.filter(estado=EstadoPedido.RECIBIDO, cantidad_recibida__lt=F("cantidad"))
    # Recibidos por fecha de llegada; cancelados por la fecha en que se pidieron.
    if desde := _fecha(datos.get("desde", "")):
        pedidos = pedidos.filter(
            Q(fecha_llegada__gte=desde) | Q(fecha_llegada__isnull=True, fecha_pedido__gte=desde)
        )
    if hasta := _fecha(datos.get("hasta", "")):
        pedidos = pedidos.filter(
            Q(fecha_llegada__lte=hasta) | Q(fecha_llegada__isnull=True, fecha_pedido__lte=hasta)
        )
    total = pedidos.count()
    gasto = pedidos.aggregate(t=Sum("gasto"))["t"] or 0
    contexto = {
        "pedidos": pedidos[:_LIMITE_HISTORIAL],
        "total": total,
        "gasto_texto": f"gasto {formatear_pesos(gasto)}"
        + (
            f" · se muestran los {_LIMITE_HISTORIAL} más recientes"
            if total > _LIMITE_HISTORIAL
            else ""
        ),
        "limite": _LIMITE_HISTORIAL,
        "f": datos,
        "chips": (
            chips := filtros_activos(
                request,
                {
                    "q": ("Producto", citado),
                    "proveedor": ("Proveedor", nombre_de(Proveedor)),
                    "estado": ("Estado", dict(ESTADOS_HISTORIAL)),
                    "desde": ("Desde", _fecha_legible),
                    "hasta": ("Hasta", _fecha_legible),
                },
            )
        ),
        "filtrado": bool(chips),
        "proveedores": _opciones(Proveedor.objects.all()),
        "estados": ESTADOS_HISTORIAL,
    }
    if request.headers.get("HX-Request"):
        return render(request, "pedidos/_tabla_historial.html", contexto)
    return render(request, "pedidos/historial.html", contexto)


def _producto_elegido(producto_id) -> Producto | None:
    if not producto_id:
        return None
    return Producto.objects.filter(pk=producto_id, activo=True).first()


def _contexto_pedido(form, producto) -> dict:
    datos = form.data if form.is_bound else {}
    total = None
    try:
        if producto and datos.get("cantidad") and datos.get("costo_unitario"):
            total = subtotal(
                leer_pesos(datos["costo_unitario"]),
                a_base(leer_numero(datos["cantidad"]), producto.unidad),
                producto.unidad,
            )
    except ValueError:
        total = None
    return {
        "form": form,
        "producto": producto,
        "ya_pedidos": list(servicios.pendientes_de(producto.pk)) if producto else [],
        "total": total,
    }


@requiere_permiso("pedidos")
def nuevo(request):
    proveedores = Proveedor.objects.order_by("nombre")
    datos = request.POST if request.method == "POST" else None
    form = PedidoForm(datos, proveedores=proveedores, initial={"fecha_pedido": hoy()})
    producto = _producto_elegido(request.POST.get("producto_id") or request.GET.get("producto"))
    if request.method == "POST" and form.is_valid():
        try:
            if producto is None:
                raise ReglaNegocio("Elige un producto.")
            pedido = servicios.crear_pedido(
                request.user,
                producto_id=producto.pk,
                proveedor_id=form.cleaned_data["proveedor_id"],
                cantidad=a_base(leer_numero(form.cleaned_data["cantidad"]), producto.unidad),
                costo_unitario=leer_pesos(form.cleaned_data["costo_unitario"]),
                fecha_pedido=form.cleaned_data["fecha_pedido"],
            )
        except (ValueError, ReglaNegocio) as error:
            form.add_error(None, str(error))
        else:
            messages.success(request, f"Pedido de «{producto.nombre}» guardado.")
            if aviso := correo.avisar_pedido_nuevo(request.user, pedido.proveedor):
                getattr(messages, aviso[0])(request, aviso[1])
            return redirect("pedidos:pendientes")
    contexto = _contexto_pedido(form, producto)
    contexto["sin_proveedores"] = not proveedores.exists()
    return render(request, "pedidos/nuevo.html", contexto)


@requiere_permiso("pedidos")
@require_GET
def buscar_productos(request):
    texto = request.GET.get("q", "")
    productos = catalogo.buscar(texto, limite=8) if texto.strip() else []
    return render(request, "pedidos/_resultados.html", {"productos": productos})


@requiere_permiso("pedidos")
@require_GET
def elegir_producto(request, pk: int):
    """Fragmento con el producto elegido y el aviso si ya hay pedidos pendientes."""
    producto = get_object_or_404(Producto, pk=pk, activo=True) if pk else None
    return render(
        request,
        "pedidos/_producto.html",
        {"producto": producto, "ya_pedidos": servicios.pendientes_de(pk) if producto else []},
    )


@requiere_permiso("pedidos")
@require_GET
def resumen(request):
    producto = _producto_elegido(request.GET.get("producto_id"))
    form = PedidoForm(request.GET, proveedores=Proveedor.objects.all())
    contexto = _contexto_pedido(form, producto)
    contexto["proveedor"] = Proveedor.objects.filter(
        pk=request.GET.get("proveedor_id") or 0
    ).first()
    return render(request, "pedidos/_resumen.html", contexto)


@requiere_permiso("pedidos")
def recibir(request, pk: int):
    pedido = get_object_or_404(
        Pedido.objects.select_related("producto", "proveedor"), pk=pk, estado=EstadoPedido.PENDIENTE
    )
    unidad = pedido.producto.unidad
    inicial = {
        "cantidad_recibida": formatear_decimal(desde_base(pedido.cantidad, unidad)),
        "costo_unitario": formatear_decimal(pedido.costo_unitario),
        "fecha_llegada": hoy(),
    }
    form = RecibirForm(request.POST or None, initial=inicial)
    llegada = None
    if form.is_bound:
        try:
            llegada = a_base(leer_numero(form.data.get("cantidad_recibida", "")), unidad)
            costo = leer_pesos(form.data.get("costo_unitario", ""))
        except ValueError as error:
            form.add_error(None, str(error))
            llegada = None
    # "revisar" solo recalcula el resumen; no confirma la llegada.
    confirmar = request.method == "POST" and "revisar" not in request.POST
    if confirmar and form.is_valid() and llegada is not None:
        try:
            servicios.recibir_pedido(
                request.user,
                pedido_id=pedido.pk,
                cantidad_recibida=llegada,
                costo_unitario=costo,
                fecha_llegada=form.cleaned_data["fecha_llegada"],
            )
        except ReglaNegocio as error:
            form.add_error(None, str(error))
        else:
            messages.success(request, f"Llegada de «{pedido.producto.nombre}» registrada.")
            return redirect("pedidos:pendientes")
    cantidad_vista = llegada if llegada is not None else pedido.cantidad
    costo_vista = pedido.costo_unitario
    if form.is_bound:
        with contextlib.suppress(ValueError):
            costo_vista = leer_pesos(form.data.get("costo_unitario", ""))
    return render(
        request,
        "pedidos/recibir.html",
        {
            "form": form,
            "pedido": pedido,
            "llegada": cantidad_vista,
            "faltante": max(pedido.cantidad - cantidad_vista, 0),
            "gasto": subtotal(costo_vista, cantidad_vista, unidad),
            "costo_vista": costo_vista,
        },
    )


@requiere_permiso("pedidos")
def cancelar(request, pk: int):
    pedido = get_object_or_404(
        Pedido.objects.select_related("producto", "proveedor"), pk=pk, estado=EstadoPedido.PENDIENTE
    )
    if request.method == "POST":
        try:
            servicios.cancelar_pedido(request.user, pedido_id=pk)
        except ReglaNegocio as error:
            return render(
                request, "pedidos/_cancelar.html", {"pedido": pedido, "error": str(error)}
            )
        messages.success(request, f"Pedido de «{pedido.producto.nombre}» cancelado.")
        respuesta = HttpResponse(status=204)
        respuesta["HX-Redirect"] = reverse("pedidos:pendientes")
        return respuesta
    return render(request, "pedidos/_cancelar.html", {"pedido": pedido})


# --- Proveedores ------------------------------------------------------------


@requiere_permiso("proveedores")
def proveedores(request):
    form = ProveedorForm(request.POST or None)
    repetidos = []
    if request.method == "POST" and form.is_valid():
        repetidos = servicios.proveedores_con_mismo_nombre(form.cleaned_data["nombre"])
        if not repetidos or request.POST.get("confirmar") == "1":
            try:
                proveedor = servicios.crear_proveedor(request.user, **form.cleaned_data)
            except ReglaNegocio as error:
                form.add_error(None, str(error))
            else:
                messages.success(request, f"Proveedor «{proveedor.nombre}» guardado.")
                return redirect("pedidos:proveedores")
    texto = request.GET.get("q", "")
    lista = servicios.proveedores_con_pendientes()
    if texto.strip():
        lista = lista.filter(nombre_normalizado__contains=normalizar(texto))
    contexto = {
        "form": form,
        "proveedores": lista,
        "q": texto,
        "repetidos": repetidos,
        "hoy": hoy(),
        "puede_enviar": request.user.tiene_permiso("pedidos"),
    }
    if request.headers.get("HX-Request") and request.method == "GET":
        return render(request, "pedidos/_tabla_proveedores.html", contexto)
    return render(request, "pedidos/proveedores.html", contexto)


@requiere_permiso("proveedores")
def editar_proveedor(request, pk: int):
    proveedor = get_object_or_404(Proveedor, pk=pk)
    inicial = {
        "nombre": proveedor.nombre,
        "telefono": proveedor.telefono,
        "correo": proveedor.correo,
        "frecuencia_dias": proveedor.frecuencia_dias,
        "proxima_visita": proveedor.proxima_visita,
    }
    form = ProveedorForm(request.POST or None, initial=inicial)
    if request.method == "POST" and form.is_valid():
        try:
            servicios.actualizar_proveedor(request.user, proveedor, **form.cleaned_data)
        except ReglaNegocio as error:
            form.add_error(None, str(error))
        else:
            messages.success(request, f"Datos de «{proveedor.nombre}» guardados.")
            return redirect("pedidos:proveedores")
    pendientes = list(correo.pendientes_de(proveedor))
    vista_previa = None
    if pendientes and proveedor.correo:
        asunto, cuerpo, _ = correo.armar_resumen(
            proveedor, firma=request.user.nombre, fecha_visita=proveedor.proxima_visita
        )
        vista_previa = {"asunto": asunto, "cuerpo": cuerpo}
    return render(
        request,
        "pedidos/editar_proveedor.html",
        {
            "form": form,
            "proveedor": proveedor,
            "pendientes": pendientes,
            "envios": proveedor.envios.select_related("creado_por")[:10],
            "vista_previa": vista_previa,
            "correo_configurado": settings.CORREO_CONFIGURADO,
            "dias_aviso": request.configuracion.dias_aviso_proveedor,
            "puede_enviar": request.user.tiene_permiso("pedidos"),
        },
    )


@requiere_permiso("pedidos")
@require_POST
def enviar_pedido(request, pk: int):
    """Botón «Enviar pedido ahora»: encola el resumen e intenta mandarlo ya."""
    proveedor = get_object_or_404(Proveedor, pk=pk)
    try:
        envio = correo.encolar(
            request.user, proveedor, fecha_visita=correo.visita_vigente(proveedor)
        )
    except ReglaNegocio as error:
        messages.error(request, str(error))
    else:
        if correo.enviar(envio):
            messages.success(
                request, f"Pedido enviado a {proveedor.nombre} ({envio.destinatario})."
            )
        else:
            messages.info(
                request,
                "El pedido quedó en cola y se enviará automáticamente"
                + ("" if settings.CORREO_CONFIGURADO else " cuando se configure el correo")
                + ".",
            )
    destino = request.POST.get("volver", "")
    if not url_has_allowed_host_and_scheme(destino, allowed_hosts={request.get_host()}):
        destino = "pedidos:proveedores"
    return redirect(destino)
