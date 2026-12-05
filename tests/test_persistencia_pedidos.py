import csv
from pathlib import Path

import pytest

from rutas_app.cliente import Cliente
from rutas_app.excepciones import PersistenciaError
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


@pytest.fixture
def entorno_persistencia(tmp_path):
    """Prepara catálogos y pedidos en archivos CSV temporales."""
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

    # El encabezado se obtiene del gestor para evitar duplicar su contrato.
    with archivo_pedidos.open(
        "w", encoding="utf-8", newline=""
    ) as archivo:
        csv.writer(archivo).writerow(GestorPedidos.CAMPOS_CSV)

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
        "archivo_clientes": archivo_clientes,
        "archivo_rutas": archivo_rutas,
        "archivo_pedidos": archivo_pedidos,
        "reportes": directorio_reportes,
        "directorio": tmp_path,
    }


def crear_pedido(
    entorno_persistencia,
    folio="PED-0100",
    ruta="RUTA-01",
    producto="Producto de prueba",
    cantidad=10,
    fecha="2026-10-25",
):
    """Construye un pedido usando referencias de los gestores temporales."""
    cliente = entorno_persistencia["clientes"].buscar_cliente("CLI-011")
    ruta_objeto = (
        entorno_persistencia["rutas"].buscar_ruta(ruta)
        if ruta
        else None
    )

    return Pedido(
        folio=folio,
        cliente=cliente,
        producto=producto,
        cantidad=cantidad,
        origen="León",
        destino="Irapuato",
        fecha=fecha,
        ruta=ruta_objeto,
    )


def registrar_pedido(entorno_persistencia, **datos):
    """Registra y devuelve un pedido a través de la operación del gestor."""
    pedido = crear_pedido(entorno_persistencia, **datos)
    entorno_persistencia["pedidos"].agregar_pedido(pedido)
    return entorno_persistencia["pedidos"].buscar_pedido(pedido.folio)


def fila_lote(
    folio,
    cliente="CLI-011",
    producto="Producto de lote",
    cantidad="10",
    origen="León",
    destino="Irapuato",
    fecha="2026-10-25",
    situacion="",
    ruta="RUTA-01",
):
    """Crea una fila con las nueve columnas oficiales del lote."""
    return [
        folio, cliente, producto, cantidad, origen, destino,
        fecha, situacion, ruta,
    ]


def escribir_lote(ruta_archivo, filas):
    """Escribe un archivo de importación temporal."""
    with ruta_archivo.open(
        "w", encoding="utf-8", newline=""
    ) as archivo:
        escritor = csv.writer(archivo)
        escritor.writerow(COLUMNAS_LOTE)
        escritor.writerows(filas)


def leer_reporte(ruta_reporte):
    """Lee un reporte de rechazos a partir de su ruta en texto."""
    with open(
        ruta_reporte, "r", encoding="utf-8", newline=""
    ) as archivo:
        lector = csv.DictReader(archivo)
        return lector.fieldnames, list(lector)


# C-19: un cambio de estado debe sobrevivir a la recarga del sistema.
def test_c19_estado_actualizado_se_conserva_al_recargar(
    entorno_persistencia,
):
    registrar_pedido(entorno_persistencia, ruta="RUTA-01")
    gestor = entorno_persistencia["pedidos"]

    gestor.cambiar_estado("PED-0100", "en_transito")

    recargado = GestorPedidos(
        entorno_persistencia["clientes"],
        entorno_persistencia["rutas"],
        entorno_persistencia["archivo_pedidos"],
    )

    pedido_recargado = recargado.buscar_pedido("PED-0100")

    assert pedido_recargado is not None
    assert pedido_recargado.situacion == "en_transito"
    assert pedido_recargado.cliente is (
        entorno_persistencia["clientes"].buscar_cliente("CLI-011")
    )
    assert pedido_recargado.ruta is (
        entorno_persistencia["rutas"].buscar_ruta("RUTA-01")
    )


# C-20: un error durante la transición restaura el estado y las relaciones.
def test_c20_fallo_de_guardado_revierte_transicion(
    entorno_persistencia,
    monkeypatch,
):
    pedido = registrar_pedido(entorno_persistencia, ruta="RUTA-01")
    gestor = entorno_persistencia["pedidos"]
    archivo = entorno_persistencia["archivo_pedidos"]

    estado_anterior = pedido.situacion
    cliente_anterior = pedido.cliente
    ruta_anterior = pedido.ruta
    bytes_anteriores = archivo.read_bytes()

    def simular_fallo():
        """Simula un fallo de escritura sin alterar el archivo."""
        raise PersistenciaError("Fallo de escritura simulado.")

    monkeypatch.setattr(gestor, "guardar", simular_fallo)

    with pytest.raises(PersistenciaError):
        gestor.cambiar_estado("PED-0100", "en_transito")

    assert pedido.situacion == estado_anterior
    assert pedido.cliente is cliente_anterior
    assert pedido.ruta is ruta_anterior
    assert archivo.read_bytes() == bytes_anteriores


