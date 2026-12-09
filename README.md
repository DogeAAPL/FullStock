<div align="center">

<img src="static/img/logo.svg" alt="Logo de FullStock" width="96" height="96">

# FullStock

**Inventario, ventas, pedidos y fiados para tiendas de barrio.**<br>
Sin cuadernos, sin hardware extra y pensado para quien nunca ha usado un programa de gestión.

[![Pruebas](https://github.com/DogeAAPL/FullStock/actions/workflows/ci.yml/badge.svg)](https://github.com/DogeAAPL/FullStock/actions/workflows/ci.yml)
![Python 3.13](https://img.shields.io/badge/Python-3.13-D62828?logo=python&logoColor=white)
![Django 6.1](https://img.shields.io/badge/Django-6.1-8F1D1D?logo=django&logoColor=white)
![HTMX 2](https://img.shields.io/badge/HTMX-2-F07167)
![SQLite y PostgreSQL](https://img.shields.io/badge/Base_de_datos-SQLite_%7C_PostgreSQL-1F2125)

**[Ver la demostración en línea →](https://fullstock-hi71.onrender.com)**

</div>

<p align="center">
  <img src="docs/capturas/vender.png" alt="Pantalla para registrar una venta" width="900">
</p>

---

## Contenido

- [El problema](#el-problema)
- [Qué hace](#qué-hace)
- [Capturas](#capturas)
- [Probar la demostración](#probar-la-demostración)
- [Cómo está hecho](#cómo-está-hecho)
- [Empezar a desarrollar](#empezar-a-desarrollar)
- [Pruebas y calidad](#pruebas-y-calidad)
- [Despliegue](#despliegue)
- [Estructura del proyecto](#estructura-del-proyecto)
- [Estado](#estado)

## El problema

Una tienda de barrio con más de 10 años de operación, tres personas atendiendo y unos 200 clientes al día lleva todo en cuadernos. Eso causa tres problemas:

- **No se sabe qué hay** ni cuánto se pierde por vencimiento o daño.
- **Se olvida a quién se le fió** y cuánto debe.
- **Los tres piden a los proveedores** sin saber qué pidieron los otros, y llega mercancía de más.

FullStock reemplaza los cuadernos con una página web sencilla que corre en el computador que la tienda ya tiene.

## Qué hace

| | Módulo | Lo que resuelve |
|:-:|---|---|
| 🛒 | **Vender** | Registro rápido con búsqueda y atajos a los productos más vendidos. Acepta kilos y libras con coma decimal y ventas fiadas. Las ventas se anulan o corrigen sin perder el historial, y quien cierra caja puede consultar las de cualquier día. |
| 📦 | **Inventario** | Existencias según lo registrado, correcciones con motivo (conteo, daño, pérdida), aviso de productos duplicados y carga masiva desde Excel o CSV con una guía de cómo preparar el archivo. |
| 🚚 | **Pedidos** | Avisa si alguien ya pidió el producto. Al recibir suma al inventario y calcula el gasto; si llega menos, registra el faltante. Un pedido se recibe una sola vez. Historial con gasto y faltantes. |
| 🏪 | **Proveedores** | Cada cuántos días viene cada uno y su próxima visita, que se mueve sola al recibir. **Al pedirle algo le llega un correo** con todo lo pendiente; antes de la visita se le recuerda si hay pedidos que no ha recibido. Vista previa del correo e historial de envíos. |
| 💵 | **Fiados** | Lista de cobros por deuda, nombre o tiempo sin movimiento, historial por cliente, abonos y límite de deuda configurable. |
| 🧮 | **Cierre del día** | Contado, fiado, abonos, gastos y pérdidas. Compara el efectivo esperado con el contado en caja. |
| 📊 | **Estadísticas** | Ventas por día, productos que más venden y ventas por persona en 7, 30 o 90 días. |
| 👥 | **Usuarios y permisos** | Cada persona entra con su PIN. El dueño activa o desactiva cada función por colaborador y todo queda registrado a nombre de quien lo hizo. |
| ⚙️ | **Configuración** | Inactividad, bloqueo por intentos fallidos, ventas sin existencia, límite de deuda y el envío de pedidos por correo (al pedir y cuántos días antes de la visita), con el estado del servicio de correo. |
| 🔎 | **Filtros** | En inventario, pedidos, historial y ventas: se actualizan al escribir, resaltan el filtro en uso y muestran etiquetas que se quitan con una ×. |
| 🌙 | **Modo oscuro** | Cada usuario elige claro, oscuro o igual que el computador. Funciona en pantallas pequeñas: el menú se reduce a íconos. Los avisos aparecen flotando y se cierran solos. |

## Capturas

<table>
  <tr>
    <td width="50%"><img src="docs/capturas/entrada.png" alt="Inicio de sesión"><br><sub><b>Inicio de sesión</b> con usuarios de demostración</sub></td>
    <td width="50%"><img src="docs/capturas/inventario.png" alt="Inventario con filtros"><br><sub><b>Inventario</b> filtrado: con pedido pendiente, menos inventario primero</sub></td>
  </tr>
  <tr>
    <td><img src="docs/capturas/nuevo_pedido.png" alt="Nuevo pedido"><br><sub><b>Nuevo pedido</b>: avisa si el producto ya fue pedido</sub></td>
    <td><img src="docs/capturas/pedidos.png" alt="Pedidos pendientes"><br><sub><b>Pedidos pendientes</b> de un proveedor, con su costo estimado</sub></td>
  </tr>
  <tr>
    <td><img src="docs/capturas/proveedores.png" alt="Proveedores"><br><sub><b>Proveedores</b>: cada cuántos días vienen y su próxima visita</sub></td>
    <td><img src="docs/capturas/correo_proveedor.png" alt="Correo al proveedor"><br><sub><b>Correo al proveedor</b> con la lista de lo pendiente</sub></td>
  </tr>
  <tr>
    <td><img src="docs/capturas/fiados.png" alt="Fiados"><br><sub><b>Fiados</b>: lista de cobros y total por cobrar</sub></td>
    <td><img src="docs/capturas/cierre.png" alt="Cierre del día"><br><sub><b>Cierre del día</b> con efectivo esperado</sub></td>
  </tr>
  <tr>
    <td><img src="docs/capturas/estadisticas.png" alt="Estadísticas"><br><sub><b>Estadísticas</b> por periodo</sub></td>
    <td><img src="docs/capturas/cargar_excel.png" alt="Ayuda para cargar desde Excel"><br><sub><b>Carga desde Excel</b> con la guía del formato</sub></td>
  </tr>
  <tr>
    <td><img src="docs/capturas/usuarios.png" alt="Nuevo usuario con permisos"><br><sub><b>Permisos</b> por colaborador</sub></td>
    <td><img src="docs/capturas/oscuro.png" alt="Modo oscuro"><br><sub><b>Modo oscuro</b></sub></td>
  </tr>
</table>

## Probar la demostración

👉 **https://fullstock-hi71.onrender.com**

| Usuario | PIN | Rol |
|---|---|---|
| `jeancarlo` | `1234` | Dueño: tiene acceso a todo |
| `marta` | `5678` | Colaboradora: vende, hace pedidos, fía y recibe abonos |
| `andres` | `9012` | Colaborador que solo puede vender |

Clave de recuperación del dueño en la demo: `DEMO-2026-FULL-STCK`. Sirve para probar «¿Olvidó su PIN?» y ver la pantalla de la clave nueva, la misma que aparece al crear el dueño por primera vez. Cada vez que la demo arranca, el dueño vuelve a PIN `1234` y a esta clave. Fuera de la demo la clave es al azar, se muestra una sola vez y se guarda cifrada.

**Qué datos trae.** La demo simula 45 días de una tienda de barrio con las mismas reglas de la aplicación, así que todo cuadra entre sí:

- 35 productos con precios de Colombia, de pan y huevos a granos, gaseosas y aseo.
- 7 proveedores, cada uno con su frecuencia (la panadería todos los días, las verduras cada 3, el mayorista cada 15). Lo que se les pide sale de lo que se vendió, y a veces llega menos.
- Unas 1.200 ventas repartidas según la hora y el día: más en fin de semana y en quincena.
- 8 clientes de fiado, cada uno con su forma de pagar, y uno cerca del límite de deuda.
- Mermas de perecederos, algunas ventas anuladas y el cierre de caja de cada noche.

Los proveedores de la demo no tienen correo, para que no le lleguen correos a nadie. Para probar el envío, ponle tu correo a uno y registra un pedido.

> [!NOTE]
> La demostración usa el plan gratuito de Render. Si nadie la abre en 15 minutos se duerme, y la primera carga tarda cerca de un minuto. Cualquiera puede modificar los datos; si al arrancar tienen más de 7 días, se vuelven a generar al día de hoy.

## Cómo está hecho

**Stack:** Python 3.13 · Django 6.1 · HTMX 2 · SQLite (tienda) o PostgreSQL (servidor) · Waitress o Gunicorn · WhiteNoise · openpyxl.

Es una página web clásica: el servidor genera el HTML y HTMX actualiza solo la parte que cambia, sin una aplicación JavaScript aparte. Todo se sirve desde el propio servidor (sin CDN), así que funciona sin internet cuando corre en el computador de la tienda.

### Reglas del diseño

1. **Las existencias y las deudas son la suma de movimientos.** Las tablas de movimientos y la bitácora son de solo inserción: un *trigger* en la base de datos rechaza `UPDATE` y `DELETE`. Un error se corrige con un movimiento nuevo y la historia nunca se pierde.
2. **Toda escritura pasa por una capa de servicios.** Las vistas solo leen el formulario y llaman al servicio. Ninguna app escribe en las tablas de otra.
3. **Sin decimales flotantes.** El dinero se guarda en pesos enteros y las cantidades en unidades o gramos (la libra cuenta como 500 g). Los números se leen en formato colombiano: `1.500` es mil quinientos y `1,5` es uno y medio.
4. **Los permisos se revisan en el servidor.** Hay un catálogo único de permisos y una prueba que recorre todas las pantallas y falla si alguna no exige el suyo.
5. **Una venta no se edita.** Se anula, y «corregir» la anula y crea una nueva enlazada. Así el inventario y los cierres de días anteriores siempre cuadran.

Las decisiones y sus razones están en [`docs/decisiones/`](docs/decisiones).

## Empezar a desarrollar

Requisitos: Python 3.13 y [uv](https://docs.astral.sh/uv/), que instala las versiones exactas de [`uv.lock`](uv.lock).

```bash
git clone https://github.com/DogeAAPL/FullStock.git fullstock
cd fullstock
uv sync                       # entorno y dependencias exactas
uv run pre-commit install     # revisa el estilo antes de cada commit
```

<details>
<summary><b>Linux o macOS</b></summary>

```bash
export FULLSTOCK_DEBUG=1
uv run python manage.py migrate
uv run python manage.py cargar_demo   # opcional: datos de ejemplo
uv run python manage.py runserver
```
</details>

<details>
<summary><b>Windows (PowerShell)</b></summary>

```powershell
$env:FULLSTOCK_DEBUG = "1"
uv run python manage.py migrate
uv run python manage.py cargar_demo   # opcional: datos de ejemplo
uv run python manage.py runserver
```
</details>

Abre http://127.0.0.1:8000. Sin datos de ejemplo, la primera vez pide crear el usuario del dueño y entrega una clave de recuperación para guardar en papel.

### Variables de entorno

| Variable | Para qué | Por defecto |
|---|---|---|
| `FULLSTOCK_DEBUG` | `1` solo para desarrollar | `0` |
| `FULLSTOCK_DATA_DIR` | Carpeta de la base SQLite, la clave secreta y los registros | `./datos` |
| `DATABASE_URL` | Usar PostgreSQL en vez de SQLite | — |
| `FULLSTOCK_DEMO` | `1` muestra los usuarios de prueba en la entrada | `0` |
| `FULLSTOCK_TIENDA_NOMBRE` | Nombre del negocio, bajo el logo | vacío |
| `FULLSTOCK_SECRET_KEY` | Clave secreta; si falta, se genera una por instalación | generada |
| `FULLSTOCK_ALLOWED_HOSTS` | Hosts permitidos, separados por coma | `127.0.0.1,localhost` |
| `FULLSTOCK_CORREO_PROVEEDOR` | Servicio de correo: `brevo` o `resend` | — |
| `FULLSTOCK_CORREO_API_KEY` | Clave de API de ese servicio | — |
| `FULLSTOCK_CORREO_REMITENTE` | Remitente, p. ej. `Tienda <pedidos@midominio.com>` | — |

### Correo a proveedores

El correo sale por la API HTTPS del servicio (Brevo o Resend), no por SMTP, así que funciona también en planes de hosting que bloquean SMTP. Sin estas variables la app funciona igual: los pedidos quedan **en cola** y salen cuando se configure el servicio.

Los envíos automáticos se revisan al iniciar sesión (como mucho una vez por hora). En el computador de la tienda también se puede programar en el Programador de tareas de Windows:

```bash
uv run python manage.py enviar_correos
```

Al registrar un pedido, el proveedor recibe de inmediato la lista completa de lo pendiente (se puede apagar en Configuración). El aviso antes de la visita solo sale si hay pedidos que todavía no se le han enviado. Un correo que falla se reintenta hasta 5 veces.

> [!IMPORTANT]
> Para enviar a cualquier proveedor hace falta un **dominio propio** verificado en el servicio. Sin dominio, Resend solo envía al correo con el que se creó la cuenta (remitente `onboarding@resend.dev`), que alcanza para probar. Brevo no acepta remitentes de Gmail ni de otros correos gratuitos.

## Pruebas y calidad

```bash
uv run pytest                              # 295 pruebas
uv run ruff check . && uv run ruff format --check .
uv run python manage.py verificar_saldos   # existencias contra movimientos
```

La [integración continua](.github/workflows/ci.yml) corre todas las pruebas en **Windows**, **Linux**, **PostgreSQL** y un **navegador Chromium real** en cada cambio. Las pruebas cubren:

- Cada regla del negocio: ventas, anulaciones, pedidos, abonos, cierre, permisos, bloqueo por PIN y carga desde Excel.
- Una prueba de invariantes que hace 60 operaciones al azar y verifica que inventario y deudas sigan cuadrando.
- La matriz de permisos de todas las pantallas.
- Que las pantallas principales no hagan consultas de más a la base de datos.
- El correo a proveedores: envío al pedir, cola, reintentos, que el recordatorio no repita lo ya enviado y que una falla de red no impida entrar ni guardar.
- Los filtros de cada lista y sus etiquetas, y que los avisos de éxito se cierren solos y los de error no.
- Que el aviso de cierre por inactividad se vea en la pantalla de entrada y que todas las pantallas usen la misma plantilla de avisos.
- Que los datos de demostración cuadren: inventario, deudas dentro del límite, pedidos y cierres.
- Que ninguna pantalla muestre texto de más en el título de la pestaña ni código de plantilla.
- Que «Cerrar sesión» esté en todas las pantallas y se pueda pulsar en cualquier tamaño de pantalla.

## Despliegue

**Versión web de demostración.** [`render.yaml`](render.yaml) describe el servicio web y la base PostgreSQL en Render (plan gratuito). Al arrancar, el servicio aplica migraciones y corre `cargar_demo`: si la base está vacía carga la demo, y si los datos tienen más de 7 días o son de una versión anterior, los vuelve a generar. Para hacerlo a mano: `cargar_demo --reiniciar` (solo PostgreSQL). Las variables del correo se llenan en el panel de Render; no van en el repositorio.

**Versión de la tienda.** Corre en el computador del mostrador (Windows 10 u 11) y solo escucha en `127.0.0.1`:

```bash
uv run python manage.py collectstatic --noinput
uv run python manage.py servir    # migra y sirve en http://127.0.0.1:8000
```

## Estructura del proyecto

```text
apps/
├── nucleo/       dinero, cantidades, fechas, permisos, bitácora, configuración, filtros
├── usuarios/     PIN, bloqueo, clave de recuperación, permisos, apariencia
├── catalogo/     productos
├── inventario/   movimientos, existencias, correcciones, carga desde Excel
├── ventas/       vender, ventas por día, anular, corregir y datos de demostración
├── fiados/       clientes, deudas, abonos, lista de cobros
├── pedidos/      proveedores, pedidos, recepción, cancelación y correo a proveedores
└── reportes/     cierre del día y estadísticas
config/           configuración de Django
templates/        HTML de cada pantalla
static/           estilos, HTMX, JavaScript propio y logo
docs/             decisiones y capturas
```

## Estado

- [x] Usuarios, PIN, permisos por colaborador y configuración del dueño
- [x] Vender, inventario, pedidos, proveedores y fiados
- [x] Cierre del día y estadísticas
- [x] Carga desde Excel y modo oscuro
- [x] Pedidos por correo a proveedores
- [x] Filtros en las listas
- [x] Versión web de demostración
- [ ] Instalador para Windows (versión de la tienda)

---

<div align="center">
<sub>Proyecto del curso <b>Introducción a la gestión de proyectos de software</b><br>
Tecnología en Desarrollo de Software · Universidad del Valle, Sede Palmira</sub>
</div>
