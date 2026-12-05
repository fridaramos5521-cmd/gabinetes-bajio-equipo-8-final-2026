import csv

import pytest

from rutas_app.cliente import Cliente
from rutas_app.pedido import Pedido
from rutas_app.ruta import Ruta
from rutas_app.gestor_clientes import GestorClientes
from rutas_app.gestor_rutas import GestorRutas
from rutas_app.gestor_pedidos import GestorPedidos
from rutas_app.excepciones import (
    EstadoInvalidoError,
    ReferenciaInvalidaError,
    TransicionInvalidaError,
)


COLUMNAS_CLIENTES = ["clave", "nombre", "ciudad", "telefono"]
COLUMNAS_RUTAS = [
    "clave", "origen", "destino",
    "distancia", "tiempo", "transportista",
]
COLUMNAS_PEDIDOS = [
    "folio", "cliente", "producto", "cantidad", "origen",
    "destino", "fecha", "situacion", "ruta",
]


def crear_cliente():
    """Construye un cliente temporal para las pruebas unitarias."""
    return Cliente(
        "CLI-011",
        "Cliente de prueba",
        "León",
        "0000000000",
    )


def crear_ruta(
    clave="RUTA-01",
    origen="León",
    destino="Irapuato",
):
    """Construye una ruta temporal para las pruebas unitarias."""
    return Ruta(
        clave,
        origen,
        destino,
        100.0,
        120,
        "Transportista de prueba",
    )


def crear_pedido(folio="PED-0100", ruta=None):
    """Construye un pedido nuevo sin modificar archivos."""
    return Pedido(
        folio=folio,
        cliente=crear_cliente(),
        producto="Producto de prueba",
        cantidad=10,
        origen="León",
        destino="Irapuato",
        fecha="2026-10-25",
        ruta=ruta,
    )


def instantanea_pedido(pedido):
    """Captura los atributos del pedido para verificar que no cambien."""
    return (
        pedido.folio,
        pedido.cliente,
        pedido.producto,
        pedido.cantidad,
        pedido.origen,
        pedido.destino,
        pedido.fecha,
        pedido.situacion,
        pedido.ruta,
    )


def instantanea_sin_estado(pedido):
    """Captura los datos que deben conservarse al cancelar un pedido."""
    return (
        pedido.folio,
        pedido.cliente,
        pedido.producto,
        pedido.cantidad,
        pedido.origen,
        pedido.destino,
        pedido.fecha,
        pedido.ruta,
    )


