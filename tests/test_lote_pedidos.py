import csv

import pytest

from rutas_app.cliente import Cliente
from rutas_app.excepciones import ArchivoLoteInvalidoError
from rutas_app.gestor_clientes import GestorClientes
from rutas_app.gestor_pedidos import GestorPedidos
from rutas_app.gestor_rutas import GestorRutas
from rutas_app.lote_pedidos import COLUMNAS_LOTE, cargar_lote
from rutas_app.pedido import Pedido


COLUMNAS_CLIENTES = ["clave", "nombre", "ciudad", "telefono"]
COLUMNAS_RUTAS = [
    "clave", "origen", "destino",
    "distancia", "tiempo", "transportista",
]
CIUDADES = ["León", "Irapuato", "Celaya", "Querétaro"]


def fila_lote(
    folio="PED-0100",
    cliente="CLI-011",
    producto="Producto de prueba",
    cantidad="10",
    origen="León",
    destino="Irapuato",
    fecha="2026-10-25",
    situacion="",
    ruta="",
):
    """Devuelve los nueve campos de una fila de importación."""
    return [
        folio, cliente, producto, cantidad, origen,
        destino, fecha, situacion, ruta,
    ]


def escribir_lote(ruta, filas, encabezado=None):
    """Escribe un lote CSV temporal con el encabezado indicado."""
    with ruta.open("w", encoding="utf-8", newline="") as archivo:
        escritor = csv.writer(archivo)
        escritor.writerow(encabezado or COLUMNAS_LOTE)
        escritor.writerows(filas)


@pytest.fixture
def entorno_lote(tmp_path):
    """Prepara gestores y CSV aislados para cada prueba de lotes."""
    archivo_clientes = tmp_path / "clientes.csv"
    archivo_rutas = tmp_path / "rutas.csv"
    archivo_pedidos = tmp_path / "pedidos.csv"
    directorio_reportes = tmp_path / "reportes"

    with archivo_clientes.open(
        "w", encoding="utf-8", newline=""
    ) as archivo:
        escritor = csv.writer(archivo)
        escritor.writerow(COLUMNAS_CLIENTES)
        escritor.writerow([
            "CLI-011", "Cliente de prueba", "León", "0000000000"
        ])

    with archivo_rutas.open(
        "w", encoding="utf-8", newline=""
    ) as archivo:
        escritor = csv.writer(archivo)
        escritor.writerow(COLUMNAS_RUTAS)
        escritor.writerow([
            "RUTA-01", "León", "Irapuato",
            100.0, 120, "Transportista de prueba",
        ])
        escritor.writerow([
            "RUTA-02", "León", "Celaya",
            120.0, 150, "Transportista de prueba",
        ])

    with archivo_pedidos.open(
        "w", encoding="utf-8", newline=""
    ) as archivo:
        csv.writer(archivo).writerow(COLUMNAS_LOTE)

    gestor_clientes = GestorClientes(archivo_clientes)
    gestor_rutas = GestorRutas(archivo_rutas)
    gestor_pedidos = GestorPedidos(
        gestor_clientes,
        gestor_rutas,
        archivo_pedidos,
    )

    return {
        "clientes": gestor_clientes,
        "rutas": gestor_rutas,
        "pedidos": gestor_pedidos,
        "archivo_pedidos": archivo_pedidos,
        "reportes": directorio_reportes,
        "directorio": tmp_path,
    }


def cargar(entorno, archivo, id_lote):
    """Carga un lote usando exclusivamente las rutas temporales."""
    return cargar_lote(
        archivo,
        entorno["pedidos"],
        CIUDADES,
        id_lote,
        entorno["reportes"],
    )


def leer_reporte(ruta_reporte):
    """Lee el reporte temporal conservando los valores CSV."""
    with open(
        ruta_reporte, "r", encoding="utf-8", newline=""
    ) as archivo:
        lector = csv.DictReader(archivo)
        filas = list(lector)
        columnas = lector.fieldnames

    return columnas, filas


def registrar_pedido_existente(entorno):
    """Registra un pedido original para comprobar que no se sobrescriba."""
    cliente = entorno["clientes"].buscar_cliente("CLI-011")
    ruta = entorno["rutas"].buscar_ruta("RUTA-01")

    pedido = Pedido(
        "PED-0001",
        cliente,
        "Producto original",
        25,
        "León",
        "Irapuato",
        "2026-10-20",
        ruta,
    )
    entorno["pedidos"].agregar_pedido(pedido)
    return pedido


