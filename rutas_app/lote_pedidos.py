"""Lee, valida e importa lotes de pedidos y genera reportes de rechazo."""


import csv
import os
import re
import tempfile
from collections.abc import Iterable
from pathlib import Path

from .excepciones import (
    ArchivoLoteInvalidoError,
    FilaInvalidaError,
    PersistenciaError,
)
from .gestor_pedidos import GestorPedidos
from .limpieza_pedidos import (
    limpiar_fila_con_errores,
    validar_relaciones,
)
from .pedido import Pedido


COLUMNAS_LOTE: list[str] = [
    "folio",
    "cliente",
    "producto",
    "cantidad",
    "origen",
    "destino",
    "fecha",
    "situacion",
    "ruta",
]


def leer_lote(
    ruta_archivo: str | Path,
) -> list[tuple[int, dict[str, str]]]:
    """Lee un archivo CSV y devuelve sus filas junto con la línea física
        inicial.

    Args:
        ruta_archivo (str | Path): Ruta del archivo CSV que se desea leer.

    Returns:
        list[tuple[int, dict[str, str]]]: Filas leídas; cada elemento contiene
            el número de línea y el diccionario de columnas del pedido.

    Raises:
        ArchivoLoteInvalidoError: Si el archivo está vacío, el encabezado
            es incorrecto, la estructura no coincide, la codificación no es
            UTF-8 o el contenido CSV está mal formado.
    """

    ruta = Path(ruta_archivo)
    filas = []
    lector = None

    try:
        with ruta.open(
            "r",
            encoding="utf-8-sig",
            newline="",
        ) as archivo:
            lector = csv.reader(archivo, strict=True)

            try:
                encabezado = next(lector)
            except StopIteration as error:
                raise ArchivoLoteInvalidoError(
                    "El archivo está vacío y no contiene encabezado."
                ) from error

            if encabezado != COLUMNAS_LOTE:
                raise ArchivoLoteInvalidoError(
                    "Encabezado inválido en la línea 1. Las nueve "
                    "columnas deben aparecer exactamente en el "
                    "orden acordado. "
                    f"Encabezado recibido: {encabezado!r}."
                )

            ultima_linea = lector.line_num

            for registro in lector:
                # La línea inicial permite reportar errores después,
                # incluso cuando un producto contiene saltos de línea.
                linea_inicio = ultima_linea + 1
                ultima_linea = lector.line_num

                # Ignorar una línea física completamente vacía.
                if registro == []:
                    continue

                if len(registro) != len(COLUMNAS_LOTE):
                    raise ArchivoLoteInvalidoError(
                        f"CSV mal formado en la línea inicial "
                        f"{linea_inicio}: se esperaban "
                        f"{len(COLUMNAS_LOTE)} campos y se encontraron "
                        f"{len(registro)}."
                    )

                fila = dict(zip(COLUMNAS_LOTE, registro, strict=True))
                filas.append((linea_inicio, fila))

    except UnicodeDecodeError as error:
        raise ArchivoLoteInvalidoError(
            "La codificación del archivo no es compatible con UTF-8."
        ) from error
    except csv.Error as error:
        numero_linea = lector.line_num if lector is not None else 1
        raise ArchivoLoteInvalidoError(
            f"CSV mal formado cerca de la línea "
            f"{numero_linea}: {error}"
        ) from error
    except OSError as error:
        raise ArchivoLoteInvalidoError(
            f"No fue posible leer el archivo '{ruta}': {error}"
        ) from error

    return filas


