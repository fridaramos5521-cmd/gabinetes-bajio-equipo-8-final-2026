"""CRUD de producción con CSV y recuperación de transacciones interrumpidas.

Supuesto operativo: un único proceso escritor utiliza el directorio de datos.
"""

from __future__ import annotations

import base64
import csv
import json
import os
import tempfile
from decimal import Decimal, InvalidOperation
from pathlib import Path

from rutas_app.gestor_clientes import GestorClientes
from rutas_app.gestor_rutas import GestorRutas
from rutas_app.gestor_pedidos import GestorPedidos


class MaterialInsuficienteError(ValueError):
    """La orden necesita más material del disponible."""


class TransicionOrdenError(ValueError):
    """La operación no corresponde al estado actual de la orden."""


ESQUEMAS = {
    "inventario.csv": ["material_id", "nombre", "unidad", "existencia", "stock_minimo"],
    "lista_materiales.csv": ["producto_id", "material_id", "cantidad_por_unidad", "unidad"],
    "estaciones.csv": ["estacion_id", "nombre", "secuencia", "tiempo_estandar_min", "requiere_inspeccion"],
    "ordenes.csv": ["orden_id", "pedido_id", "producto_id", "cantidad", "estado"],
    "movimientos.csv": ["orden_id", "material_id", "cantidad", "tipo"],
    "avances.csv": ["orden_id", "unidad", "estacion_id", "resultado", "observaciones"],
}


def _decimal(valor: str, campo: str) -> Decimal:
    try:
        n = Decimal(valor)
    except (InvalidOperation, TypeError) as exc:
        raise ValueError(f"{campo} no es numérico: {valor}") from exc
    if not n.is_finite() or n < 0:
        raise ValueError(f"{campo} debe ser finito y no negativo")
    return n


def _numero(n: Decimal) -> str:
    return format(n.normalize(), "f")


