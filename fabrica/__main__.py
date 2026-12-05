"""Comandos para verificar y demostrar el flujo del caso académico."""

from __future__ import annotations

import argparse
import shutil
import tempfile
from pathlib import Path

from rutas_app.pedido import Pedido

from .sistema import Fabrica


def _imprimir_verificacion(sistema: Fabrica) -> Pedido:
    """Muestra el caso inicial sin escribir CSV y devuelve PED-0101."""
    pedido = sistema.pedidos.buscar_pedido("PED-0101")
    if pedido is None:
        raise SystemExit("Falta PED-0101")

    capacidad = sistema.capacidad(pedido.cantidad)
    materiales = sistema.disponibilidad(pedido.producto, pedido.cantidad)
    print("Caso académico PED-0101: 20 gabinetes GAB-400")
    print("Material suficiente:", all(f["suficiente"] for f in materiales))
    for material in materiales:
        print(
            material["material_id"],
            "requiere",
            material["requerido"],
            "remanente",
            material["remanente"],
            "alerta mínimo",
            material["bajo_minimo"],
        )
    print(
        "Primera unidad:",
        capacidad["primera_unidad_min"],
        "min; lote ideal:",
        capacidad["lote_min"],
        "min",
    )
    print(
        "Cuello:",
        ", ".join(capacidad["cuellos"]),
        capacidad["cuello_min"],
        "min/unidad",
    )
    print(
        "Takt:",
        capacidad["takt_min"],
        "min/unidad; calidad:",
        ", ".join(capacidad["inspecciones"]),
    )
    return pedido


def _ejecutar_demo(sistema: Fabrica, pedido: Pedido) -> None:
    """Registra el recorrido digital del pedido en los CSV temporales."""
    sistema.crear_orden("OP-0101", pedido.folio, pedido.producto, pedido.cantidad)
    sistema.validar_orden("OP-0101")
    sistema.liberar_orden("OP-0101")
    for unidad in range(1, pedido.cantidad + 1):
        for estacion in range(1, 7):
            sistema.procesar_unidad("OP-0101", unidad, f"EST-{estacion:02}")
    sistema.terminar_orden("OP-0101")
    print("Simulación digital:", sistema.avance("OP-0101"))
    sistema.despachar("OP-0101", "RUTA-010")
    print(
        "Pedido P2 tras despacho simulado:",
        sistema.pedidos.buscar_pedido("PED-0101").situacion,
    )
    print("La demostración usó una copia temporal; datos/ permanece sin cambios.")


def main() -> None:
    """Selecciona una consulta sin cambios o una demo aislada del caso."""
    parser = argparse.ArgumentParser(description="Gabinetes Eléctricos del Bajío")
    parser.add_argument("comando", choices=["verificar", "demo"])
    parser.add_argument(
        "--datos",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "datos",
    )
    args = parser.parse_args()
    if args.comando == "verificar":
        _imprimir_verificacion(Fabrica(args.datos))
        return

    # La simulación escribe únicamente en esta copia y la limpia al salir.
    with tempfile.TemporaryDirectory(prefix="gabinetes-demo-") as temporal:
        destino = Path(temporal)
        for archivo in args.datos.glob("*.csv"):
            shutil.copy2(archivo, destino / archivo.name)
        sistema = Fabrica(destino)
        pedido = _imprimir_verificacion(sistema)
        _ejecutar_demo(sistema, pedido)


if __name__ == "__main__":
    main()