def preparar_lote(
    filas: list[tuple[int, dict[str, str]]],
    gestor_pedidos: GestorPedidos,
    ciudades_catalogo: Iterable[str],
) -> tuple[list[Pedido], list[dict[str, object]], dict[str, int]]:
    """Valida las filas y prepara los pedidos aceptados y sus rechazos.

    Args:
        filas (list[tuple[int, dict[str, str]]]): Filas y líneas obtenidas
            mediante leer_lote().
        gestor_pedidos (GestorPedidos): Gestor que proporciona los catálogos
            y pedidos existentes.
        ciudades_catalogo (Iterable[str]): Ciudades permitidas para los
        pedidos.

    Returns:
        tuple[list[Pedido], list[dict[str, object]], dict[str, int]]: Pedidos
            aceptados, registros de rechazo y resumen de cantidades.

    Raises:
        ValueError: Si no se proporciona un catálogo de ciudades válido.
    """

    ciudades = [
        str(ciudad).strip()
        for ciudad in ciudades_catalogo
        if ciudad is not None and str(ciudad).strip()
    ]

    if not ciudades:
        raise ValueError(
            "No se puede procesar el lote sin un catálogo de ciudades."
        )

    pedidos_aceptados: list[Pedido] = []
    rechazos: list[dict[str, object]] = []

    # Los pedidos existentes nunca deben sobrescribirse.
    folios_existentes = {
        pedido.folio.strip().upper()
        for pedido in gestor_pedidos.pedidos
    }

    # Solo los pedidos aceptados reservan un nuevo folio del lote.
    folios_aceptados: set[str] = set()

    for linea, fila_original in filas:
        fila_limpia, errores = limpiar_fila_con_errores(
            fila_original,
            ciudades,
            gestor_pedidos.gestor_clientes,
            gestor_pedidos.gestor_rutas,
        )

        folio = fila_limpia.get("folio", "")
        error_folio = any(
            error.campo == "folio"
            for error in errores
        )

        # Comprueba duplicados sin reservar folios de filas inválidas.
        if not error_folio and folio:
            if folio in folios_existentes or folio in folios_aceptados:
                errores.append(
                    FilaInvalidaError(
                        "folio",
                        fila_original.get("folio", ""),
                        f"El folio {folio} ya existe en el sistema "
                        "o fue aceptado anteriormente en este lote.",
                    )
                )

        if errores:
            campos_reportados: set[str] = set()

            # El reporte tendrá un registro por campo incorrecto.
            for error in errores:
                if error.campo in campos_reportados:
                    continue

                campos_reportados.add(error.campo)

                folio_reporte = (
                    folio
                    if not error_folio
                    else fila_original.get("folio", "")
                )

                rechazos.append(
                    {
                        "linea": linea,
                        "folio": folio_reporte,
                        "campo": error.campo,
                        "valor_original": error.valor_original,
                        "motivo": error.motivo,
                    }
                )

            continue

        # Recupera las referencias reales antes de construir el pedido.
        try:
            cliente, ruta = validar_relaciones(
                fila_limpia,
                gestor_pedidos.gestor_clientes,
                gestor_pedidos.gestor_rutas,
            )
        except FilaInvalidaError as error:
            # La relación inválida se reporta sin detener otras filas.
            rechazos.append(
                {
                    "linea": linea,
                    "folio": folio,
                    "campo": error.campo,
                    "valor_original": error.valor_original,
                    "motivo": error.motivo,
                }
            )
            continue

        pedido = Pedido(
            folio=str(fila_limpia["folio"]),
            cliente=cliente,
            producto=str(fila_limpia["producto"]),
            cantidad=int(fila_limpia["cantidad"]),
            origen=str(fila_limpia["origen"]),
            destino=str(fila_limpia["destino"]),
            fecha=str(fila_limpia["fecha"]),
            ruta=ruta,
        )

        # La situación inicial del pedido queda como pendiente.
        pedidos_aceptados.append(pedido)
        folios_aceptados.add(pedido.folio)

    resumen = {
        "leidas": len(filas),
        "aceptadas": len(pedidos_aceptados),
        "rechazadas": len(filas) - len(pedidos_aceptados),
    }

    return pedidos_aceptados, rechazos, resumen