class Fabrica:
    """Coordina P1 inventario, P2 pedidos y P3 producción académica."""

    def __init__(self, datos: str | Path):
        self.datos = Path(datos).resolve()
        self.datos.mkdir(parents=True, exist_ok=True)
        self._recuperar()
        self.clientes = GestorClientes(self.datos / "clientes.csv")
        self.rutas = GestorRutas(self.datos / "rutas.csv")
        self.pedidos = GestorPedidos(self.clientes, self.rutas, self.datos / "pedidos.csv")
        self._leer_todo()

    def _recuperar(self) -> None:
        diario = self.datos / ".transaccion_pendiente.json"
        if not diario.exists():
            return
        respaldo = json.loads(diario.read_text(encoding="utf-8"))
        for nombre, contenido in respaldo.items():
            ruta = self.datos / nombre
            if contenido is None:
                ruta.unlink(missing_ok=True)
            else:
                temporal = ruta.with_suffix(ruta.suffix + ".restaurar")
                temporal.write_bytes(base64.b64decode(contenido))
                os.replace(temporal, ruta)
        diario.unlink()

    def _leer(self, nombre: str) -> list[dict[str, str]]:
        ruta = self.datos / nombre
        if not ruta.exists():
            if nombre in ("ordenes.csv", "movimientos.csv", "avances.csv"):
                return []
            raise FileNotFoundError(ruta)
        with ruta.open("r", encoding="utf-8-sig", newline="") as f:
            lector = csv.DictReader(f)
            if lector.fieldnames != ESQUEMAS[nombre]:
                raise ValueError(f"Encabezado inválido en {nombre}")
            filas = list(lector)
        if any(None in fila or any(v is None for v in fila.values()) for fila in filas):
            raise ValueError(f"Fila incompleta en {nombre}")
        return filas

    def _leer_todo(self) -> None:
        self.tablas = {nombre: self._leer(nombre) for nombre in ESQUEMAS}
        inv = self.tablas["inventario.csv"]
        if len({f["material_id"] for f in inv}) != len(inv):
            raise ValueError("Material duplicado")
        for f in inv:
            _decimal(f["existencia"], "existencia")
            _decimal(f["stock_minimo"], "stock_minimo")
        estaciones = self.tablas["estaciones.csv"]
        seq = sorted(int(f["secuencia"]) for f in estaciones)
        if seq != list(range(1, len(estaciones) + 1)) or len({f["estacion_id"] for f in estaciones}) != len(estaciones):
            raise ValueError("Estaciones duplicadas o secuencia incompleta")
        if len({f["orden_id"] for f in self.tablas["ordenes.csv"]}) != len(self.tablas["ordenes.csv"]):
            raise ValueError("Orden duplicada")

    def _guardar(self, cambios: dict[str, list[dict[str, str]]]) -> None:
        """Publica varios CSV o los restaura desde el diario tras una falla."""
        respaldo = {}
        for nombre in cambios:
            ruta = self.datos / nombre
            respaldo[nombre] = base64.b64encode(ruta.read_bytes()).decode() if ruta.exists() else None
        diario = self.datos / ".transaccion_pendiente.json"
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=self.datos, delete=False) as f:
            json.dump(respaldo, f)
            diario_temp = Path(f.name)
        os.replace(diario_temp, diario)
        try:
            for nombre, filas in cambios.items():
                with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="", dir=self.datos, delete=False) as f:
                    escritor = csv.DictWriter(f, fieldnames=ESQUEMAS[nombre])
                    escritor.writeheader()
                    escritor.writerows(filas)
                    temporal = Path(f.name)
                os.replace(temporal, self.datos / nombre)
            diario.unlink()
        except Exception:
            self._recuperar()
            raise

    def _orden(self, orden_id: str) -> dict[str, str]:
        for orden in self.tablas["ordenes.csv"]:
            if orden["orden_id"] == orden_id:
                return orden
        raise KeyError(f"Orden inexistente: {orden_id}")

    def disponibilidad(self, producto: str, cantidad: int) -> list[dict]:
        """Consulta materiales sin reservar ni modificar archivos."""
        self._leer_todo()
        return self._disponibilidad(producto, cantidad)

    def _disponibilidad(self, producto: str, cantidad: int) -> list[dict]:
        if isinstance(cantidad, bool) or not isinstance(cantidad, int) or cantidad <= 0:
            raise ValueError("La cantidad debe ser un entero positivo")
        inventario = {f["material_id"]: f for f in self.tablas["inventario.csv"]}
        bom = [f for f in self.tablas["lista_materiales.csv"] if f["producto_id"] == producto]
        if not bom or len({f["material_id"] for f in bom}) != len(bom):
            raise ValueError("BOM inexistente o material duplicado")
        resultado = []
        for f in bom:
            mid = f["material_id"]
            if mid not in inventario or f["unidad"] != inventario[mid]["unidad"]:
                raise ValueError(f"Material o unidad incompatible: {mid}")
            i = inventario[mid]
            requerido = _decimal(f["cantidad_por_unidad"], "cantidad_por_unidad") * cantidad
            disponible = _decimal(i["existencia"], "existencia")
            minimo = _decimal(i["stock_minimo"], "stock_minimo")
            resultado.append({"material_id": mid, "requerido": requerido, "disponible": disponible,
                              "suficiente": disponible >= requerido, "remanente": disponible - requerido,
                              "bajo_minimo": disponible < minimo or disponible - requerido < minimo})
        return resultado

    def crear_orden(self, orden_id: str, pedido_id: str | None, producto: str, cantidad: int) -> dict:
        self._leer_todo()
        if not orden_id or any(f["orden_id"] == orden_id for f in self.tablas["ordenes.csv"]):
            raise ValueError("Orden vacía o duplicada")
        if pedido_id:
            pedido = self.pedidos.buscar_pedido(pedido_id)
            if pedido is None or pedido.producto != producto or pedido.cantidad != cantidad:
                raise ValueError("El pedido no existe o producto/cantidad no coinciden")
            if pedido.situacion != "pendiente":
                raise ValueError("El pedido debe seguir pendiente")
        self._disponibilidad(producto, cantidad)
        orden = {"orden_id": orden_id, "pedido_id": pedido_id or "", "producto_id": producto,
                 "cantidad": str(cantidad), "estado": "creada"}
        self.tablas["ordenes.csv"].append(orden)
        self._guardar({"ordenes.csv": self.tablas["ordenes.csv"]})
        return orden.copy()

    def validar_orden(self, orden_id: str) -> str:
        self._leer_todo(); orden = self._orden(orden_id)
        if orden["estado"] not in ("creada", "espera_material"):
            raise TransicionOrdenError("Solo se valida una orden creada o en espera")
        disponible = self._disponibilidad(orden["producto_id"], int(orden["cantidad"]))
        orden["estado"] = "validada" if all(f["suficiente"] for f in disponible) else "espera_material"
        self._guardar({"ordenes.csv": self.tablas["ordenes.csv"]})
        return orden["estado"]

    def liberar_orden(self, orden_id: str) -> list[dict]:
        """Descuenta todos los insumos y registra la liberación en una transacción."""
        self._leer_todo(); orden = self._orden(orden_id)
        if orden["estado"] != "validada":
            raise TransicionOrdenError("La orden debe estar validada")
        materiales = self._disponibilidad(orden["producto_id"], int(orden["cantidad"]))
        faltantes = [f["material_id"] for f in materiales if not f["suficiente"]]
        if faltantes:
            raise MaterialInsuficienteError("Faltan: " + ", ".join(faltantes))
        inv = {f["material_id"]: f for f in self.tablas["inventario.csv"]}
        for m in materiales:
            inv[m["material_id"]]["existencia"] = _numero(m["remanente"])
            self.tablas["movimientos.csv"].append({"orden_id": orden_id, "material_id": m["material_id"],
                                                   "cantidad": _numero(m["requerido"]), "tipo": "retiro"})
        orden["estado"] = "liberada"
        self._guardar({n: self.tablas[n] for n in ("inventario.csv", "movimientos.csv", "ordenes.csv")})
        return materiales

    def procesar_unidad(self, orden_id: str, unidad: int, estacion_id: str, aprobado: bool = True, observaciones: str = "") -> None:
        self._leer_todo(); orden = self._orden(orden_id)
        if orden["estado"] not in ("liberada", "en_produccion", "retrabajo"):
            raise TransicionOrdenError("La orden no puede procesar unidades ahora")
        if isinstance(unidad, bool) or not isinstance(unidad, int) or not 1 <= unidad <= int(orden["cantidad"]):
            raise ValueError("Unidad fuera del lote")
        estaciones = sorted(self.tablas["estaciones.csv"], key=lambda f: int(f["secuencia"]))
        registro_estacion = next((f for f in estaciones if f["estacion_id"] == estacion_id), None)
        if registro_estacion is None:
            raise KeyError(estacion_id)
        aprobadas = [f for f in self.tablas["avances.csv"] if f["orden_id"] == orden_id and f["unidad"] == str(unidad) and f["resultado"] == "aprobado"]
        siguiente = len(aprobadas) + 1
        if int(registro_estacion["secuencia"]) != siguiente:
            raise TransicionOrdenError(f"La unidad {unidad} requiere estación {estaciones[siguiente-1]['estacion_id'] if siguiente <= len(estaciones) else 'ninguna'}")
        if not aprobado and registro_estacion["requiere_inspeccion"].lower() != "si":
            raise ValueError("El rechazo de calidad solo se registra en estaciones de inspección")
        if not aprobado and not observaciones.strip():
            raise ValueError("El rechazo requiere observaciones")
        self.tablas["avances.csv"].append({"orden_id": orden_id, "unidad": str(unidad), "estacion_id": estacion_id,
                                           "resultado": "aprobado" if aprobado else "rechazado", "observaciones": observaciones.strip()})
        orden["estado"] = "en_produccion" if aprobado else "retenida_calidad"
        self._guardar({"avances.csv": self.tablas["avances.csv"], "ordenes.csv": self.tablas["ordenes.csv"]})

    def retrabajar(self, orden_id: str) -> None:
        self._leer_todo(); orden = self._orden(orden_id)
        if orden["estado"] != "retenida_calidad":
            raise TransicionOrdenError("Solo una orden retenida puede pasar a retrabajo")
        orden["estado"] = "retrabajo"
        self._guardar({"ordenes.csv": self.tablas["ordenes.csv"]})

    def avance(self, orden_id: str) -> dict:
        self._leer_todo(); orden = self._orden(orden_id)
        final = max(self.tablas["estaciones.csv"], key=lambda f: int(f["secuencia"]))["estacion_id"]
        completas = {f["unidad"] for f in self.tablas["avances.csv"] if f["orden_id"] == orden_id and f["estacion_id"] == final and f["resultado"] == "aprobado"}
        return {"orden_id": orden_id, "estado": orden["estado"], "cantidad": int(orden["cantidad"]), "aprobadas_empacadas": len(completas)}

    def terminar_orden(self, orden_id: str) -> None:
        progreso = self.avance(orden_id); orden = self._orden(orden_id)
        if orden["estado"] != "en_produccion" or progreso["aprobadas_empacadas"] != progreso["cantidad"]:
            raise TransicionOrdenError("Faltan unidades aprobadas y empacadas")
        orden["estado"] = "terminada"
        self._guardar({"ordenes.csv": self.tablas["ordenes.csv"]})

    def cancelar_orden(self, orden_id: str) -> None:
        self._leer_todo(); orden = self._orden(orden_id)
        if orden["estado"] not in ("creada", "validada", "espera_material"):
            raise TransicionOrdenError("No se cancela después del retiro de material")
        orden["estado"] = "cancelada"
        self._guardar({"ordenes.csv": self.tablas["ordenes.csv"]})

    def despachar(self, orden_id: str, ruta_id: str) -> None:
        self._leer_todo(); orden = self._orden(orden_id)
        if orden["estado"] != "terminada" or not orden["pedido_id"]:
            raise TransicionOrdenError("Solo una orden terminada y vinculada puede habilitar despacho")
        self.pedidos.asignar_ruta(orden["pedido_id"], ruta_id)
        self.pedidos.cambiar_estado(orden["pedido_id"], "en_transito")

    def capacidad(self, cantidad: int, turno_min: int = 450) -> dict:
        self._leer_todo()
        if cantidad <= 0 or turno_min <= 0:
            raise ValueError("Cantidad y turno deben ser positivos")
        estaciones = sorted(self.tablas["estaciones.csv"], key=lambda f: int(f["secuencia"]))
        tiempos = [_decimal(f["tiempo_estandar_min"], "tiempo_estandar_min") for f in estaciones]
        if any(t == 0 for t in tiempos):
            raise ValueError("Los tiempos deben ser positivos")
        ciclo = max(tiempos)
        return {"primera_unidad_min": sum(tiempos), "lote_min": sum(tiempos) + (cantidad - 1) * ciclo,
                "cuello_min": ciclo, "cuellos": [f["estacion_id"] for f,t in zip(estaciones,tiempos) if t == ciclo],
                "takt_min": Decimal(turno_min) / cantidad,
                "inspecciones": [f["estacion_id"] for f in estaciones if f["requiere_inspeccion"].lower() == "si"]}
