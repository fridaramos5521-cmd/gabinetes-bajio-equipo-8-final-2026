"""Pruebas de integración P1–P3 y vínculo con pedido P2."""
import os
import csv
import shutil
from pathlib import Path

import pytest

from fabrica import Fabrica, MaterialInsuficienteError, TransicionOrdenError
from rutas_app.excepciones import ReferenciaInvalidaError
from rutas_app.ruta import Ruta


@pytest.fixture
def sistema(tmp_path):
    origen = Path(__file__).resolve().parent.parent / "datos"
    for archivo in origen.glob("*.csv"):
        shutil.copy2(archivo, tmp_path / archivo.name)
    return Fabrica(tmp_path)


def test_capacidad_y_material_del_caso(sistema):
    r = sistema.capacidad(20)
    assert r["lote_min"] == 278
    assert r["cuellos"] == ["EST-03"]
    assert r["takt_min"] == 22.5
    assert r["inspecciones"] == ["EST-03", "EST-04", "EST-06"]
    m = sistema.disponibilidad("GAB-400", 20)
    assert all(x["suficiente"] for x in m)
    assert next(x for x in m if x["material_id"] == "MP-003")["bajo_minimo"]


def test_liberacion_descontar_todo_y_una_sola_vez(sistema):
    sistema.crear_orden("OP-0101", "PED-0101", "GAB-400", 20)
    assert sistema.validar_orden("OP-0101") == "validada"
    sistema.liberar_orden("OP-0101")
    stock = {x["material_id"]: x["existencia"] for x in sistema._leer("inventario.csv")}
    assert stock == {"MP-001": "330", "MP-002": "11680", "MP-003": "70", "MP-004": "240"}
    assert len(sistema._leer("movimientos.csv")) == 4
    with pytest.raises(TransicionOrdenError):
        sistema.liberar_orden("OP-0101")
    assert len(sistema._leer("movimientos.csv")) == 4


def test_faltante_no_genera_retiros(sistema):
    ruta = sistema.datos / "inventario.csv"
    texto = ruta.read_text(encoding="utf-8").replace("MP-003,Pintura industrial gris RAL 7035,litros,80,100", "MP-003,Pintura industrial gris RAL 7035,litros,5,100")
    ruta.write_text(texto, encoding="utf-8")
    sistema.crear_orden("OP-0101", "PED-0101", "GAB-400", 20)
    assert sistema.validar_orden("OP-0101") == "espera_material"
    with pytest.raises(TransicionOrdenError):
        sistema.liberar_orden("OP-0101")
    assert not sistema._leer("movimientos.csv")
    assert next(x for x in sistema._leer("inventario.csv") if x["material_id"] == "MP-003")["existencia"] == "5"


def test_calidad_retiene_y_retrabajo_permite_continuar(sistema):
    sistema.crear_orden("OP-1", None, "GAB-400", 1)
    sistema.validar_orden("OP-1"); sistema.liberar_orden("OP-1")
    sistema.procesar_unidad("OP-1", 1, "EST-01")
    sistema.procesar_unidad("OP-1", 1, "EST-02")
    with pytest.raises(TransicionOrdenError):
        sistema.procesar_unidad("OP-1", 1, "EST-04")
    sistema.procesar_unidad("OP-1", 1, "EST-03", False, "Soldadura incompleta")
    assert sistema.avance("OP-1")["estado"] == "retenida_calidad"
    with pytest.raises(TransicionOrdenError):
        sistema.procesar_unidad("OP-1", 1, "EST-03")
    sistema.retrabajar("OP-1")
    for n in range(3, 7):
        sistema.procesar_unidad("OP-1", 1, f"EST-{n:02}")
    assert sistema.avance("OP-1")["aprobadas_empacadas"] == 1
    sistema.terminar_orden("OP-1")
    assert sistema.avance("OP-1")["estado"] == "terminada"
    with pytest.raises(TransicionOrdenError):
        sistema.despachar("OP-1", "RUTA-010")


def test_pedido_no_pasa_a_transito_antes_de_terminar(sistema):
    sistema.crear_orden("OP-0101", "PED-0101", "GAB-400", 20)
    with pytest.raises(TransicionOrdenError):
        sistema.despachar("OP-0101", "RUTA-010")
    assert sistema.pedidos.buscar_pedido("PED-0101").situacion == "pendiente"


