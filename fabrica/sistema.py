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
from rutas_app.gestor_pedidos import GestorPedidos
from rutas_app.gestor_rutas import GestorRutas


class MaterialInsuficienteError(ValueError):
    """La orden necesita más material del disponible."""


class TransicionOrdenError(ValueError):
    """La operación no corresponde al estado actual de la orden."""


ESQUEMAS = {
    "inventario.csv": ["material_id", "nombre", "unidad", "existencia", "stock_minimo"],
    "lista_materiales.csv": ["producto_id", "material_id", "cantidad_por_unidad", "unidad"],
    "estaciones.csv": [
        "estacion_id",
        "nombre",
        "secuencia",
        "tiempo_estandar_min",
        "requiere_inspeccion",
    ],
    "ordenes.csv": ["orden_id", "pedido_id", "producto_id", "cantidad", "estado"],
    "movimientos.csv": ["orden_id", "material_id", "cantidad", "tipo"],
    "avances.csv": [
        "orden_id",
        "unidad",
        "estacion_id",
        "resultado",
        "observaciones",
    ],
}


def _decimal(valor: str, campo: str) -> Decimal:
    """Convierte un dato CSV a decimal finito y no negativo.

    ``campo`` se incluye en el error para identificar el dato incorrecto.
    """
    try:
        n = Decimal(valor)
    except (InvalidOperation, TypeError) as exc:
        raise ValueError(f"{campo} no es numérico: {valor}") from exc
    if not n.is_finite() or n < 0:
        raise ValueError(f"{campo} debe ser finito y no negativo")
    return n


def _numero(n: Decimal) -> str:
    """Serializa un Decimal sin exponente para escribirlo en los CSV."""
    return format(n.normalize(), "f")


