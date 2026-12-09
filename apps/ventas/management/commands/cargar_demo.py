"""Datos de demostración: 45 días de una tienda de barrio.

    python manage.py cargar_demo              # carga si la base está vacía
    python manage.py cargar_demo --reiniciar  # borra todo y vuelve a cargar (solo PostgreSQL)

Usuarios (usuario / PIN):
- jeancarlo / 1234 — Jean Carlo, el dueño
- marta / 5678 — Marta Lucía, atiende en la mañana; puede fiar y recibir abonos
- andres / 9012 — Andrés, atiende en la tarde; solo puede vender

No se inventan cifras sueltas: se simula la tienda día por día con los mismos
servicios que usa la aplicación, moviendo el reloj a cada momento. Así todo
cuadra entre sí: los proveedores pasan cada tantos días y lo que se les pide
depende de lo que se vendió, los fiados se abonan en quincena, se dan de baja
perecederos dañados, se anulan algunas ventas y la caja se cierra cada noche.

SOLO PARA DEMOSTRACIÓN. En la versión de demostración (FULLSTOCK_DEMO=1) con
PostgreSQL, los datos se recargan solos al arrancar si quedaron viejos (la
última venta tiene más de 7 días), para que la demo siempre se vea al día.
"""

import math
import random
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from unittest import mock

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone

from apps.catalogo.models import Producto
from apps.fiados import servicios as fiados
from apps.inventario import servicios as inventario
from apps.inventario.models import MotivoAjuste, TipoMovimiento
from apps.nucleo.cantidades import Unidad
from apps.nucleo.dinero import subtotal
from apps.nucleo.fechas import hoy
from apps.nucleo.permisos import POR_DEFECTO
from apps.nucleo.servicios import actualizar_configuracion
from apps.pedidos import servicios as pedidos
from apps.pedidos.models import EstadoPedido, Pedido
from apps.reportes import servicios as reportes
from apps.usuarios import servicios as usuarios
from apps.usuarios.models import Usuario
from apps.ventas import servicios as ventas
from apps.ventas.models import Venta
from apps.ventas.servicios import LineaNueva

DIAS = 45
SEMILLA = 20261208
DIAS_PARA_RECARGAR = 7

K, L, U = Unidad.KILO, Unidad.LIBRA, Unidad.UNIDAD


@dataclass(frozen=True)
class Prov:
    nombre: str
    telefono: str
    cada: int  # días entre visitas
    hora: int  # hora a la que llega
    # Días que faltan para su próxima visita al terminar la simulación.
    proxima_en: int


PROVEEDORES = {
    "trigal": Prov("Panadería El Trigal", "300 000 0011", 1, 6, 1),
    "colanta": Prov("Colanta", "", 2, 7, 2),
    "cosecha": Prov("Distribuidora La Cosecha", "300 000 0012", 3, 8, 1),
    "porvenir": Prov("Granja Avícola El Porvenir", "300 000 0013", 7, 9, 2),
    "postobon": Prov("Postobón", "", 7, 10, 3),
    "cocacola": Prov("Coca-Cola FEMSA", "", 7, 10, 5),
    "valle": Prov("Granos y Abarrotes del Valle", "300 000 0014", 15, 9, 6),
}


@dataclass(frozen=True)
class Prod:
    nombre: str
    unidad: str
    precio: int  # por unidad de venta (kilo, libra o unidad)
    costo: int  # lo que cobra el proveedor por esa misma unidad
    proveedor: str
    paquete: int  # se pide de a esto (unidad mínima: gramos o unidades)