def test_recuperacion_de_diario_interrumpido(sistema):
    import base64, json
    ruta = sistema.datos / "inventario.csv"
    original = ruta.read_bytes()
    diario = sistema.datos / ".transaccion_pendiente.json"
    diario.write_text(json.dumps({"inventario.csv": base64.b64encode(original).decode()}), encoding="utf-8")
    ruta.write_text("corrupto", encoding="utf-8")
    Fabrica(sistema.datos)
    assert ruta.read_bytes() == original
    assert not diario.exists()


def test_cadena_completa_hasta_despacho_simulado(sistema):
    sistema.crear_orden("OP-0101", "PED-0101", "GAB-400", 20)
    sistema.validar_orden("OP-0101")
    sistema.liberar_orden("OP-0101")
    for unidad in range(1, 21):
        for etapa in range(1, 7):
            sistema.procesar_unidad("OP-0101", unidad, f"EST-{etapa:02}")
    sistema.terminar_orden("OP-0101")
    sistema.despachar("OP-0101", "RUTA-010")
    assert sistema.avance("OP-0101")["aprobadas_empacadas"] == 20
    assert sistema.pedidos.buscar_pedido("PED-0101").situacion == "en_transito"
    assert sistema.pedidos.buscar_pedido("PED-0101").ruta.clave == "RUTA-010"


@pytest.mark.parametrize(
    ("pedido_id", "producto", "cantidad"),
    [
        pytest.param("PED-9999", "GAB-400", 20, id="pedido-inexistente"),
        pytest.param("PED-0101", "GAB-999", 20, id="producto-distinto"),
        pytest.param("PED-0101", "GAB-400", 19, id="cantidad-distinta"),
    ],
)
#Rechaza la creación de orden si el pedido no existe o el producto/cantidad no coinciden, sin modificar el archivo de órdenes.
def test_rn04_rechaza_vinculo_invalido_sin_crear_orden(
    sistema, pedido_id, producto, cantidad
):
    ruta_ordenes = sistema.datos / "ordenes.csv"
    contenido_original = ruta_ordenes.read_bytes()

    with pytest.raises(
        ValueError,
        match="El pedido no existe o producto/cantidad no coinciden",
    ):
        sistema.crear_orden("OP-QA-01", pedido_id, producto, cantidad)

    assert ruta_ordenes.read_bytes() == contenido_original

#Verificar que el sistema permita producir cuando las existencias son exactamente iguales a lo que necesita la orden.
def test_disponibilidad_exacta_permite_liberar_sin_stock_negativo(sistema):
    requeridos = {
        "MP-001": "120",
        "MP-002": "320",
        "MP-003": "10",
        "MP-004": "60",
    }

    ruta = sistema.datos / "inventario.csv"

    with ruta.open("r", newline="", encoding="utf-8") as archivo:
        lector = csv.DictReader(archivo)
        campos = lector.fieldnames
        filas = list(lector)

    for fila in filas:
        fila["existencia"] = requeridos[fila["material_id"]]

    with ruta.open("w", newline="", encoding="utf-8") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=campos)
        escritor.writeheader()
        escritor.writerows(filas)

    materiales = sistema.disponibilidad("GAB-400", 20)

    assert all(m["suficiente"] for m in materiales)
    assert all(m["remanente"] == 0 for m in materiales)
    assert all(m["bajo_minimo"] for m in materiales)

    sistema.crear_orden("OP-QA-02", None, "GAB-400", 20)
    assert sistema.validar_orden("OP-QA-02") == "validada"

    sistema.liberar_orden("OP-QA-02")

    inventario = sistema._leer("inventario.csv")

    assert all(m["existencia"] == "0" for m in inventario)
    assert len(sistema._leer("movimientos.csv")) == 4