# C-21: los campos y las referencias se conservan después de guardar y cargar.
def test_c21_pedido_conserva_datos_y_relaciones_al_recargar(
    entorno_persistencia,
):
    pedido = registrar_pedido(
        entorno_persistencia,
        folio="PED-0100",
        producto="Café, azúcar + cacao!",
        cantidad=40,
        fecha="2026-10-24",
        ruta="RUTA-01",
    )

    recargado = GestorPedidos(
        entorno_persistencia["clientes"],
        entorno_persistencia["rutas"],
        entorno_persistencia["archivo_pedidos"],
    )
    recuperado = recargado.buscar_pedido("PED-0100")

    assert recuperado is not None
    assert recuperado.folio == "PED-0100"
    assert recuperado.producto == "Café, azúcar + cacao!"
    assert recuperado.cantidad == 40
    assert recuperado.origen == "León"
    assert recuperado.destino == "Irapuato"
    assert recuperado.fecha == "2026-10-24"
    assert recuperado.situacion == "pendiente"
    assert recuperado.cliente is (
        entorno_persistencia["clientes"].buscar_cliente("CLI-011")
    )
    assert recuperado.ruta is (
        entorno_persistencia["rutas"].buscar_ruta("RUTA-01")
    )


# C-22: un error al reemplazar el archivo no debe dejar una escritura parcial.
def test_c22_fallo_al_reemplazar_csv_conserva_archivo_y_lista(
    entorno_persistencia,
    monkeypatch,
):
    registrar_pedido(
        entorno_persistencia,
        folio="PED-0100",
    )

    gestor = entorno_persistencia["pedidos"]
    archivo = entorno_persistencia["archivo_pedidos"]
    bytes_anteriores = archivo.read_bytes()
    folios_anteriores = [
        pedido.folio for pedido in gestor.pedidos
    ]

    nuevo = crear_pedido(
        entorno_persistencia,
        folio="PED-0101",
        ruta="RUTA-01",
    )

    import rutas_app.gestor_pedidos as modulo_gestor

    reemplazo_original = modulo_gestor.os.replace

    def fallar_al_reemplazar(origen, destino):
        """Falla solo al publicar el CSV principal."""
        if Path(destino) == archivo:
            raise OSError("Fallo de reemplazo simulado.")
        return reemplazo_original(origen, destino)

    monkeypatch.setattr(
        modulo_gestor.os,
        "replace",
        fallar_al_reemplazar,
    )

    with pytest.raises(PersistenciaError):
        gestor.agregar_pedido(nuevo)

    assert archivo.read_bytes() == bytes_anteriores
    assert [pedido.folio for pedido in gestor.pedidos] == folios_anteriores
    assert gestor.buscar_pedido("PED-0101") is None
    assert list(entorno_persistencia["directorio"].rglob("*.tmp")) == []


# C-23: importar pedidos no debe cambiar los archivos de clientes y rutas.
def test_c23_cargar_lote_no_modifica_catalogos(
    entorno_persistencia,
):
    archivo_lote = entorno_persistencia["directorio"] / "lote_c23.csv"
    escribir_lote(
        archivo_lote,
        [fila_lote("PED-0100")],
    )

    clientes_antes = entorno_persistencia["archivo_clientes"].read_bytes()
    rutas_antes = entorno_persistencia["archivo_rutas"].read_bytes()

    resumen = cargar_lote(
        archivo_lote,
        entorno_persistencia["pedidos"],
        CIUDADES,
        "LOTE-C23",
        entorno_persistencia["reportes"],
    )

    assert resumen["aceptadas"] == 1
    assert resumen["rechazadas"] == 0
    assert (
        entorno_persistencia["archivo_clientes"].read_bytes()
        == clientes_antes
    )
    assert (
        entorno_persistencia["archivo_rutas"].read_bytes()
        == rutas_antes
    )


# C-24: la reimportación debe rechazar duplicados sin cambiar el principal.
def test_c24_reimportar_lote_no_duplica_pedidos(
    entorno_persistencia,
):
    archivo_lote = entorno_persistencia["directorio"] / "lote_c24.csv"
    escribir_lote(
        archivo_lote,
        [
            fila_lote("PED-0100"),
            fila_lote("PED-0101", producto="Producto B"),
        ],
    )

    gestor = entorno_persistencia["pedidos"]

    primer_resumen = cargar_lote(
        archivo_lote,
        gestor,
        CIUDADES,
        "LOTE-C24-PRIMERO",
        entorno_persistencia["reportes"],
    )

    assert primer_resumen["aceptadas"] == 2
    assert primer_resumen["rechazadas"] == 0

    bytes_primera_carga = entorno_persistencia[
        "archivo_pedidos"
    ].read_bytes()

    segundo_resumen = cargar_lote(
        archivo_lote,
        gestor,
        CIUDADES,
        "LOTE-C24-SEGUNDO",
        entorno_persistencia["reportes"],
    )

    assert segundo_resumen["leidas"] == 2
    assert segundo_resumen["aceptadas"] == 0
    assert segundo_resumen["rechazadas"] == 2
    assert len(gestor.pedidos) == 2

    assert (
        entorno_persistencia["archivo_pedidos"].read_bytes()
        == bytes_primera_carga
    )
    assert primer_resumen["reporte"] != segundo_resumen["reporte"]

    columnas, rechazos = leer_reporte(segundo_resumen["reporte"])

    assert columnas == [
        "id_lote", "linea", "folio",
        "campo", "valor_original", "motivo",
    ]
    assert len(rechazos) == 2
    assert {fila["campo"] for fila in rechazos} == {"folio"}

    recargado = GestorPedidos(
        entorno_persistencia["clientes"],
        entorno_persistencia["rutas"],
        entorno_persistencia["archivo_pedidos"],
    )
    assert len(recargado.pedidos) == 2
    assert recargado.buscar_pedido("PED-0100") is not None
    assert recargado.buscar_pedido("PED-0101") is not None