def guardar_reporte_rechazos(
    rechazos: list[dict[str, object]],
    id_lote: str,
    directorio_reportes: str | Path,
) -> Path:
    """Guarda los rechazos en un CSV mediante escritura temporal.

    Args:
        rechazos (list[dict[str, object]]): Errores detectados durante la
        carga.
        id_lote (str): Identificador utilizado para nombrar el reporte.
        directorio_reportes (str | Path): Carpeta donde se guardará el reporte.

    Returns:
        Path: Ubicación del reporte generado.

    Raises:
        ValueError: Si el identificador del lote contiene caracteres no
        permitidos.
        FileExistsError: Si ya existe un reporte con el mismo identificador.
        PersistenciaError: Si ocurre un error al escribir o sustituir el
        reporte.
    """

    if not re.fullmatch(r"[A-Za-z0-9_-]+", id_lote):
        raise ValueError(
            "El identificador del lote contiene caracteres no permitidos."
        )

    directorio = Path(directorio_reportes)
    destino = directorio / f"rechazos_{id_lote}.csv"

    if destino.exists():
        raise FileExistsError(
            f"Ya existe un reporte para el lote '{id_lote}'."
        )

    temporal = None

    try:
        directorio.mkdir(parents=True, exist_ok=True)

        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=directorio,
            prefix=f".rechazos_{id_lote}_",
            suffix=".tmp",
            delete=False,
        ) as archivo:
            temporal = Path(archivo.name)

            escritor = csv.DictWriter(
                archivo,
                fieldnames=[
                    "id_lote",
                    "linea",
                    "folio",
                    "campo",
                    "valor_original",
                    "motivo",
                ],
            )
            escritor.writeheader()

            for rechazo in rechazos:
                escritor.writerow({
                    "id_lote": id_lote,
                    **rechazo,
                })

            archivo.flush()
            os.fsync(archivo.fileno())

        os.replace(temporal, destino)
        temporal = None

        return destino

    except OSError as error:
        raise PersistenciaError(
            f"No fue posible guardar el reporte de rechazos: {error}"
        ) from error

    finally:
        if temporal is not None and temporal.exists():
            try:
                temporal.unlink()
            except OSError:
                pass


def cargar_lote(
    ruta_archivo: str | Path,
    gestor_pedidos: GestorPedidos,
    ciudades_catalogo: Iterable[str],
    id_lote: str,
    directorio_reportes: str | Path | None = None,
) -> dict[str, object]:
    """Coordina la lectura, validación e importación de un lote de pedidos.

    Args:
        ruta_archivo (str | Path): Ubicación del CSV que se va a importar.
        gestor_pedidos (GestorPedidos): Gestor que recibirá los pedidos
        válidos.
        ciudades_catalogo (Iterable[str]): Ciudades permitidas por el sistema.
        id_lote (str): Identificador único para el reporte de rechazos.
        directorio_reportes (str | Path | None): Carpeta para el reporte. Si
            es None, se utiliza la carpeta reportes del proyecto.

    Returns:
        dict[str, object]: Identificador del lote, cantidades leídas,
            aceptadas y rechazadas, y ubicación del reporte.

    Raises:
        ArchivoLoteInvalidoError: Si el archivo no tiene estructura válida.
        ValueError: Si el catálogo de ciudades o el identificador del lote
            no cumplen las reglas.
        PersistenciaError: Si no se puede guardar el reporte o los pedidos.
    """

    if directorio_reportes is None:
        directorio_reportes = (
            Path(__file__).resolve().parent.parent / "reportes"
        )

    # 1. Leer y validar la estructura completa antes de modificar datos.
    filas = leer_lote(ruta_archivo)

    # 2. Preparar las altas válidas y todos los rechazos detectados.
    pedidos_aceptados, rechazos, resumen = preparar_lote(
        filas,
        gestor_pedidos,
        ciudades_catalogo,
    )

    # 3. Guardar el reporte antes de modificar el archivo principal.
    ruta_reporte = guardar_reporte_rechazos(
        rechazos,
        id_lote,
        directorio_reportes,
    )

    # Un lote sin altas no debe reescribir el CSV principal.
    if not pedidos_aceptados:
        return {
            "id_lote": id_lote,
            **resumen,
            "reporte": str(ruta_reporte),
        }

    try:
        # El gestor valida las altas y realiza un único guardado.
        gestor_pedidos.agregar_pedidos(pedidos_aceptados)

    except Exception:
        # El gestor revierte la lista si falla el guardado.
        # Retirar el reporte evita dejar una ejecución incompleta.
        try:
            ruta_reporte.unlink(missing_ok=True)
        except OSError as error_reporte:
            raise PersistenciaError(
                "La carga falló y no fue posible retirar "
                "el reporte generado."
            ) from error_reporte

        # Conservar el tipo de error original.
        raise

    return {
        "id_lote": id_lote,
        **resumen,
        "reporte": str(ruta_reporte),
    }