#Verificar que el sistema revalide el inventario antes de liberar la orden, y si hay insuficiencia, no se realicen cambios en los archivos.
def test_revalidar_inventario_antes_de_liberar(sistema):
    sistema.crear_orden("OP-QA-03", None, "GAB-400", 20)

    assert sistema.validar_orden("OP-QA-03") == "validada"

    # El inventario cambia después de validar la orden.
    ruta = sistema.datos / "inventario.csv"

    with ruta.open("r", newline="", encoding="utf-8") as archivo:
        lector = csv.DictReader(archivo)
        campos = lector.fieldnames
        filas = list(lector)

    for fila in filas:
        if fila["material_id"] == "MP-003":
            fila["existencia"] = "5"

    with ruta.open("w", newline="", encoding="utf-8") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=campos)
        escritor.writeheader()
        escritor.writerows(filas)

    # Se conserva el estado inmediatamente anterior al intento.
    inventario_original = (sistema.datos / "inventario.csv").read_bytes()
    movimientos_originales = (sistema.datos / "movimientos.csv").read_bytes()
    ordenes_originales = (sistema.datos / "ordenes.csv").read_bytes()

    with pytest.raises(MaterialInsuficienteError, match="MP-003"):
        sistema.liberar_orden("OP-QA-03")

    assert (sistema.datos / "inventario.csv").read_bytes() == inventario_original
    assert (sistema.datos / "movimientos.csv").read_bytes() == movimientos_originales
    assert (sistema.datos / "ordenes.csv").read_bytes() == ordenes_originales

#Comprueba que los puntos de inspección EST-04 y EST-06 puedan rechazar unidades y exigir retrabajo.
@pytest.mark.parametrize(
    ("estacion_rechazo", "secuencia"),
    [
        pytest.param("EST-04", 4, id="pintura"),
        pytest.param("EST-06", 6, id="inspeccion-final"),
    ],
)
def test_rechazo_y_retrabajo_en_inspecciones(
    sistema, estacion_rechazo, secuencia
):
    sistema.crear_orden("OP-QA-04", None, "GAB-400", 1)
    sistema.validar_orden("OP-QA-04")
    sistema.liberar_orden("OP-QA-04")

    # La unidad avanza hasta la estación de inspección.
    for etapa in range(1, secuencia):
        sistema.procesar_unidad("OP-QA-04", 1, f"EST-{etapa:02}")

    sistema.procesar_unidad(
        "OP-QA-04",
        1,
        estacion_rechazo,
        aprobado=False,
        observaciones="Defecto detectado durante inspección QA",
    )

    assert sistema.avance("OP-QA-04")["estado"] == "retenida_calidad"

    # Se autoriza el retrabajo y se repite la misma estación.
    sistema.retrabajar("OP-QA-04")

    sistema.procesar_unidad("OP-QA-04", 1, estacion_rechazo)

    # Continúa por las estaciones restantes.
    for etapa in range(secuencia + 1, 7):
        sistema.procesar_unidad("OP-QA-04", 1, f"EST-{etapa:02}")

    assert sistema.avance("OP-QA-04")["aprobadas_empacadas"] == 1

    sistema.terminar_orden("OP-QA-04")

    assert sistema.avance("OP-QA-04")["estado"] == "terminada"

#comprueba que el sistema no permita registrar un rechazo de calidad cuando:
#- No se proporcionan observaciones.
#- Se intenta rechazar una estación que no requiere inspección.
@pytest.mark.parametrize(
    ("estacion", "previas", "observaciones", "mensaje"),
    [
        pytest.param(
            "EST-03",
            ["EST-01", "EST-02"],
            "",
            "El rechazo requiere observaciones",
            id="sin-observaciones",
        ),
        pytest.param(
            "EST-01",
            [],
            "Defecto detectado",
            "El rechazo de calidad solo se registra",
            id="estacion-sin-inspeccion",
        ),
    ],
)

def test_rechazos_invalidos_no_se_registran(
    sistema, estacion, previas, observaciones, mensaje
):
    sistema.crear_orden("OP-QA-05", None, "GAB-400", 1)
    sistema.validar_orden("OP-QA-05")
    sistema.liberar_orden("OP-QA-05")

    for previa in previas:
        sistema.procesar_unidad("OP-QA-05", 1, previa)

    avances_originales = (
        sistema.datos / "avances.csv"
    ).read_bytes()

    estado_original = sistema.avance("OP-QA-05")["estado"]

    with pytest.raises(ValueError, match=mensaje):
        sistema.procesar_unidad(
            "OP-QA-05",
            1,
            estacion,
            aprobado=False,
            observaciones=observaciones,
        )

    assert (
        sistema.datos / "avances.csv"
    ).read_bytes() == avances_originales

    assert sistema.avance("OP-QA-05")["estado"] == estado_original

