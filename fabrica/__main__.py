"""Comandos para verificar y demostrar el flujo del caso académico."""

from __future__ import annotations

import argparse
import shutil
import tempfile
import time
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


def _ejecutar_demo(
    sistema: Fabrica,
    pedido: Pedido,
    confirmar_entrega: bool = False,
    ritmo_video: bool = False,
) -> None:
    """Registra y muestra el recorrido digital del pedido en CSV temporales."""
    orden_id = "OP-0101"
    ruta_id = "RUTA-010"  # Ruta ficticia, solo para la demostración académica.

    def seccion(numero: int, titulo: str) -> None:
        if ritmo_video and numero > 1:
            time.sleep(4)  # Solo da tiempo para leer la grabación.
        print(f"\n{numero:02}. {titulo}", flush=True)
        print("-" * 62, flush=True)

    seccion(1, "PEDIDO INICIAL")
    print(
        f"Pedido: {pedido.folio} | Cliente: {pedido.cliente.clave} | "
        f"Producto: {pedido.producto} | Cantidad: {pedido.cantidad}"
    )
    print(f"Trayecto: {pedido.origen} -> {pedido.destino}")
    ruta_inicial = pedido.ruta.clave if pedido.ruta else "sin asignar"
    print(f"Estado: {pedido.situacion} | Ruta: {ruta_inicial}")

    seccion(2, "INVENTARIO Y LISTA DE MATERIALES")
    materiales = sistema.disponibilidad(pedido.producto, pedido.cantidad)
    for material in materiales:
        print(
            f"{material['material_id']}: disponible {material['disponible']}, "
            f"requiere {material['requerido']}, remanente {material['remanente']}, "
            f"alerta mínimo {material['bajo_minimo']}"
        )
    print(f"Material suficiente para el lote: {all(m['suficiente'] for m in materiales)}")

    seccion(3, "CAPACIDAD CON TIEMPOS ESTÁNDAR")
    capacidad = sistema.capacidad(pedido.cantidad)
    print(f"Turno supuesto: 450 min | Demanda: {pedido.cantidad} gabinetes")
    print(
        f"Primera unidad: {capacidad['primera_unidad_min']} min | "
        f"Lote ideal solapado: {capacidad['lote_min']} min"
    )
    print(
        f"Cuello: {', '.join(capacidad['cuellos'])} "
        f"({capacidad['cuello_min']} min/unidad) | "
        f"Takt: {capacidad['takt_min']} min/unidad"
    )

    seccion(4, "ORDEN DE PRODUCCIÓN")
    orden = sistema.crear_orden(orden_id, pedido.folio, pedido.producto, pedido.cantidad)
    print(
        f"Orden: {orden['orden_id']} | Pedido vinculado: {orden['pedido_id']} | "
        f"Estado: {orden['estado']}"
    )

    seccion(5, "VALIDACIÓN")
    estado = sistema.validar_orden(orden_id)
    print(f"Orden: {orden_id} | Estado: {estado}")
    print("La alerta de mínimo de MP-003 no bloquea el lote.")

    seccion(6, "LIBERACIÓN Y RETIRO TODO O NADA")
    retirados = sistema.liberar_orden(orden_id)
    print(f"Orden: {orden_id} | Estado: liberada")
    for material in retirados:
        print(
            f"Retiro: {material['material_id']} {material['requerido']} | "
            f"remanente {material['remanente']}"
        )

    seccion(7, "PRODUCCIÓN DIGITAL POR ESTACIÓN")
    for unidad in range(1, pedido.cantidad + 1):
        for estacion in range(1, 7):
            sistema.procesar_unidad(orden_id, unidad, f"EST-{estacion:02}")
    progreso = sistema.avance(orden_id)
    avances = sistema.tablas["avances.csv"]
    for estacion in sorted(
        sistema.tablas["estaciones.csv"], key=lambda fila: int(fila["secuencia"])
    ):
        clave = estacion["estacion_id"]
        aprobadas = sum(
            fila["orden_id"] == orden_id
            and fila["estacion_id"] == clave
            and fila["resultado"] == "aprobado"
            for fila in avances
        )
        print(
            f"{clave} {estacion['nombre']}: {aprobadas}/{pedido.cantidad} "
            f"| inspección: {estacion['requiere_inspeccion']}"
        )
    registros_orden = [fila for fila in avances if fila["orden_id"] == orden_id]
    print(f"Registros de avance: {len(registros_orden)} | Estado: {progreso['estado']}")

    seccion(8, "CALIDAD Y CIERRE DE LA ORDEN")
    inspecciones = set(capacidad["inspecciones"])
    aprobaciones = sum(
        fila["orden_id"] == orden_id
        and fila["estacion_id"] in inspecciones
        and fila["resultado"] == "aprobado"
        for fila in avances
    )
    rechazos = sum(
        fila["orden_id"] == orden_id
        and fila["estacion_id"] in inspecciones
        and fila["resultado"] == "rechazado"
        for fila in avances
    )
    print(f"Inspecciones: {', '.join(sorted(inspecciones))}")
    print(f"Inspecciones aprobadas: {aprobaciones} | Rechazos registrados: {rechazos}")
    sistema.terminar_orden(orden_id)
    progreso = sistema.avance(orden_id)
    print(
        f"Orden: {orden_id} | Estado: {progreso['estado']} | "
        f"Empacadas conformes: {progreso['aprobadas_empacadas']}/{progreso['cantidad']}"
    )

    seccion(9, "RUTA Y DESPACHO SIMULADO")
    ruta = sistema.rutas.buscar_ruta(ruta_id)
    if ruta is None:
        raise SystemExit(f"Falta ruta de demostración {ruta_id}")
    print(f"Ruta ficticia: {ruta.clave} | {ruta.origen} -> {ruta.destino}")
    print(f"Transportista: {ruta.transportista}")
    sistema.despachar(orden_id, ruta_id)
    pedido_despachado = sistema.pedidos.buscar_pedido(pedido.folio)
    print(
        f"Pedido: {pedido_despachado.folio} | Ruta: "
        f"{pedido_despachado.ruta.clave} | Estado: {pedido_despachado.situacion}"
    )

    seccion(10, "CONFIRMACIÓN DIGITAL Y TRAZABILIDAD")
    if confirmar_entrega:
        sistema.pedidos.cambiar_estado(pedido.folio, "entregado")
        pedido_final = sistema.pedidos.buscar_pedido(pedido.folio)
        print(
            f"Pedido: {pedido_final.folio} | Orden: {orden_id} | "
            f"Ruta: {pedido_final.ruta.clave} | Estado: {pedido_final.situacion}"
        )
        print("La confirmación de entrega es simulada; no hay entrega física.")
    else:
        print(f"Pedido: {pedido_despachado.folio} | Estado: {pedido_despachado.situacion}")
    print("La demo usó una copia temporal; datos/ permanece sin cambios.")


