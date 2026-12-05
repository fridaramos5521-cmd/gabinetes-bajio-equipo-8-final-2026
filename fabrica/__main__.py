"""Comandos para verificar y demostrar el flujo del caso académico."""

from __future__ import annotations

import argparse
import shutil
import tempfile
from pathlib import Path

from .sistema import Fabrica


def main() -> None:
    parser = argparse.ArgumentParser(description="Gabinetes Eléctricos del Bajío")
    parser.add_argument("comando", choices=["verificar", "demo"])
    parser.add_argument("--datos", type=Path, default=Path(__file__).resolve().parent.parent / "datos")
    args = parser.parse_args()
    datos = args.datos
    if args.comando == "demo":
        temporal = tempfile.TemporaryDirectory()
        destino = Path(temporal.name)
        for archivo in datos.glob("*.csv"):
            shutil.copy2(archivo, destino / archivo.name)
        datos = destino
    sistema = Fabrica(datos)
    pedido = sistema.pedidos.buscar_pedido("PED-0101")
    if pedido is None:
        raise SystemExit("Falta PED-0101")
    capacidad = sistema.capacidad(pedido.cantidad)
    material = sistema.disponibilidad(pedido.producto, pedido.cantidad)
    print("Caso académico PED-0101: 20 gabinetes GAB-400")
    print("Material suficiente:", all(f["suficiente"] for f in material))
    for f in material:
        print(f["material_id"], "requiere", f["requerido"], "remanente", f["remanente"], "alerta mínimo", f["bajo_minimo"])
    print("Primera unidad:", capacidad["primera_unidad_min"], "min; lote ideal:", capacidad["lote_min"], "min")
    print("Cuello:", ", ".join(capacidad["cuellos"]), capacidad["cuello_min"], "min/unidad")
    print("Takt:", capacidad["takt_min"], "min/unidad; calidad:", ", ".join(capacidad["inspecciones"]))
    if args.comando == "demo":
        sistema.crear_orden("OP-0101", pedido.folio, pedido.producto, pedido.cantidad)
        sistema.validar_orden("OP-0101")
        sistema.liberar_orden("OP-0101")
        for unidad in range(1, pedido.cantidad + 1):
            for i in range(1, 7):
                sistema.procesar_unidad("OP-0101", unidad, f"EST-{i:02}")
        sistema.terminar_orden("OP-0101")
        print("Simulación digital:", sistema.avance("OP-0101"))
        sistema.despachar("OP-0101", "RUTA-010")
        print("Pedido P2 tras despacho simulado:", sistema.pedidos.buscar_pedido("PED-0101").situacion)
        print("La demostración usó una copia temporal; datos/ permanece sin cambios.")
        temporal.cleanup()


if __name__ == "__main__":
    main()