PRODUCTOS = [
    # Panadería: viene todos los días a las 6.
    Prod("Pan aliñado", U, 500, 330, "trigal", 10),
    Prod("Mogolla integral", U, 700, 460, "trigal", 10),
    # Lácteos.
    Prod("Leche entera 1 L (bolsa)", U, 4_300, 3_500, "colanta", 12),
    Prod("Kumis 200 g", U, 2_300, 1_750, "colanta", 6),
    Prod("Queso campesino", L, 9_500, 7_400, "colanta", 2_500),
    Prod("Mantequilla 125 g", U, 4_600, 3_600, "colanta", 6),
    # Frutas y verduras.
    Prod("Tomate chonto", K, 4_200, 3_000, "cosecha", 5_000),
    Prod("Papa pastusa", K, 3_000, 2_100, "cosecha", 10_000),
    Prod("Cebolla cabezona", K, 3_800, 2_700, "cosecha", 5_000),
    Prod("Cebolla larga", L, 1_800, 1_150, "cosecha", 2_500),
    Prod("Plátano hartón", U, 1_200, 800, "cosecha", 10),
    Prod("Yuca", K, 2_800, 1_900, "cosecha", 5_000),
    Prod("Limón tahití", K, 4_000, 2_800, "cosecha", 2_000),
    Prod("Banano", K, 3_200, 2_200, "cosecha", 5_000),
    # Huevos: se piden por cubeta de 30.
    Prod("Huevo AA", U, 650, 480, "porvenir", 30),
    # Bebidas.
    Prod("Gaseosa Colombiana 1,5 L", U, 5_800, 4_500, "postobon", 6),
    Prod("Gaseosa Manzana 400 ml", U, 2_500, 1_850, "postobon", 12),
    Prod("Agua Cristal 600 ml", U, 1_800, 1_250, "postobon", 12),
    Prod("Jugo Hit 500 ml", U, 2_800, 2_050, "postobon", 12),
    Prod("Coca-Cola 1,5 L", U, 6_500, 5_100, "cocacola", 6),
    Prod("Coca-Cola 400 ml", U, 3_000, 2_250, "cocacola", 12),
    # Abarrotes y aseo.
    Prod("Arroz Diana 500 g", U, 2_600, 2_050, "valle", 25),
    Prod("Lenteja 500 g", U, 3_600, 2_800, "valle", 12),
    Prod("Frijol cargamanto 500 g", U, 6_500, 5_200, "valle", 12),
    Prod("Azúcar 1 kg", U, 4_900, 3_950, "valle", 12),
    Prod("Panela", L, 2_600, 1_900, "valle", 12_500),
    Prod("Aceite 1 L", U, 11_800, 9_600, "valle", 12),
    Prod("Sal refinada 500 g", U, 1_500, 1_050, "valle", 12),
    Prod("Pasta spaghetti 250 g", U, 2_000, 1_500, "valle", 24),
    Prod("Atún en aceite 170 g", U, 6_200, 4_900, "valle", 12),
    Prod("Café molido 250 g", U, 9_800, 7_900, "valle", 6),
    Prod("Chocolate de mesa 250 g", U, 6_900, 5_400, "valle", 6),
    Prod("Jabón en barra", U, 3_200, 2_400, "valle", 12),
    Prod("Papel higiénico x4", U, 7_500, 5_900, "valle", 12),
    Prod("Detergente 500 g", U, 5_400, 4_200, "valle", 12),
]
PERECEDEROS = {
    "Tomate chonto": (200, 600),
    "Banano": (300, 800),
    "Plátano hartón": (1, 3),
    "Pan aliñado": (2, 6),
    "Mogolla integral": (1, 4),
    "Limón tahití": (100, 300),
}