class Fabrica:
    """Coordina P1 inventario, P2 pedidos y P3 producción académica."""

    def __init__(self, datos: str | Path):
        """Abre los CSV de ``datos`` y recupera una escritura P3 interrumpida.

        Los gestores de clientes, rutas y pedidos pertenecen al módulo P2.
        La carpeta debe contener los catálogos descritos en docs/DATOS_CSV.md.
        """
        self.datos = Path(datos).resolve()
        self.datos.mkdir(parents=True, exist_ok=True)
        self._recuperar()
        self.clientes = GestorClientes(self.datos / "clientes.csv")
        self.rutas = GestorRutas(self.datos / "rutas.csv")
        self.pedidos = GestorPedidos(
            self.clientes, self.rutas, self.datos / "pedidos.csv"
        )
        self._leer_todo()

    def _recuperar(self) -> None:
        """Restaura los CSV respaldados si quedó un diario de escritura.

        El diario guarda el contenido anterior de cada archivo afectado;
        ``None`` indica que el archivo todavía no existía.
        """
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
        """Lee un CSV P3 y comprueba encabezados y filas completas.

        Los tres registros operativos pueden faltar y se interpretan vacíos.
        Los catálogos de inventario, materiales y estaciones son obligatorios.
        """
        ruta = self.datos / nombre
        if not ruta.exists():
            if nombre in ("ordenes.csv", "movimientos.csv", "avances.csv"):
                return []
            raise FileNotFoundError(ruta)
        with ruta.open("r", encoding="utf-8-sig", newline="") as archivo:
            lector = csv.DictReader(archivo)
            if lector.fieldnames != ESQUEMAS[nombre]:
                raise ValueError(f"Encabezado inválido en {nombre}")
            filas = list(lector)
        if any(None in fila or any(v is None for v in fila.values()) for fila in filas):
            raise ValueError(f"Fila incompleta en {nombre}")
        return filas

    def _leer_todo(self) -> None:
        """Actualiza las tablas en memoria y valida claves y secuencias básicas."""
        self.tablas = {nombre: self._leer(nombre) for nombre in ESQUEMAS}
        inventario = self.tablas["inventario.csv"]
        if len({fila["material_id"] for fila in inventario}) != len(inventario):
            raise ValueError("Material duplicado")
        for fila in inventario:
            _decimal(fila["existencia"], "existencia")
            _decimal(fila["stock_minimo"], "stock_minimo")
        estaciones = self.tablas["estaciones.csv"]
        secuencias = sorted(int(fila["secuencia"]) for fila in estaciones)
        claves = {fila["estacion_id"] for fila in estaciones}
        if secuencias != list(range(1, len(estaciones) + 1)) or len(claves) != len(estaciones):
            raise ValueError("Estaciones duplicadas o secuencia incompleta")
        ordenes = self.tablas["ordenes.csv"]
        if len({fila["orden_id"] for fila in ordenes}) != len(ordenes):
            raise ValueError("Orden duplicada")

    def _guardar(self, cambios: dict[str, list[dict[str, str]]]) -> None:
        """Publica los CSV indicados y restaura sus versiones previas si falla.

        Primero registra los bytes anteriores en un diario; después sustituye
        cada CSV mediante un archivo temporal en el mismo directorio. Solo
        coordina los CSV incluidos en ``cambios`` y presupone un escritor.
        """
        respaldo = {}
        for nombre in cambios:
            ruta = self.datos / nombre
            respaldo[nombre] = (
                base64.b64encode(ruta.read_bytes()).decode()
                if ruta.exists()
                else None
            )
        diario = self.datos / ".transaccion_pendiente.json"
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=self.datos, delete=False
        ) as archivo:
            json.dump(respaldo, archivo)
            diario_temp = Path(archivo.name)
        os.replace(diario_temp, diario)
        try:
            for nombre, filas in cambios.items():
                with tempfile.NamedTemporaryFile(
                    "w", encoding="utf-8", newline="", dir=self.datos, delete=False
                ) as archivo:
                    escritor = csv.DictWriter(
                        archivo, fieldnames=ESQUEMAS[nombre]
                    )
                    escritor.writeheader()
                    escritor.writerows(filas)
                    temporal = Path(archivo.name)
                os.replace(temporal, self.datos / nombre)
            diario.unlink()
        except Exception:
            self._recuperar()
            raise

    def _orden(self, orden_id: str) -> dict[str, str]:
        """Busca una orden cargada en memoria o lanza ``KeyError``."""
        for orden in self.tablas["ordenes.csv"]:
            if orden["orden_id"] == orden_id:
                return orden
        raise KeyError(f"Orden inexistente: {orden_id}")

    def disponibilidad(self, producto: str, cantidad: int) -> list[dict]:
        """Consulta la BOM de un lote sin reservar ni modificar archivos.

        Cada elemento devuelve material, cantidad requerida, existencia,
        remanente, suficiencia y alerta de stock mínimo. La alerta no bloquea
        una orden cuando la existencia alcanza para producir el lote.
        """
        self._leer_todo()
        return self._disponibilidad(producto, cantidad)

    def _disponibilidad(self, producto: str, cantidad: int) -> list[dict]:
        """Calcula materiales con las tablas cargadas y valida BOM y unidades."""
        if (
            isinstance(cantidad, bool)
            or not isinstance(cantidad, int)
            or cantidad <= 0
        ):
            raise ValueError("La cantidad debe ser un entero positivo")
        inventario = {
            fila["material_id"]: fila for fila in self.tablas["inventario.csv"]
        }
        bom = [
            fila
            for fila in self.tablas["lista_materiales.csv"]
            if fila["producto_id"] == producto
        ]
        if not bom or len({fila["material_id"] for fila in bom}) != len(bom):
            raise ValueError("BOM inexistente o material duplicado")
        resultado = []
        for componente in bom:
            material_id = componente["material_id"]
            if (
                material_id not in inventario
                or componente["unidad"] != inventario[material_id]["unidad"]
            ):
                raise ValueError(f"Material o unidad incompatible: {material_id}")
            material = inventario[material_id]
            requerido = (
                _decimal(componente["cantidad_por_unidad"], "cantidad_por_unidad")
                * cantidad
            )
            disponible = _decimal(material["existencia"], "existencia")
            minimo = _decimal(material["stock_minimo"], "stock_minimo")
            remanente = disponible - requerido
            resultado.append(
                {
                    "material_id": material_id,
                    "requerido": requerido,
                    "disponible": disponible,
                    "suficiente": disponible >= requerido,
                    "remanente": remanente,
                    "bajo_minimo": disponible < minimo or remanente < minimo,
                }
            )
        return resultado

    def crear_orden(
        self, orden_id: str, pedido_id: str | None, producto: str, cantidad: int
    ) -> dict:
        """Crea una orden única en estado ``creada`` y devuelve su registro.

        Si se proporciona ``pedido_id``, el pedido P2 debe estar pendiente y
        coincidir en producto y cantidad. ``None`` representa producción a
        inventario. La operación valida la BOM, pero no retira materiales.
        """
        self._leer_todo()
        if not orden_id or any(
            fila["orden_id"] == orden_id for fila in self.tablas["ordenes.csv"]
        ):
            raise ValueError("Orden vacía o duplicada")
        if pedido_id:
            pedido = self.pedidos.buscar_pedido(pedido_id)
            if pedido is None or pedido.producto != producto or pedido.cantidad != cantidad:
                raise ValueError("El pedido no existe o producto/cantidad no coinciden")
            if pedido.situacion != "pendiente":
                raise ValueError("El pedido debe seguir pendiente")
        self._disponibilidad(producto, cantidad)
        orden = {
            "orden_id": orden_id,
            "pedido_id": pedido_id or "",
            "producto_id": producto,
            "cantidad": str(cantidad),
            "estado": "creada",
        }
        self.tablas["ordenes.csv"].append(orden)
        self._guardar({"ordenes.csv": self.tablas["ordenes.csv"]})
        return orden.copy()

    def validar_orden(self, orden_id: str) -> str:
        """Pasa una orden creada a ``validada`` o ``espera_material``.

        Puede repetirse cuando la orden estaba en espera. Devuelve el estado
        guardado; todavía no modifica el inventario.
        """
        self._leer_todo()
        orden = self._orden(orden_id)
        if orden["estado"] not in ("creada", "espera_material"):
            raise TransicionOrdenError("Solo se valida una orden creada o en espera")
        disponible = self._disponibilidad(
            orden["producto_id"], int(orden["cantidad"])
        )
        orden["estado"] = (
            "validada"
            if all(material["suficiente"] for material in disponible)
            else "espera_material"
        )
        self._guardar({"ordenes.csv": self.tablas["ordenes.csv"]})
        return orden["estado"]

    def liberar_orden(self, orden_id: str) -> list[dict]:
        """Revalida existencias, retira el lote y devuelve sus materiales.

        Guarda juntos inventario, movimientos y orden mediante el diario P3.
        Una falta de material lanza ``MaterialInsuficienteError`` antes del
        retiro; una orden no validada lanza ``TransicionOrdenError``.
        """
        self._leer_todo()
        orden = self._orden(orden_id)
        if orden["estado"] != "validada":
            raise TransicionOrdenError("La orden debe estar validada")
        materiales = self._disponibilidad(
            orden["producto_id"], int(orden["cantidad"])
        )
        faltantes = [
            material["material_id"]
            for material in materiales
            if not material["suficiente"]
        ]
        if faltantes:
            raise MaterialInsuficienteError("Faltan: " + ", ".join(faltantes))
        inventario = {
            fila["material_id"]: fila for fila in self.tablas["inventario.csv"]
        }
        for material in materiales:
            inventario[material["material_id"]]["existencia"] = _numero(
                material["remanente"]
            )
            self.tablas["movimientos.csv"].append(
                {
                    "orden_id": orden_id,
                    "material_id": material["material_id"],
                    "cantidad": _numero(material["requerido"]),
                    "tipo": "retiro",
                }
            )
        orden["estado"] = "liberada"
        self._guardar(
            {
                nombre: self.tablas[nombre]
                for nombre in ("inventario.csv", "movimientos.csv", "ordenes.csv")
            }
        )
        return materiales

    def procesar_unidad(
        self,
        orden_id: str,
        unidad: int,
        estacion_id: str,
        aprobado: bool = True,
        observaciones: str = "",
    ) -> None:
        """Registra el paso de una unidad por su siguiente estación.

        ``unidad`` comienza en 1. Solo se permite rechazar en una estación
        marcada como inspección y con observaciones. El rechazo no cuenta
        como estación aprobada: retiene la orden hasta llamar ``retrabajar``
        y repetir esa misma estación.
        """
        self._leer_todo()
        orden = self._orden(orden_id)
        if orden["estado"] not in ("liberada", "en_produccion", "retrabajo"):
            raise TransicionOrdenError("La orden no puede procesar unidades ahora")
        if (
            isinstance(unidad, bool)
            or not isinstance(unidad, int)
            or not 1 <= unidad <= int(orden["cantidad"])
        ):
            raise ValueError("Unidad fuera del lote")
        estaciones = sorted(
            self.tablas["estaciones.csv"], key=lambda fila: int(fila["secuencia"])
        )
        registro_estacion = next(
            (fila for fila in estaciones if fila["estacion_id"] == estacion_id),
            None,
        )
        if registro_estacion is None:
            raise KeyError(estacion_id)
        aprobadas = [
            fila
            for fila in self.tablas["avances.csv"]
            if fila["orden_id"] == orden_id
            and fila["unidad"] == str(unidad)
            and fila["resultado"] == "aprobado"
        ]
        siguiente = len(aprobadas) + 1
        if int(registro_estacion["secuencia"]) != siguiente:
            estacion_requerida = (
                estaciones[siguiente - 1]["estacion_id"]
                if siguiente <= len(estaciones)
                else "ninguna"
            )
            raise TransicionOrdenError(
                f"La unidad {unidad} requiere estación {estacion_requerida}"
            )
        if not aprobado and registro_estacion["requiere_inspeccion"].lower() != "si":
            raise ValueError("El rechazo de calidad solo se registra en estaciones de inspección")
        if not aprobado and not observaciones.strip():
            raise ValueError("El rechazo requiere observaciones")
        self.tablas["avances.csv"].append(
            {
                "orden_id": orden_id,
                "unidad": str(unidad),
                "estacion_id": estacion_id,
                "resultado": "aprobado" if aprobado else "rechazado",
                "observaciones": observaciones.strip(),
            }
        )
        orden["estado"] = "en_produccion" if aprobado else "retenida_calidad"
        self._guardar(
            {
                "avances.csv": self.tablas["avances.csv"],
                "ordenes.csv": self.tablas["ordenes.csv"],
            }
        )

    def retrabajar(self, orden_id: str) -> None:
        """Habilita repetir la inspección que retuvo la orden por calidad."""
        self._leer_todo()
        orden = self._orden(orden_id)
        if orden["estado"] != "retenida_calidad":
            raise TransicionOrdenError("Solo una orden retenida puede pasar a retrabajo")
        orden["estado"] = "retrabajo"
        self._guardar({"ordenes.csv": self.tablas["ordenes.csv"]})

    def avance(self, orden_id: str) -> dict:
        """Devuelve estado, tamaño del lote y unidades aprobadas en la última estación."""
        self._leer_todo()
        orden = self._orden(orden_id)
        estacion_final = max(
            self.tablas["estaciones.csv"], key=lambda fila: int(fila["secuencia"])
        )["estacion_id"]
        completas = {
            fila["unidad"]
            for fila in self.tablas["avances.csv"]
            if fila["orden_id"] == orden_id
            and fila["estacion_id"] == estacion_final
            and fila["resultado"] == "aprobado"
        }
        return {
            "orden_id": orden_id,
            "estado": orden["estado"],
            "cantidad": int(orden["cantidad"]),
            "aprobadas_empacadas": len(completas),
        }

    def terminar_orden(self, orden_id: str) -> None:
        """Termina la orden cuando cada unidad aprobó la última estación."""
        progreso = self.avance(orden_id)
        orden = self._orden(orden_id)
        if (
            orden["estado"] != "en_produccion"
            or progreso["aprobadas_empacadas"] != progreso["cantidad"]
        ):
            raise TransicionOrdenError("Faltan unidades aprobadas y empacadas")
        orden["estado"] = "terminada"
        self._guardar({"ordenes.csv": self.tablas["ordenes.csv"]})

    def cancelar_orden(self, orden_id: str) -> None:
        """Cancela una orden antes de retirar materiales del inventario."""
        self._leer_todo()
        orden = self._orden(orden_id)
        if orden["estado"] not in ("creada", "validada", "espera_material"):
            raise TransicionOrdenError("No se cancela después del retiro de material")
        orden["estado"] = "cancelada"
        self._guardar({"ordenes.csv": self.tablas["ordenes.csv"]})

    def despachar(self, orden_id: str, ruta_id: str) -> None:
        """Delega a P2 la asignación de ruta y el paso a ``en_transito``.

        Requiere una orden terminada y vinculada a pedido. Las dos escrituras
        P2 no forman una transacción conjunta con los CSV de producción.
        """
        self._leer_todo()
        orden = self._orden(orden_id)
        if orden["estado"] != "terminada" or not orden["pedido_id"]:
            raise TransicionOrdenError(
                "Solo una orden terminada y vinculada puede habilitar despacho"
            )
        self.pedidos.asignar_ruta(orden["pedido_id"], ruta_id)
        self.pedidos.cambiar_estado(orden["pedido_id"], "en_transito")

    def capacidad(self, cantidad: int, turno_min: int = 450) -> dict:
        """Estima cuello, takt y duración ideal usando tiempos estándar.

        ``turno_min`` es el tiempo disponible supuesto, 450 min por defecto.
        La primera unidad suma los tiempos de todas las estaciones; cada
        unidad adicional agrega el mayor tiempo de estación. El lote ideal
        presupone estaciones solapadas y no incluye paros ni retrabajo.
        """
        self._leer_todo()
        if cantidad <= 0 or turno_min <= 0:
            raise ValueError("Cantidad y turno deben ser positivos")
        estaciones = sorted(
            self.tablas["estaciones.csv"], key=lambda fila: int(fila["secuencia"])
        )
        tiempos = [
            _decimal(fila["tiempo_estandar_min"], "tiempo_estandar_min")
            for fila in estaciones
        ]
        if any(t == 0 for t in tiempos):
            raise ValueError("Los tiempos deben ser positivos")
        ciclo = max(tiempos)
        primera_unidad = sum(tiempos)
        return {
            "primera_unidad_min": primera_unidad,
            "lote_min": primera_unidad + (cantidad - 1) * ciclo,
            "cuello_min": ciclo,
            "cuellos": [
                fila["estacion_id"]
                for fila, tiempo in zip(estaciones, tiempos)
                if tiempo == ciclo
            ],
            "takt_min": Decimal(turno_min) / cantidad,
            "inspecciones": [
                fila["estacion_id"]
                for fila in estaciones
                if fila["requiere_inspeccion"].lower() == "si"
            ],
        }