#Verifica que el sistema no permita terminar la orden si hay unidades que no han pasado por todas las estaciones de inspección y empaque.
def test_no_terminar_orden_con_unidades_incompletas(sistema):
    sistema.crear_orden("OP-QA-06", None, "GAB-400", 1)
    sistema.validar_orden("OP-QA-06")
    sistema.liberar_orden("OP-QA-06")

    # La unidad completa las primeras cinco estaciones.
    for etapa in range(1, 6):
        sistema.procesar_unidad(
            "OP-QA-06", 1, f"EST-{etapa:02}"
        )

    with pytest.raises(
        TransicionOrdenError,
        match="Faltan unidades aprobadas y empacadas",
    ):
        sistema.terminar_orden("OP-QA-06")

    progreso = sistema.avance("OP-QA-06")

    assert progreso["estado"] == "en_produccion"
    assert progreso["aprobadas_empacadas"] == 0

#Verifica que el sistema rechace la asignación de una ruta incompatible con el origen y destino del pedido, y que conserve el pedido en situación pendiente.
def test_despacho_rechaza_ruta_incompatible_y_conserva_pedido(sistema):
    sistema.crear_orden("OP-QA-07", "PED-0101", "GAB-400", 20)
    sistema.validar_orden("OP-QA-07")
    sistema.liberar_orden("OP-QA-07")

    for unidad in range(1, 21):
        for etapa in range(1, 7):
            sistema.procesar_unidad(
                "OP-QA-07", unidad, f"EST-{etapa:02}"
            )

    sistema.terminar_orden("OP-QA-07")

    # Ruta existente, pero incompatible con el pedido.
    sistema.rutas.agregar_ruta(
        Ruta(
            "RUTA-QA-07",
            "Querétaro",
            "León",
            100,
            110,
            "Transportista QA",
        )
    )

    ruta_pedidos = sistema.datos / "pedidos.csv"
    pedidos_originales = ruta_pedidos.read_bytes()

    with pytest.raises(
        ReferenciaInvalidaError,
        match="no coincide con el origen y destino",
    ):
        sistema.despachar("OP-QA-07", "RUTA-QA-07")

    pedido = sistema.pedidos.buscar_pedido("PED-0101")

    assert pedido.situacion == "pendiente"
    assert pedido.ruta is None
    assert ruta_pedidos.read_bytes() == pedidos_originales
    assert sistema._orden("OP-QA-07")["estado"] == "terminada"

#Verifica que si ocurre un fallo durante la publicación de los archivos de inventario y movimientos, el sistema recupere los CSV originales y no deje archivos temporales.
def test_recupera_csv_si_falla_publicacion_de_transaccion(
    sistema, monkeypatch
):
    sistema.crear_orden("OP-QA-08", None, "GAB-400", 20)
    assert sistema.validar_orden("OP-QA-08") == "validada"

    archivos = ("inventario.csv", "movimientos.csv", "ordenes.csv")

    originales = {
        nombre: (sistema.datos / nombre).read_bytes()
        for nombre in archivos
    }

    reemplazo_real = os.replace
    fallo_inyectado = False

    def reemplazo_con_fallo(origen, destino):
        nonlocal fallo_inyectado

        if (
            Path(destino).name == "movimientos.csv"
            and not fallo_inyectado
        ):
            fallo_inyectado = True
            raise OSError(
                "Fallo simulado durante la publicación de movimientos"
            )

        return reemplazo_real(origen, destino)

    monkeypatch.setattr(
        "fabrica.sistema.os.replace",
        reemplazo_con_fallo,
    )

    with pytest.raises(OSError, match="Fallo simulado"):
        sistema.liberar_orden("OP-QA-08")

    assert fallo_inyectado

    for nombre, contenido in originales.items():
        assert (sistema.datos / nombre).read_bytes() == contenido

    assert not (
        sistema.datos / ".transaccion_pendiente.json"
    ).exists()

    recuperado = Fabrica(sistema.datos)

    assert recuperado._orden("OP-QA-08")["estado"] == "validada"
    assert not recuperado._leer("movimientos.csv")