def main() -> None:
    """Selecciona una consulta sin cambios o una demo aislada del caso."""
    parser = argparse.ArgumentParser(description="Gabinetes Eléctricos del Bajío")
    parser.add_argument("comando", choices=["verificar", "demo"])
    parser.add_argument(
        "--confirmar-entrega",
        action="store_true",
        help="En demo, confirma digitalmente la entrega después del despacho.",
    )
    parser.add_argument(
        "--ritmo-video",
        action="store_true",
        help="En demo, pausa 4 s entre secciones para facilitar la grabación.",
    )
    parser.add_argument(
        "--datos",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "datos",
    )
    args = parser.parse_args()
    if (args.confirmar_entrega or args.ritmo_video) and args.comando != "demo":
        parser.error("--confirmar-entrega y --ritmo-video solo se usan con demo")
    if args.comando == "verificar":
        _imprimir_verificacion(Fabrica(args.datos))
        return

    # La simulación escribe únicamente en esta copia y la limpia al salir.
    with tempfile.TemporaryDirectory(prefix="gabinetes-demo-") as temporal:
        destino = Path(temporal)
        for archivo in args.datos.glob("*.csv"):
            shutil.copy2(archivo, destino / archivo.name)
        sistema = Fabrica(destino)
        pedido = sistema.pedidos.buscar_pedido("PED-0101")
        if pedido is None:
            raise SystemExit("Falta PED-0101")
        _ejecutar_demo(
            sistema,
            pedido,
            confirmar_entrega=args.confirmar_entrega,
            ritmo_video=args.ritmo_video,
        )


if __name__ == "__main__":
    main()