# Qué se lleva la gente. Cada canasta: (peso, horas, fiable, [(producto, cantidades, prob)]).
# Las cantidades van en la unidad mínima (gramos para kilo y libra).
CANASTAS = {
    "desayuno": (
        22,
        (6, 9),
        True,
        [
            ("Pan aliñado", (2, 3, 4, 5, 6), 0.8),
            ("Mogolla integral", (2, 3, 4), 0.25),
            ("Leche entera 1 L (bolsa)", (1, 1, 2), 0.6),
            ("Huevo AA", (3, 6, 6, 12), 0.35),
            ("Queso campesino", (250, 500), 0.12),
            ("Mantequilla 125 g", (1,), 0.08),
            ("Chocolate de mesa 250 g", (1,), 0.05),
            ("Café molido 250 g", (1,), 0.04),
            ("Kumis 200 g", (1, 2), 0.1),
        ],
    ),
    "almuerzo": (
        20,
        (9, 12),
        True,
        [
            ("Arroz Diana 500 g", (1, 2, 2), 0.55),
            ("Papa pastusa", (1_000, 1_500, 2_000), 0.5),
            ("Tomate chonto", (500, 750, 1_000), 0.5),
            ("Cebolla cabezona", (500, 1_000), 0.35),
            ("Cebolla larga", (500,), 0.2),
            ("Plátano hartón", (1, 2, 3), 0.35),
            ("Yuca", (1_000, 1_500), 0.12),
            ("Aceite 1 L", (1,), 0.1),
            ("Lenteja 500 g", (1,), 0.12),
            ("Frijol cargamanto 500 g", (1,), 0.08),
            ("Pasta spaghetti 250 g", (1, 2), 0.12),
            ("Atún en aceite 170 g", (1,), 0.08),
            ("Limón tahití", (250, 500), 0.15),
            ("Sal refinada 500 g", (1,), 0.04),
        ],
    ),
    "bebida": (
        20,
        (11, 20),
        False,
        [
            ("Coca-Cola 400 ml", (1, 2), 0.3),
            ("Gaseosa Manzana 400 ml", (1, 2), 0.22),
            ("Agua Cristal 600 ml", (1, 2), 0.2),
            ("Jugo Hit 500 ml", (1,), 0.18),
            ("Coca-Cola 1,5 L", (1,), 0.16),
            ("Gaseosa Colombiana 1,5 L", (1,), 0.14),
            ("Pan aliñado", (1, 2), 0.15),
        ],
    ),
    "huevos": (9, (7, 19), True, [("Huevo AA", (6, 12, 12, 15, 30), 1.0)]),
    "cocina": (
        8,
        (14, 19),
        True,
        [
            ("Panela", (500, 1_000), 0.55),
            ("Azúcar 1 kg", (1,), 0.3),
            ("Café molido 250 g", (1,), 0.2),
            ("Chocolate de mesa 250 g", (1,), 0.15),
            ("Leche entera 1 L (bolsa)", (1,), 0.3),
            ("Sal refinada 500 g", (1,), 0.08),
        ],
    ),
    "aseo": (
        6,
        (9, 19),
        True,
        [
            ("Jabón en barra", (1, 2), 0.55),
            ("Papel higiénico x4", (1,), 0.5),
            ("Detergente 500 g", (1,), 0.35),
        ],
    ),
    "fruta": (
        6,
        (10, 18),
        False,
        [("Banano", (500, 1_000), 0.7), ("Limón tahití", (250, 500), 0.4)],
    ),
    "mercado": (
        2,
        (16, 20),
        True,
        [
            ("Arroz Diana 500 g", (4, 6), 1.0),
            ("Aceite 1 L", (1,), 0.8),
            ("Azúcar 1 kg", (1, 2), 0.7),
            ("Panela", (1_000, 1_500), 0.6),
            ("Lenteja 500 g", (1, 2), 0.6),
            ("Frijol cargamanto 500 g", (1,), 0.5),
            ("Café molido 250 g", (1,), 0.5),
            ("Papel higiénico x4", (1,), 0.6),
            ("Jabón en barra", (2,), 0.5),
            ("Huevo AA", (30,), 0.5),
            ("Sal refinada 500 g", (1,), 0.3),
            ("Atún en aceite 170 g", (2,), 0.3),
        ],
    ),
}
VENTAS_POR_DIA = 26
FACTOR_DIA = {0: 0.9, 1: 0.85, 2: 0.9, 3: 0.95, 4: 1.15, 5: 1.3, 6: 1.1}


@dataclass(frozen=True)
class Fiador:
    nombre: str
    telefono: str
    peso: int
    paga: str  # quincena, quincena_mitad, sabado, fin_de_mes, cuando_puede


CLIENTES = [
    Fiador("Rosa Elvira Cárdenas", "300 000 0101", 4, "quincena"),
    Fiador("Álvaro Mejía (taller de motos)", "300 000 0102", 3, "sabado"),
    Fiador("Luz Dary Ocampo", "300 000 0103", 3, "quincena"),
    Fiador("Wilmer Hurtado (vigilante)", "300 000 0104", 3, "quincena_mitad"),
    Fiador("Familia Quintero, casa 14", "", 2, "fin_de_mes"),
    Fiador("Yeison Cortés", "300 000 0105", 2, "cuando_puede"),
    Fiador("Gloria Benítez (profesora)", "300 000 0106", 2, "fin_de_mes"),
    Fiador("Carmen (la de las arepas)", "", 2, "sabado"),
]
DEUDA_MAXIMA = 200_000  # límite de deuda configurado en la demo
ANULACIONES = (
    "Se registró dos veces",
    "El cliente devolvió el producto",
    "Error en la cantidad",
    "Se cobró el producto equivocado",
)


