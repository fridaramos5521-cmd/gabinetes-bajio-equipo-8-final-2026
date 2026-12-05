import csv

import pytest

from rutas_app.excepciones import FilaInvalidaError
from rutas_app.gestor_clientes import GestorClientes
from rutas_app.gestor_rutas import GestorRutas
from rutas_app.limpieza_pedidos import (
    limpiar_fila,
    validar_cantidad,
    validar_ciudad,
    validar_datos,
    validar_folio,
    validar_producto,
    validar_relaciones,
    validar_situacion,
)


CIUDADES = ["León", "Irapuato", "Celaya", "Querétaro"]

COLUMNAS_CLIENTES = ["clave", "nombre", "ciudad", "telefono"]

COLUMNAS_RUTAS = [
    "clave",
    "origen",
    "destino",
    "distancia",
    "tiempo",
    "transportista",
]


def crear_fila_datos(**cambios):
    """Construye una fila válida y permite sustituir campos."""
    fila = {
        "folio": "PED-0100",
        "cliente": "CLI-011",
        "producto": "Producto de prueba",
        "cantidad": "10",
        "origen": "León",
        "destino": "Irapuato",
        "fecha": "2026-10-25",
        "situacion": "pendiente",
        "ruta": "",
    }
    fila.update(cambios)
    return fila


@pytest.fixture
def catalogos(tmp_path):
    """Prepara gestores aislados con clientes y rutas temporales."""
    archivo_clientes = tmp_path / "clientes.csv"
    archivo_rutas = tmp_path / "rutas.csv"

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
            "RUTA-01",
            "León",
            "Irapuato",
            100.0,
            120,
            "Transportista de prueba",
        ])
        escritor.writerow([
            "RUTA-02",
            "León",
            "Celaya",
            120.0,
            150,
            "Transportista de prueba",
        ])

    return {
        "clientes": GestorClientes(archivo_clientes),
        "rutas": GestorRutas(archivo_rutas),
    }


# C-08: solo se aceptan cantidades enteras mayores que cero.
@pytest.mark.parametrize(
    "valor",
    ["", None, "abc", 0, "0", -5, "-5", 2.5, "2.5", "+3"],
)
def test_c08_rechaza_cantidades_invalidas(valor):
    with pytest.raises(FilaInvalidaError) as resultado:
        validar_cantidad(valor)

    assert resultado.value.campo == "cantidad"
    assert resultado.value.valor_original == valor
    assert resultado.value.motivo


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [(1, 1), ("1", 1), ("0040", 40)],
)
def test_c08_acepta_cantidades_enteras_positivas(valor, esperado):
    assert validar_cantidad(valor) == esperado


# C-09: el folio se normaliza y debe cumplir el formato PED-0001.
@pytest.mark.parametrize(
    "valor",
    ["", None, "PED-X", "PED-123", "PED-010", "PEDD-0100", "PED-01A0"],
)
def test_c09_rechaza_folios_invalidos(valor):
    with pytest.raises(FilaInvalidaError) as resultado:
        validar_folio(valor)

    assert resultado.value.campo == "folio"
    assert resultado.value.valor_original == valor
    assert resultado.value.motivo


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [
        (" ped-0100 ", "PED-0100"),
        ("PED-10000", "PED-10000"),
    ],
)
def test_c09_normaliza_folios_validos(valor, esperado):
    assert validar_folio(valor) == esperado


# C-11: se comprueban referencias de cliente y ruta.
def test_c11_acepta_cliente_y_ruta_compatibles(catalogos):
    fila = crear_fila_datos(ruta=" ruta-01 ")

    cliente, ruta = validar_relaciones(
        fila,
        catalogos["clientes"],
        catalogos["rutas"],
    )

    assert cliente.clave == "CLI-011"
    assert ruta.clave == "RUTA-01"


def test_c11_acepta_ruta_vacia_como_opcional(catalogos):
    fila = crear_fila_datos(ruta="")

    cliente, ruta = validar_relaciones(
        fila,
        catalogos["clientes"],
        catalogos["rutas"],
    )

    assert cliente.clave == "CLI-011"
    assert ruta is None


