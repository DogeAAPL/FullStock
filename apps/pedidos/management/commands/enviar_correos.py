"""Programa y envía los pedidos por correo a los proveedores.

    python manage.py enviar_correos

La app también lo hace sola al iniciar sesión. Este comando sirve para
programarlo en el computador de la tienda (Programador de tareas de Windows).
"""

from django.core.management.base import BaseCommand

from apps.pedidos import correo


class Command(BaseCommand):
    help = "Envía a los proveedores el resumen de sus pedidos antes de su visita."

    def handle(self, *args, **options):
        resultado = correo.revisar(forzar=True)
        if resultado.get("error"):
            self.stderr.write("Falló la revisión de correos; revisa el registro.")
            return
        self.stdout.write(
            self.style.SUCCESS(
                f"Programados: {resultado['programados']} · enviados: {resultado['enviados']}"
            )
        )