# C-13: una fila inválida no detiene las filas válidas del lote.
def test_c13_lote_mixto_acepta_validas_y_rechaza_invalidas(
    entorno_lote,
):
    archivo = entorno_lote["directorio"] / "lote_mixto.csv"
    escribir_lote(
        archivo,
        [
            fila_lote("PED-0100", producto="Producto A"),
            fila_lote("PED-0101", cantidad="abc"),
            fila_lote("PED-0102", producto="Producto C"),
        ],
    )

    resumen = cargar(entorno_lote, archivo, "LOTE-C13")

    assert resumen["leidas"] == 3
    assert resumen["aceptadas"] == 2
    assert resumen["rechazadas"] == 1
    assert {
        pedido.folio for pedido in entorno_lote["pedidos"].pedidos
    } == {"PED-0100", "PED-0102"}

    _, rechazos = leer_reporte(resumen["reporte"])
    assert len(rechazos) == 1
    assert rechazos[0]["folio"] == "PED-0101"
    assert rechazos[0]["campo"] == "cantidad"


# C-14: un folio existente no se sobrescribe.
def test_c14_duplicado_existente_no_sobrescribe_pedido(
    entorno_lote,
):
    original = registrar_pedido_existente(entorno_lote)
    archivo = entorno_lote["directorio"] / "lote_duplicado.csv"

    escribir_lote(
        archivo,
        [
            fila_lote(
                "PED-0001",
                producto="Producto alterado",
                cantidad="999",
            ),
            fila_lote(
                "PED-0100",
                producto="Producto nuevo",
            ),
        ],
    )

    resumen = cargar(entorno_lote, archivo, "LOTE-C14")

    assert resumen["leidas"] == 2
    assert resumen["aceptadas"] == 1
    assert resumen["rechazadas"] == 1
    assert original.producto == "Producto original"
    assert original.cantidad == 25

    recargado = GestorPedidos(
        entorno_lote["clientes"],
        entorno_lote["rutas"],
        entorno_lote["archivo_pedidos"],
    )
    pedido_original = recargado.buscar_pedido("PED-0001")

    assert pedido_original.producto == "Producto original"
    assert pedido_original.cantidad == 25
    assert recargado.buscar_pedido("PED-0100").producto == "Producto nuevo"

    _, rechazos = leer_reporte(resumen["reporte"])
    assert len(rechazos) == 1
    assert rechazos[0]["campo"] == "folio"


# C-15: detecta duplicados y permite corregir un folio rechazado.
def test_c15_duplicados_en_lote_y_folio_corregido(
    entorno_lote,
):
    archivo = entorno_lote["directorio"] / "lote_duplicados.csv"

    escribir_lote(
        archivo,
        [
            fila_lote("PED-0100", producto="Primera alta"),
            fila_lote(" ped-0100 ", producto="Duplicado"),
            fila_lote("PED-0102", cantidad="abc"),
            fila_lote("PED-0102", cantidad="0040"),
        ],
    )

    resumen = cargar(entorno_lote, archivo, "LOTE-C15")

    assert resumen["leidas"] == 4
    assert resumen["aceptadas"] == 2
    assert resumen["rechazadas"] == 2

    gestor = entorno_lote["pedidos"]
    assert gestor.buscar_pedido("PED-0100").producto == "Primera alta"
    assert gestor.buscar_pedido("PED-0102").cantidad == 40

    _, rechazos = leer_reporte(resumen["reporte"])
    assert len(rechazos) == 2
    assert {
        (rechazo["folio"].strip().upper(), rechazo["campo"])
        for rechazo in rechazos
    } == {
        ("PED-0100", "folio"),
        ("PED-0102", "cantidad"),
    }


# C-16: los errores estructurales abortan el lote completo.
@pytest.mark.parametrize(
    "tipo_error",
    [
        "encabezado_faltante",
        "encabezado_extra",
        "encabezado_repetido",
        "encabezado_reordenado",
        "ancho_incorrecto",
        "comillas_abiertas",
        "codificacion_invalida",
    ],
)
def test_c16_error_estructural_aborta_sin_altas_parciales(
    entorno_lote,
    tipo_error,
):
    archivo = entorno_lote["directorio"] / f"{tipo_error}.csv"
    encabezado = COLUMNAS_LOTE
    fila_valida = fila_lote("PED-0100")

    if tipo_error == "encabezado_faltante":
        escribir_lote(
            archivo, [fila_valida], encabezado=encabezado[:-1]
        )

    elif tipo_error == "encabezado_extra":
        escribir_lote(
            archivo,
            [fila_valida],
            encabezado=encabezado + ["columna_extra"],
        )

    elif tipo_error == "encabezado_repetido":
        encabezado_repetido = list(encabezado)
        encabezado_repetido[-1] = "folio"
        escribir_lote(
            archivo, [fila_valida], encabezado=encabezado_repetido
        )

    elif tipo_error == "encabezado_reordenado":
        encabezado_reordenado = list(encabezado)
        encabezado_reordenado[0], encabezado_reordenado[1] = (
            encabezado_reordenado[1],
            encabezado_reordenado[0],
        )
        escribir_lote(
            archivo, [fila_valida], encabezado=encabezado_reordenado
        )

    elif tipo_error == "ancho_incorrecto":
        escribir_lote(
            archivo,
            [
                fila_valida,
                fila_lote("PED-0101")[:-1],
            ],
        )

    elif tipo_error == "comillas_abiertas":
        escribir_lote(archivo, [fila_valida])
        with archivo.open("a", encoding="utf-8", newline="") as flujo:
            flujo.write(
                '"PED-0101,CLI-011,Producto sin cierre,10,'
                'León,Irapuato,2026-10-25,,\n'
            )

    elif tipo_error == "codificacion_invalida":
        escribir_lote(archivo, [fila_valida])
        archivo.write_bytes(archivo.read_bytes() + b"\xff\n")

    bytes_antes = entorno_lote["archivo_pedidos"].read_bytes()
    id_lote = f"LOTE-C16-{tipo_error}"

    with pytest.raises(ArchivoLoteInvalidoError):
        cargar(entorno_lote, archivo, id_lote)

    assert entorno_lote["pedidos"].pedidos == []
    assert entorno_lote["archivo_pedidos"].read_bytes() == bytes_antes
    assert not (
        entorno_lote["reportes"] / f"rechazos_{id_lote}.csv"
    ).exists()