@pytest.mark.parametrize(
    ("campo", "cambios"),
    [
        ("cliente", {"cliente": ""}),
        ("cliente", {"cliente": "CLI-999"}),
        ("ruta", {"ruta": "RUTA-99"}),
        ("ruta", {"ruta": "RUTA-02"}),
    ],
)
def test_c11_rechaza_referencias_invalidas(
    catalogos,
    campo,
    cambios,
):
    fila = crear_fila_datos(**cambios)

    with pytest.raises(FilaInvalidaError) as resultado:
        validar_relaciones(
            fila,
            catalogos["clientes"],
            catalogos["rutas"],
        )

    assert resultado.value.campo == campo
    assert resultado.value.motivo


# C-12: una nueva alta debe comenzar en pendiente.
@pytest.mark.parametrize(
    "valor",
    [None, "", "   ", " PENDIENTE "],
)
def test_c12_normaliza_situacion_pendiente(valor):
    assert validar_situacion(valor) == "pendiente"


@pytest.mark.parametrize(
    "valor",
    ["terminada", "en_transito", "entregado", "cancelado"],
)
def test_c12_rechaza_situaciones_no_permitidas(valor):
    with pytest.raises(FilaInvalidaError) as resultado:
        validar_situacion(valor)

    assert resultado.value.campo == "situacion"
    assert resultado.value.valor_original == valor


# C-07: limpieza, preservación de información e idempotencia.
def test_c07_limpia_la_fila_sin_modificar_la_entrada():
    fila = crear_fila_datos(
        folio=" ped-0100 ",
        cliente=" cli-011 ",
        producto="  Café,  molido   +  azúcar! ",
        cantidad="00500",
        origen="  LEÓN  ",
        destino=" Irapuato ",
        fecha=" 2026-10-25 ",
        situacion=" PENDIENTE ",
        ruta=" ruta-01 ",
    )
    original = fila.copy()

    limpia = limpiar_fila(fila, CIUDADES)

    assert limpia["folio"] == "PED-0100"
    assert limpia["cliente"] == "CLI-011"
    assert limpia["producto"] == "Café, molido + azúcar!"
    assert limpia["cantidad"] == 500
    assert limpia["origen"] == "León"
    assert limpia["destino"] == "Irapuato"
    assert limpia["fecha"] == "2026-10-25"
    assert limpia["situacion"] == "pendiente"
    assert limpia["ruta"] == "RUTA-01"

    # La limpieza no debe alterar la entrada original.
    assert fila == original

    # Limpiar dos veces debe producir el mismo resultado.
    segunda_limpieza = limpiar_fila(limpia, CIUDADES)
    assert segunda_limpieza == limpia


def test_c07_conserva_acentos_comas_y_signos_del_producto():
    valor = "  Café, azúcar + cacao!  "

    assert validar_producto(valor) == "Café, azúcar + cacao!"
    assert valor == "  Café, azúcar + cacao!  "


def test_c07_devuelve_nombre_canonico_de_ciudad():
    assert validar_ciudad(
        "  LEÓN  ",
        "origen",
        CIUDADES,
    ) == "León"


# C-10: datos de producto, ciudades y fecha deben ser válidos.
@pytest.mark.parametrize(
    ("campo_esperado", "cambios"),
    [
        ("producto", {"producto": "   "}),
        ("origen", {"origen": ""}),
        ("destino", {"destino": "Monterrey"}),
        ("destino", {"origen": "León", "destino": " león "}),
        ("fecha", {"fecha": "2026-02-30"}),
        ("fecha", {"fecha": ""}),
        ("fecha", {"fecha": "15/10/2026"}),
    ],
)
def test_c10_rechaza_datos_invalidos(campo_esperado, cambios):
    fila = crear_fila_datos(**cambios)

    with pytest.raises(FilaInvalidaError) as resultado:
        validar_datos(fila, CIUDADES)

    assert resultado.value.campo == campo_esperado
    assert resultado.value.motivo