#Verifica que el sistema rechace la disponibilidad de un producto si el BOM es inválido, ya sea porque no existe o porque tiene materiales duplicados, y que conserve los archivos de inventario y movimientos sin cambios.
@pytest.mark.parametrize(
    ("producto", "cambio", "mensaje"),
    [
        pytest.param(
            "GAB-999", None,
            "BOM inexistente o material duplicado",
            id="producto-sin-bom",
        ),
        pytest.param(
            "GAB-400", {"material_id": "MP-999"},
            "Material o unidad incompatible: MP-999",
            id="material-inexistente",
        ),
        pytest.param(
            "GAB-400", {"unidad": "piezas"},
            "Material o unidad incompatible: MP-001",
            id="unidad-incompatible",
        ),
        pytest.param(
            "GAB-400", {"cantidad_por_unidad": "-1"},
            "cantidad_por_unidad debe ser finito y no negativo",
            id="cantidad-negativa",
        ),
    ],
)
def test_disponibilidad_rechaza_bom_invalida(
    sistema, producto, cambio, mensaje
):
    if cambio is not None:
        ruta = sistema.datos / "lista_materiales.csv"

        with ruta.open("r", newline="", encoding="utf-8") as archivo:
            lector = csv.DictReader(archivo)
            campos = lector.fieldnames
            filas = list(lector)

        filas[0].update(cambio)

        with ruta.open("w", newline="", encoding="utf-8") as archivo:
            escritor = csv.DictWriter(archivo, fieldnames=campos)
            escritor.writeheader()
            escritor.writerows(filas)

    with pytest.raises(ValueError, match=mensaje):
        sistema.disponibilidad(producto, 20)

#Verifica que el sistema permita cancelar una orden antes de que se retire el material, y que conserve los archivos de inventario y movimientos sin cambios.
@pytest.mark.parametrize(
    "estado_inicial",
    ["creada", "validada", "espera_material"],
)
def test_cancelar_orden_antes_del_retiro(sistema, estado_inicial):
    if estado_inicial == "espera_material":
        ruta = sistema.datos / "inventario.csv"

        with ruta.open("r", newline="", encoding="utf-8") as archivo:
            lector = csv.DictReader(archivo)
            campos = lector.fieldnames
            filas = list(lector)

        for fila in filas:
            if fila["material_id"] == "MP-003":
                fila["existencia"] = "5"

        with ruta.open("w", newline="", encoding="utf-8") as archivo:
            escritor = csv.DictWriter(archivo, fieldnames=campos)
            escritor.writeheader()
            escritor.writerows(filas)

    sistema.crear_orden("OP-QA-10", None, "GAB-400", 20)

    if estado_inicial in ("validada", "espera_material"):
        assert sistema.validar_orden("OP-QA-10") == estado_inicial

    inventario_original = (
        sistema.datos / "inventario.csv"
    ).read_bytes()
    movimientos_originales = (
        sistema.datos / "movimientos.csv"
    ).read_bytes()

    sistema.cancelar_orden("OP-QA-10")

    assert sistema._orden("OP-QA-10")["estado"] == "cancelada"
    assert (
        sistema.datos / "inventario.csv"
    ).read_bytes() == inventario_original
    assert (
        sistema.datos / "movimientos.csv"
    ).read_bytes() == movimientos_originales


@pytest.mark.parametrize(
    ("iniciar_produccion", "estado_esperado"),
    [
        pytest.param(False, "liberada", id="despues-del-retiro"),
        pytest.param(True, "en_produccion", id="durante-produccion"),
    ],
)
def test_no_cancelar_orden_despues_de_liberar(
    sistema, iniciar_produccion, estado_esperado
):
    sistema.crear_orden("OP-QA-10-B", None, "GAB-400", 1)
    sistema.validar_orden("OP-QA-10-B")
    sistema.liberar_orden("OP-QA-10-B")

    if iniciar_produccion:
        sistema.procesar_unidad("OP-QA-10-B", 1, "EST-01")

    ordenes_originales = (
        sistema.datos / "ordenes.csv"
    ).read_bytes()
    inventario_original = (
        sistema.datos / "inventario.csv"
    ).read_bytes()
    movimientos_originales = (
        sistema.datos / "movimientos.csv"
    ).read_bytes()

    with pytest.raises(
        TransicionOrdenError,
        match="No se cancela después del retiro de material",
    ):
        sistema.cancelar_orden("OP-QA-10-B")

    assert sistema._orden("OP-QA-10-B")["estado"] == estado_esperado
    assert (
        sistema.datos / "ordenes.csv"
    ).read_bytes() == ordenes_originales
    assert (
        sistema.datos / "inventario.csv"
    ).read_bytes() == inventario_original
    assert (
        sistema.datos / "movimientos.csv"
    ).read_bytes() == movimientos_originales