@contextmanager
def _reloj(momento: datetime):
    """Mueve el reloj de Django: lo que se guarde queda con esta fecha y hora."""
    with mock.patch("django.utils.timezone.now", return_value=momento):
        yield


def _momento(dia: date, hora: int, minuto: int = 0) -> datetime:
    return timezone.make_aware(datetime.combine(dia, time(hora, minuto)))


def _ultimo_del_mes(dia: date) -> bool:
    return (dia + timedelta(days=1)).month != dia.month


class Command(BaseCommand):
    help = "Carga 45 días simulados de una tienda de barrio para la demostración."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reiniciar",
            action="store_true",
            help="Borra todos los datos y vuelve a cargar la demo (solo PostgreSQL).",
        )
        parser.add_argument("--dias", type=int, default=DIAS, help=f"Días a simular ({DIAS}).")

    def handle(self, *args, **opciones):
        if usuarios.hay_usuarios():
            motivo = "se pidió reiniciar" if opciones["reiniciar"] else self._motivo_para_recargar()
            if not motivo:
                self._acceso_conocido()
                self.stdout.write("Los datos de demostración ya están cargados.")
                return
            self._borrar_todo(motivo)
        with transaction.atomic():
            Simulacion(dias=opciones["dias"], escribir=self.stdout.write).correr()
        self._acceso_conocido()
        self.stdout.write(self.style.SUCCESS("Datos de demostración listos."))

    def _acceso_conocido(self) -> None:
        """En la demo, el dueño vuelve a PIN 1234 y a la clave de recuperación conocida.

        Así quien pruebe «¿Olvidó su PIN?» no deja la demo inservible para los demás:
        al siguiente arranque todo vuelve a como está publicado.
        """
        if settings.DEMO:
            usuarios.fijar_acceso_demo("jeancarlo", "1234")

    def _motivo_para_recargar(self) -> str:
        if not settings.DEMO or connection.vendor != "postgresql":
            return ""
        if Usuario.objects.filter(usuario="esposa").exists():
            return "los datos son de una versión anterior"
        ultima = Venta.objects.order_by("-fecha").values_list("fecha", flat=True).first()
        if ultima and timezone.now() - ultima > timedelta(days=DIAS_PARA_RECARGAR):
            return f"los datos tienen más de {DIAS_PARA_RECARGAR} días"
        return ""

    def _borrar_todo(self, motivo: str) -> None:
        if connection.vendor != "postgresql":
            raise CommandError(
                "En SQLite las tablas de movimientos no se pueden vaciar: "
                "borra la carpeta de datos y vuelve a correr el comando."
            )
        self.stdout.write(f"Recargando la demo: {motivo}.")
        # TRUNCATE no pasa por los triggers de solo inserción (son por fila).
        call_command("flush", interactive=False, verbosity=0)