# C-17: reporta todos los campos erróneos y la línea física de inicio.
def test_c17_reporte_detalla_errores_y_linea_fisica(
    entorno_lote,
):
    archivo = entorno_lote["directorio"] / "lote_reporte.csv"

    with archivo.open("w", encoding="utf-8", newline="") as flujo:
        escritor = csv.writer(flujo)
        escritor.writerow(COLUMNAS_LOTE)
        escritor.writerow(fila_lote("PED-0100"))
        escritor.writerow([])  # Línea física vacía que debe ignorarse.
        escritor.writerow(
            fila_lote(
                "PED-0101",
                cliente="CLI-999",
                producto="Producto,\nespecial",
                cantidad="abc",
            )
        )
        escritor.writerow(fila_lote("PED-0102"))

    resumen = cargar(entorno_lote, archivo, "LOTE-C17")

    assert resumen["leidas"] == 3
    assert resumen["aceptadas"] == 2
    assert resumen["rechazadas"] == 1

    columnas, rechazos = leer_reporte(resumen["reporte"])

    assert columnas == [
        "id_lote", "linea", "folio",
        "campo", "valor_original", "motivo",
    ]
    assert len(rechazos) == 2
    assert {fila["campo"] for fila in rechazos} == {
        "cliente", "cantidad"
    }
    assert {fila["linea"] for fila in rechazos} == {"4"}
    assert {fila["folio"] for fila in rechazos} == {"PED-0101"}

    valores = {
        fila["campo"]: fila["valor_original"]
        for fila in rechazos
    }
    assert valores == {
        "cliente": "CLI-999",
        "cantidad": "abc",
    }
    assert all(fila["motivo"] for fila in rechazos)


# C-18: un lote sin altas no debe reescribir el CSV principal.
def test_c18_lote_solo_con_encabezado_no_modifica_principal(
    entorno_lote,
):
    archivo = entorno_lote["directorio"] / "lote_vacio.csv"
    escribir_lote(archivo, [])

    bytes_antes = entorno_lote["archivo_pedidos"].read_bytes()
    resumen = cargar(entorno_lote, archivo, "LOTE-C18-VACIO")

    assert resumen["leidas"] == 0
    assert resumen["aceptadas"] == 0
    assert resumen["rechazadas"] == 0
    assert entorno_lote["pedidos"].pedidos == []
    assert entorno_lote["archivo_pedidos"].read_bytes() == bytes_antes

    columnas, rechazos = leer_reporte(resumen["reporte"])
    assert columnas == [
        "id_lote", "linea", "folio",
        "campo", "valor_original", "motivo",
    ]
    assert rechazos == []


def test_c18_lote_sin_filas_validas_no_modifica_principal(
    entorno_lote,
):
    archivo = entorno_lote["directorio"] / "lote_todo_invalido.csv"
    escribir_lote(
        archivo,
        [
            fila_lote("PED-0100", cantidad="abc"),
            fila_lote("PED-0101", cantidad="0"),
        ],
    )

    bytes_antes = entorno_lote["archivo_pedidos"].read_bytes()
    resumen = cargar(entorno_lote, archivo, "LOTE-C18-INVALIDO")

    assert resumen["leidas"] == 2
    assert resumen["aceptadas"] == 0
    assert resumen["rechazadas"] == 2
    assert entorno_lote["pedidos"].pedidos == []
    assert entorno_lote["archivo_pedidos"].read_bytes() == bytes_antes

    _, rechazos = leer_reporte(resumen["reporte"])
    assert len(rechazos) == 2
    assert {fila["campo"] for fila in rechazos} == {"cantidad"}
