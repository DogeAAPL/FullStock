"""Etiquetas de los filtros activos de una lista, cada una con su enlace para quitarla."""

from collections.abc import Callable, Mapping
from urllib.parse import urlencode

# Para cada parámetro: (nombre que se muestra, cómo convertir el valor en texto).
# El conversor puede ser un diccionario {valor: texto} o una función; si devuelve
# None, ese filtro no se muestra (p. ej. un valor que no existe).
Definicion = tuple[str, Mapping[str, str] | Callable[[str], str | None] | None]


def filtros_activos(request, definiciones: dict[str, Definicion]) -> list[dict]:
    datos = {k: v.strip() for k, v in request.GET.items() if k != "pagina" and v.strip()}
    activos = []
    for clave, (etiqueta, convertir) in definiciones.items():
        valor = datos.get(clave)
        if not valor:
            continue
        if convertir is None:
            texto = valor
        elif isinstance(convertir, Mapping):
            texto = convertir.get(valor)
        else:
            texto = convertir(valor)
        if not texto:
            continue
        resto = {k: v for k, v in datos.items() if k != clave}
        activos.append(
            {
                "etiqueta": etiqueta,
                "valor": texto,
                "quitar": f"{request.path}?{urlencode(resto)}" if resto else request.path,
            }
        )
    return activos


def nombre_de(modelo, campo: str = "nombre") -> Callable[[str], str | None]:
    """Conversor para filtros por id: muestra el nombre del objeto."""

    def convertir(valor: str) -> str | None:
        if not valor.isdigit():
            return None
        return modelo.objects.filter(pk=int(valor)).values_list(campo, flat=True).first()

    return convertir


def citado(valor: str) -> str:
    return f"«{valor}»"