class Simulacion:
    def __init__(self, *, dias: int, escribir):
        self.dias = dias
        self.escribir = escribir
        self.azar = random.Random(SEMILLA)
        self.hoy = hoy()
        self.inicio = self.hoy - timedelta(days=dias - 1)
        self.ahora = timezone.now()
        self.vendido: dict[str, dict[date, int]] = {p.nombre: {} for p in PRODUCTOS}
        self.uso_estimado = self._estimar_uso()

    # --- Preparación --------------------------------------------------------

    def _estimar_uso(self) -> dict[str, float]:
        """Cuánto se vende al día de cada producto, para el inventario inicial."""
        azar = random.Random(1)
        muestras = 3_000
        total = {p.nombre: 0 for p in PRODUCTOS}
        for _ in range(muestras):
            for nombre, cantidad in self._canasta(azar)[1]:
                total[nombre] += cantidad
        return {n: t / muestras * VENTAS_POR_DIA * 1.05 for n, t in total.items()}

    def _preparar(self) -> None:
        with _reloj(_momento(self.inicio, 5, 30)):
            self.dueno, _ = usuarios.crear_dueno("Jean Carlo", "jeancarlo", "1234", "1234")
            self.marta = usuarios.crear_colaborador(
                self.dueno,
                "Marta Lucía",
                "marta",
                "5678",
                "5678",
                permisos=POR_DEFECTO | {"ver_fiados"},
            )
            self.andres = usuarios.crear_colaborador(
                self.dueno, "Andrés", "andres", "9012", "9012", permisos={"vender"}
            )
            actualizar_configuracion(self.dueno, {"limite_deuda": DEUDA_MAXIMA})
            self.productos = {}
            for p in PRODUCTOS:
                cada = PROVEEDORES[p.proveedor].cada
                inicial = self._redondear(self.uso_estimado[p.nombre] * (cada + 2), p.paquete)
                producto = inventario.dar_de_alta_producto(
                    self.dueno, nombre=p.nombre, unidad=p.unidad, precio=p.precio
                )
                if inicial:
                    inventario.registrar_movimiento(
                        producto_id=producto.pk,
                        tipo=TipoMovimiento.INICIAL,
                        cantidad=inicial,
                        usuario=self.dueno,
                        origen=f"producto:{producto.pk}",
                    )
                self.productos[p.nombre] = producto
            self.existencia = {p.nombre: self._existencia_bd(p.nombre) for p in PRODUCTOS}
            self.proveedores = {}
            for clave, prov in PROVEEDORES.items():
                self.proveedores[clave] = pedidos.crear_proveedor(
                    self.dueno,
                    prov.nombre,
                    prov.telefono,
                    frecuencia_dias=prov.cada,
                    proxima_visita=self._primera_visita(prov),
                )
            self.clientes = [
                (fiados.crear_cliente(self.dueno, c.nombre, c.telefono), c) for c in CLIENTES
            ]
            for clave in PROVEEDORES:
                self._pedir(clave, self.dueno, self.inicio)

    def _primera_visita(self, prov: Prov) -> date:
        # Se elige el desfase para que la próxima visita quede `proxima_en` días después de hoy.
        ultima = self.hoy + timedelta(days=prov.proxima_en - prov.cada)
        desfase = (ultima - self.inicio).days % prov.cada
        return self.inicio + timedelta(days=desfase or prov.cada)

    def _existencia_bd(self, nombre: str) -> int:
        return Producto.objects.values_list("existencia", flat=True).get(
            pk=self.productos[nombre].pk
        )

    @staticmethod
    def _redondear(cantidad: float, paquete: int) -> int:
        return max(0, math.ceil(cantidad / paquete)) * paquete

    # --- Simulación ---------------------------------------------------------

    def correr(self) -> None:
        self._preparar()
        for i in range(self.dias):
            dia = self.inicio + timedelta(days=i)
            for momento, accion, *datos in sorted(self._agenda(dia), key=lambda e: e[0]):
                if momento > self.ahora:
                    break
                with _reloj(momento):
                    accion(dia, momento, *datos)
        n = Venta.objects.count()
        self.escribir(f"Simulados {self.dias} días: {n} ventas.")

    def _agenda(self, dia: date) -> list:
        eventos = []
        for clave, prov in PROVEEDORES.items():
            if dia >= self._primera_visita(prov) and (
                (dia - self._primera_visita(prov)).days % prov.cada == 0
            ):
                eventos.append(
                    (_momento(dia, prov.hora, self.azar.randint(0, 40)), self._visita, clave)
                )
        factor = FACTOR_DIA[dia.weekday()]
        if dia.day in (15, 16, 30, 31, 1) or _ultimo_del_mes(dia):
            factor *= 1.25  # en quincena la gente compra más
        for _ in range(round(VENTAS_POR_DIA * factor * self.azar.uniform(0.85, 1.15))):
            tipo, lineas = self._canasta(self.azar)
            desde, hasta = CANASTAS[tipo][1]
            hora = self.azar.randint(desde, hasta)
            momento = _momento(dia, hora, self.azar.randint(0, 59))
            eventos.append((momento, self._venta, tipo, lineas))
        eventos.append((_momento(dia, 18, self.azar.randint(0, 50)), self._abonos))
        eventos.append((_momento(dia, 20, 45), self._mermas))
        if dia < self.hoy:
            eventos.append((_momento(dia, 21, 10), self._cierre))
        return eventos

    def _canasta(self, azar: random.Random) -> tuple[str, list[tuple[str, int]]]:
        tipos = list(CANASTAS)
        tipo = azar.choices(tipos, weights=[CANASTAS[t][0] for t in tipos])[0]
        opciones = CANASTAS[tipo][3]
        lineas = [(n, azar.choice(c)) for n, c, prob in opciones if azar.random() < prob]
        if not lineas:
            n, c, _ = max(opciones, key=lambda o: o[2])
            lineas = [(n, azar.choice(c))]
        return tipo, lineas

    def _quien_atiende(self, momento: datetime) -> Usuario:
        if self.azar.random() < 0.3 or momento.weekday() == 6:
            return self.azar.choice([self.dueno, self.marta])
        return self.marta if timezone.localtime(momento).hour < 14 else self.andres

    def _venta(self, dia: date, momento: datetime, tipo: str, lineas: list) -> None:
        vendedor = self._quien_atiende(momento)
        nuevas, total = [], 0
        for nombre, cantidad in lineas:
            if self.existencia[nombre] < cantidad:
                continue  # se acabó: el cliente se lleva lo demás
            p = self.productos[nombre]
            nuevas.append(LineaNueva(p.pk, cantidad, p.precio))
            total += subtotal(p.precio, cantidad, p.unidad)
        if not nuevas:
            return
        cliente = None
        if CANASTAS[tipo][2] and vendedor != self.andres and self.azar.random() < 0.13:
            elegido, _ = self.azar.choices(
                self.clientes, weights=[c.peso for _, c in self.clientes]
            )[0]
            elegido.refresh_from_db(fields=["saldo"])
            if elegido.saldo + total <= DEUDA_MAXIMA:
                cliente = elegido
        venta = ventas.registrar_venta(
            usuario=vendedor,
            lineas=nuevas,
            token=uuid.uuid4(),
            cliente_id=cliente.pk if cliente else None,
        )
        for linea in nuevas:
            nombre = next(n for n, p in self.productos.items() if p.pk == linea.producto_id)
            self.existencia[nombre] -= linea.cantidad
            self.vendido[nombre][dia] = self.vendido[nombre].get(dia, 0) + linea.cantidad
        if vendedor != self.dueno and self.azar.random() < 0.006:
            with _reloj(momento + timedelta(minutes=self.azar.randint(2, 15))):
                ventas.anular_venta(
                    por=self.dueno, venta_id=venta.pk, motivo=self.azar.choice(ANULACIONES)
                )
            for linea in nuevas:
                nombre = next(n for n, p in self.productos.items() if p.pk == linea.producto_id)
                self.existencia[nombre] += linea.cantidad
                self.vendido[nombre][dia] -= linea.cantidad

    def _uso_diario(self, nombre: str, dia: date) -> float:
        transcurridos = (dia - self.inicio).days
        if transcurridos < 5:
            return self.uso_estimado[nombre]
        ventana = min(14, transcurridos)
        desde = dia - timedelta(days=ventana)
        vendido = sum(c for d, c in self.vendido[nombre].items() if desde <= d < dia)
        return vendido / ventana

    def _visita(self, dia: date, momento: datetime, clave: str) -> None:
        recibe = self.marta if timezone.localtime(momento).hour < 14 else self.dueno
        pendientes = Pedido.objects.filter(
            proveedor=self.proveedores[clave], estado=EstadoPedido.PENDIENTE
        ).select_related("producto")
        for pedido in pendientes:
            cantidad = pedido.cantidad
            paquete = next(p.paquete for p in PRODUCTOS if p.nombre == pedido.producto.nombre)
            if self.azar.random() < 0.07 and cantidad > paquete:
                cantidad -= paquete  # al proveedor no le alcanzó: queda el faltante
            pedidos.recibir_pedido(
                recibe,
                pedido_id=pedido.pk,
                cantidad_recibida=cantidad,
                costo_unitario=pedido.costo_unitario,
            )
            self.existencia[pedido.producto.nombre] += cantidad
        self._pedir(clave, recibe, dia)

    def _pedir(self, clave: str, quien: Usuario, dia: date) -> None:
        """Lo que hay que pedirle para la próxima visita, según lo que se ha vendido."""
        cada = PROVEEDORES[clave].cada
        for p in (p for p in PRODUCTOS if p.proveedor == clave):
            uso = self._uso_diario(p.nombre, dia)
            # Debe alcanzar hasta la visita siguiente a la próxima, con un día y medio de margen.
            falta = uso * (2 * cada + 1.5) - self.existencia[p.nombre]
            cantidad = self._redondear(falta, p.paquete)
            if cantidad:
                pedidos.crear_pedido(
                    quien,
                    producto_id=self.productos[p.nombre].pk,
                    proveedor_id=self.proveedores[clave].pk,
                    cantidad=cantidad,
                    costo_unitario=p.costo,
                )

    def _abonos(self, dia: date, momento: datetime) -> None:
        quincena = dia.day == 15 or _ultimo_del_mes(dia)
        for cliente, datos in self.clientes:
            cliente.refresh_from_db(fields=["saldo"])
            if cliente.saldo <= 0:
                continue
            parte = {
                "quincena": 1.0 if quincena else 0,
                "quincena_mitad": 0.5 if quincena else 0,
                "sabado": 0.6 if dia.weekday() == 5 else 0,
                "fin_de_mes": 1.0 if _ultimo_del_mes(dia) else 0,
                "cuando_puede": self.azar.uniform(0.3, 0.5) if self.azar.random() < 0.06 else 0,
            }[datos.paga]
            if not parte:
                continue
            monto = (
                cliente.saldo if parte == 1 else max(cliente.saldo * parte // 1_000 * 1_000, 1_000)
            )
            fiados.registrar_abono(
                self.azar.choice([self.dueno, self.marta]),
                cliente_id=cliente.pk,
                monto=min(int(monto), cliente.saldo),
            )

    def _mermas(self, dia: date, momento: datetime) -> None:
        if self.azar.random() < 0.3:
            nombre = self.azar.choice(list(PERECEDEROS))
            minimo, maximo = PERECEDEROS[nombre]
            paso = 50 if self.productos[nombre].unidad != U else 1
            self._dar_de_baja(
                nombre, self.azar.randint(minimo, maximo) // paso * paso, MotivoAjuste.DANO
            )
        if self.azar.random() < 0.05:
            self._dar_de_baja("Leche entera 1 L (bolsa)", 1, MotivoAjuste.DANO)
        if self.azar.random() < 0.05:
            self._dar_de_baja("Huevo AA", self.azar.randint(1, 3), MotivoAjuste.DANO)
        if dia.day in (14, 28):
            nombre = self.azar.choice(
                ["Atún en aceite 170 g", "Jabón en barra", "Papel higiénico x4"]
            )
            self._dar_de_baja(nombre, 1, MotivoAjuste.CONTEO)

    def _dar_de_baja(self, nombre: str, cantidad: int, motivo: str) -> None:
        if cantidad <= 0 or self.existencia[nombre] < cantidad:
            return
        inventario.corregir_existencia(
            self.dueno,
            producto_id=self.productos[nombre].pk,
            nueva_cantidad=self.existencia[nombre] - cantidad,
            motivo=motivo,
        )
        self.existencia[nombre] -= cantidad

    def _cierre(self, dia: date, momento: datetime) -> None:
        esperado = reportes.calcular_dia(dia).efectivo_esperado
        suerte = self.azar.random()
        nota = ""
        contado = esperado
        if suerte < 0.15:
            falta = self.azar.choice((500, 1_000, 2_000, 3_000))
            contado, nota = esperado - falta, "Posible vuelto mal dado."
        elif suerte < 0.22:
            contado, nota = esperado + self.azar.choice((500, 1_000)), "Sobró; revisar ventas."
        reportes.registrar_cierre(self.dueno, dia=dia, efectivo_contado=contado, nota=nota)