@pytest.fixture
def entorno(tmp_path):
    """Prepara gestores aislados con CSV temporales para cada prueba."""
    archivo_clientes = tmp_path / "clientes.csv"
    archivo_rutas = tmp_path / "rutas.csv"
    archivo_pedidos = tmp_path / "pedidos.csv"

    with archivo_clientes.open(
        "w", encoding="utf-8", newline=""
    ) as archivo:
        escritor = csv.writer(archivo)
        escritor.writerow(COLUMNAS_CLIENTES)
        escritor.writerow([
            "CLI-011",
            "Cliente de prueba",
            "León",
            "0000000000",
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
        csv.writer(archivo).writerow(COLUMNAS_PEDIDOS)

    gestor_clientes = GestorClientes(archivo_clientes)
    gestor_rutas = GestorRutas(archivo_rutas)
    gestor_pedidos = GestorPedidos(
        gestor_clientes,
        gestor_rutas,
        archivo_pedidos,
    )

    return {
        "gestor_clientes": gestor_clientes,
        "gestor_rutas": gestor_rutas,
        "gestor_pedidos": gestor_pedidos,
        "archivo_pedidos": archivo_pedidos,
    }


def registrar_pedido(entorno, folio="PED-0100", ruta=None):
    """Registra un pedido en el gestor de prueba y lo devuelve."""
    if isinstance(ruta, str):
        ruta = entorno["gestor_rutas"].buscar_ruta(ruta)

    pedido = Pedido(
        folio=folio,
        cliente=crear_cliente(),
        producto="Producto de prueba",
        cantidad=10,
        origen="León",
        destino="Irapuato",
        fecha="2026-10-25",
        ruta=ruta,
    )

    entorno["gestor_pedidos"].agregar_pedido(pedido)
    return entorno["gestor_pedidos"].buscar_pedido(folio)


# C-01: un pedido nuevo empieza pendiente y sin ruta.
def test_c01_pedido_nuevo_inicia_pendiente_y_sin_ruta():
    pedido = crear_pedido()

    assert pedido.situacion == "pendiente"
    assert pedido.ruta is None


# C-02: el modelo permite las transiciones válidas.
def test_c02_pedido_permite_transiciones_validas():
    pedido = crear_pedido(ruta=crear_ruta())

    pedido.cambiar_estado("en_transito")
    assert pedido.situacion == "en_transito"

    pedido.cambiar_estado("entregado")
    assert pedido.situacion == "entregado"

    pedido_cancelado = crear_pedido("PED-0101")
    pedido_cancelado.cambiar_estado("cancelado")
    assert pedido_cancelado.situacion == "cancelado"


def test_c02_gestor_permite_transiciones_validas(entorno):
    gestor = entorno["gestor_pedidos"]

    pedido_entrega = registrar_pedido(
        entorno,
        folio="PED-0100",
        ruta="RUTA-01",
    )

    gestor.cambiar_estado("PED-0100", "en_transito")
    assert pedido_entrega.situacion == "en_transito"

    gestor.cambiar_estado("PED-0100", "entregado")
    assert pedido_entrega.situacion == "entregado"

    pedido_cancelacion = registrar_pedido(
        entorno,
        folio="PED-0101",
    )

    gestor.cancelar_pedido("PED-0101")
    assert pedido_cancelacion.situacion == "cancelado"


# C-03: una transición prohibida no cambia ningún atributo.
@pytest.mark.parametrize(
    ("estado_inicial", "nuevo_estado"),
    [
        ("pendiente", "entregado"),
        ("pendiente", "pendiente"),
        ("en_transito", "pendiente"),
    ],
)
def test_c03_transiciones_invalidas_conservan_atributos(
    estado_inicial,
    nuevo_estado,
):
    pedido = crear_pedido(ruta=crear_ruta())

    if estado_inicial == "en_transito":
        pedido.cambiar_estado("en_transito")

    antes = instantanea_pedido(pedido)

    with pytest.raises(TransicionInvalidaError):
        pedido.cambiar_estado(nuevo_estado)

    assert instantanea_pedido(pedido) == antes


def test_c03_estado_desconocido_es_rechazado():
    pedido = crear_pedido()
    antes = instantanea_pedido(pedido)

    with pytest.raises(EstadoInvalidoError):
        pedido.cambiar_estado("estado_desconocido")

    assert instantanea_pedido(pedido) == antes


def test_c03_no_se_inicia_transito_sin_ruta():
    pedido = crear_pedido()
    antes = instantanea_pedido(pedido)

    with pytest.raises(ReferenciaInvalidaError):
        pedido.cambiar_estado("en_transito")

    assert instantanea_pedido(pedido) == antes


def test_c03_gestor_no_guarda_una_transicion_invalida(entorno):
    pedido = registrar_pedido(entorno, ruta="RUTA-01")
    antes = instantanea_pedido(pedido)
    bytes_antes = entorno["archivo_pedidos"].read_bytes()

    with pytest.raises(TransicionInvalidaError):
        entorno["gestor_pedidos"].cambiar_estado(
            "PED-0100",
            "entregado",
        )

    assert instantanea_pedido(pedido) == antes
    assert entorno["archivo_pedidos"].read_bytes() == bytes_antes


def test_c03_gestor_no_inicia_transito_sin_ruta(entorno):
    pedido = registrar_pedido(entorno)
    antes = instantanea_pedido(pedido)
    bytes_antes = entorno["archivo_pedidos"].read_bytes()

    with pytest.raises(ReferenciaInvalidaError):
        entorno["gestor_pedidos"].cambiar_estado(
            "PED-0100",
            "en_transito",
        )

    assert instantanea_pedido(pedido) == antes
    assert entorno["archivo_pedidos"].read_bytes() == bytes_antes


# C-04: entregado y cancelado son estados finales.
@pytest.mark.parametrize("estado_final", ["entregado", "cancelado"])
def test_c04_estados_finales_no_permiten_transiciones(estado_final):
    pedido = crear_pedido(ruta=crear_ruta())

    if estado_final == "entregado":
        pedido.cambiar_estado("en_transito")
        pedido.cambiar_estado("entregado")
    else:
        pedido.cambiar_estado("cancelado")

    for destino in Pedido.ESTADOS_VALIDOS:
        antes = instantanea_pedido(pedido)

        with pytest.raises(TransicionInvalidaError):
            pedido.cambiar_estado(destino)

        assert instantanea_pedido(pedido) == antes


# C-05: asignación de rutas y validación del trayecto.
def test_c05_asignar_ruta_compatible_conserva_pendiente(entorno):
    pedido = registrar_pedido(entorno)

    entorno["gestor_pedidos"].asignar_ruta(
        "PED-0100",
        "RUTA-01",
    )

    assert pedido.ruta is not None
    assert pedido.ruta.clave == "RUTA-01"
    assert pedido.situacion == "pendiente"


def test_c05_ruta_incompatible_se_rechaza_sin_cambios(entorno):
    pedido = registrar_pedido(entorno)
    antes = instantanea_pedido(pedido)
    bytes_antes = entorno["archivo_pedidos"].read_bytes()

    with pytest.raises(ReferenciaInvalidaError):
        entorno["gestor_pedidos"].asignar_ruta(
            "PED-0100",
            "RUTA-02",
        )

    assert instantanea_pedido(pedido) == antes
    assert entorno["archivo_pedidos"].read_bytes() == bytes_antes


def test_c05_ruta_inexistente_se_rechaza_con_excepcion_propia(entorno):
    pedido = registrar_pedido(entorno)
    antes = instantanea_pedido(pedido)
    bytes_antes = entorno["archivo_pedidos"].read_bytes()

    with pytest.raises(ReferenciaInvalidaError):
        entorno["gestor_pedidos"].asignar_ruta(
            "PED-0100",
            "RUTA-99",
        )

    assert instantanea_pedido(pedido) == antes
    assert entorno["archivo_pedidos"].read_bytes() == bytes_antes


def test_c05_no_se_asigna_ruta_a_pedido_en_transito(entorno):
    gestor = entorno["gestor_pedidos"]
    pedido = registrar_pedido(entorno, ruta="RUTA-01")
    gestor.cambiar_estado("PED-0100", "en_transito")

    antes = instantanea_pedido(pedido)
    bytes_antes = entorno["archivo_pedidos"].read_bytes()

    with pytest.raises(TransicionInvalidaError):
        gestor.asignar_ruta("PED-0100", "RUTA-01")

    assert instantanea_pedido(pedido) == antes
    assert entorno["archivo_pedidos"].read_bytes() == bytes_antes


# C-06: solo se puede cancelar un pedido pendiente.
@pytest.mark.parametrize("ruta", [None, "RUTA-01"])
def test_c06_se_puede_cancelar_pedido_pendiente(entorno, ruta):
    pedido = registrar_pedido(entorno, ruta=ruta)
    datos_antes = instantanea_sin_estado(pedido)

    entorno["gestor_pedidos"].cancelar_pedido("PED-0100")

    assert pedido.situacion == "cancelado"
    assert instantanea_sin_estado(pedido) == datos_antes


@pytest.mark.parametrize(
    "estado_inicial",
    ["en_transito", "entregado", "cancelado"],
)
def test_c06_no_se_puede_cancelar_pedido_no_pendiente(
    entorno,
    estado_inicial,
):
    gestor = entorno["gestor_pedidos"]
    pedido = registrar_pedido(entorno, ruta="RUTA-01")

    if estado_inicial == "en_transito":
        gestor.cambiar_estado("PED-0100", "en_transito")
    elif estado_inicial == "entregado":
        gestor.cambiar_estado("PED-0100", "en_transito")
        gestor.cambiar_estado("PED-0100", "entregado")
    else:
        gestor.cancelar_pedido("PED-0100")

    antes = instantanea_pedido(pedido)
    bytes_antes = entorno["archivo_pedidos"].read_bytes()

    with pytest.raises(TransicionInvalidaError):
        gestor.cancelar_pedido("PED-0100")

    assert instantanea_pedido(pedido) == antes
    assert entorno["archivo_pedidos"].read_bytes() == bytes_antes
