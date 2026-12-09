# 0004. Correo a proveedores por API y con cola

## Contexto

La tienda quiere que cada proveedor reciba por correo lo que se le va a pedir,
sin tener que llamarlo. La demostración corre en el plan gratuito de Render,
que bloquea los puertos de SMTP, y la versión de la tienda puede quedarse sin
internet en cualquier momento.

## Decisión

- El correo sale por la API HTTPS del servicio (Brevo o Resend) con
  `django-anymail`; se cambia de servicio solo con variables de entorno.
- Cada correo se guarda primero en una cola (`EnvioResumen`) y después se
  intenta enviar. Si falla, se reintenta hasta 5 veces.
- El correo lleva siempre la lista completa de lo pendiente con ese proveedor,
  no solo el último pedido: el último correo que recibe está al día.
- Se envía al registrar un pedido (se puede apagar en Configuración) y como
  recordatorio N días antes de la visita, solo si hay pedidos que el proveedor
  todavía no ha recibido por correo.
- Como no hay tareas programadas gratuitas en Render, la revisión corre al
  iniciar sesión (como mucho una vez por hora) y con el comando
  `enviar_correos`, que en la tienda se programa en Windows.

## Consecuencias

- Guardar un pedido nunca depende de que el correo salga.
- Sin servicio configurado la app funciona igual y los correos esperan en cola.
- Para enviar a cualquier proveedor hace falta un dominio propio verificado en
  el servicio; sin dominio, Resend solo envía al correo de la cuenta y Brevo no
  acepta remitentes de Gmail u otros correos gratuitos.
