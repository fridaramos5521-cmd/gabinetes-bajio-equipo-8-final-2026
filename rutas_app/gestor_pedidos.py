"""Administra pedidos, sus relaciones y su persistencia en archivos CSV."""

import csv
import os
import tempfile
from pathlib import Path

from .cliente import Cliente
from .excepciones import (
    PersistenciaError,
    ReferenciaInvalidaError,
    TransicionInvalidaError,
)
from .ruta import Ruta
from .pedido import Pedido
from .gestor_clientes import GestorClientes
from .gestor_rutas import GestorRutas


class GestorPedidos:
    """Administra pedidos y sus relaciones con clientes y rutas.

    Attributes:
        CAMPOS_CSV (list[str]): Columnas requeridas en el archivo de pedidos.
        gestor_clientes (GestorClientes): Gestor para consultar clientes.
        gestor_rutas (GestorRutas): Gestor para consultar rutas.
        ruta_archivo (Path): Ubicación del archivo principal de pedidos.
        pedidos (list[Pedido]): Pedidos cargados en memoria.
    """

    CAMPOS_CSV: list[str] = [
        "folio",
        "cliente",
        "producto",
        "cantidad",
        "origen",
        "destino",
        "fecha",
        "situacion",
        "ruta",
    ]
    gestor_clientes: GestorClientes
    gestor_rutas: GestorRutas
    ruta_archivo: Path
    pedidos: list[Pedido]

    def __init__(
        self,
        gestor_clientes: GestorClientes,
        gestor_rutas: GestorRutas,
        ruta_archivo: str | Path | None = None,
    ) -> None:
        """Inicializa el gestor y carga los pedidos guardados.

        Args:
            gestor_clientes (GestorClientes): Gestor que proporciona el
            catálogo
                de clientes.
            gestor_rutas (GestorRutas): Gestor que proporciona el catálogo de
            rutas.
            ruta_archivo (str | Path | None): Ubicación del CSV de pedidos. Si
                es None, se utiliza datos/pedidos.csv dentro del proyecto.

        Raises:
            ValueError: Si los registros guardados tienen estructura o
            relaciones
                inválidas.
            OSError: Si ocurre un error al leer el archivo.
        """

        if ruta_archivo is None:
            ruta_archivo = (
                Path(__file__).resolve().parent.parent
                / "datos"
                / "pedidos.csv"
            )

        self.gestor_clientes = gestor_clientes
        self.gestor_rutas = gestor_rutas
        self.ruta_archivo = Path(ruta_archivo)
        self.pedidos: list[Pedido] = []

        self.cargar()

    @staticmethod
    def _normalizar_ciudad(ciudad: str) -> str:
        """Normaliza una ciudad para comparar sus nombres.

        Args:
            ciudad (str): Nombre de la ciudad que se va a normalizar.

        Returns:
            str: Texto sin espacios redundantes y convertido a minúsculas
                mediante casefold().
        """
        return " ".join(ciudad.split()).casefold()

    def _validar_relaciones(
        self, pedido: Pedido
    ) -> tuple[Cliente, Ruta | None]:
        """Comprueba las referencias del pedido con los gestores de clientes y
            rutas.

        Args:
            pedido (Pedido): Pedido cuyas relaciones se deben verificar.

        Returns:
            tuple[Cliente, Ruta | None]: Objetos canónicos de cliente y ruta.

        Raises:
            ValueError: Si el cliente o la ruta no existen, si la ruta no
            coincide
                con el recorrido del pedido o si falta una ruta obligatoria.
        """

        if not isinstance(pedido.cliente, Cliente):
            raise ValueError("El pedido no tiene un cliente válido.")

        cliente = self.gestor_clientes.buscar_cliente(
            pedido.cliente.clave
        )

        if cliente is None:
            raise ValueError(
                f"No existe el cliente '{pedido.cliente.clave}'."
            )

        ruta = None

        if pedido.ruta is not None:
            if not isinstance(pedido.ruta, Ruta):
                raise ValueError("El pedido tiene una ruta no válida.")

            ruta = self.gestor_rutas.buscar_ruta(
                pedido.ruta.clave
            )

            if ruta is None:
                raise ValueError(
                    f"No existe la ruta '{pedido.ruta.clave}'."
                )

            origen_pedido = self._normalizar_ciudad(pedido.origen)
            destino_pedido = self._normalizar_ciudad(pedido.destino)
            origen_ruta = self._normalizar_ciudad(ruta.origen)
            destino_ruta = self._normalizar_ciudad(ruta.destino)

            if (
                origen_pedido != origen_ruta
                or destino_pedido != destino_ruta
            ):
                raise ValueError(
                    "La ruta no coincide con el origen y destino "
                    "del pedido."
                )

        if pedido.situacion in {"en_transito", "entregado"}:
            if ruta is None:
                raise ValueError(
                    "Un pedido en tránsito o entregado debe tener "
                    "una ruta asignada."
                )

        return cliente, ruta

    def cargar(self) -> None:
        """Carga los pedidos y reconstruye sus relaciones con los catálogos.

        Primero obtiene los clientes y las rutas disponibles. Después valida
        cada fila y sustituye la lista en memoria únicamente cuando todos los
        registros son correctos.

        Raises:
            ValueError: Si el encabezado, una fila o un folio no cumple
                las reglas del sistema.
            EstadoInvalidoError: Si un pedido contiene un estado no permitido.
            ReferenciaInvalidaError: Si no existe el cliente o la ruta
                indicada.
            OSError: Si ocurre un error de lectura.
        """

        if not self.ruta_archivo.exists():
            self.pedidos = []
            return

        clientes = {
            cliente.clave: cliente
            for cliente in self.gestor_clientes.listar_clientes()
        }

        rutas = {
            ruta.clave: ruta
            for ruta in self.gestor_rutas.listar_rutas()
        }

        pedidos_cargados = []
        folios = set()

        with self.ruta_archivo.open(
            "r", encoding="utf-8", newline=""
        ) as archivo:
            lector = csv.DictReader(archivo)

            if lector.fieldnames != self.CAMPOS_CSV:
                raise ValueError(
                    "El encabezado del CSV de pedidos no es válido."
                )

            for numero_linea, fila in enumerate(lector, start=2):
                if None in fila or any(
                    valor is None for valor in fila.values()
                ):
                    raise ValueError(
                        f"Fila incompleta o incorrecta: {numero_linea}."
                    )

                pedido = Pedido.from_dict(fila, clientes, rutas)

                if pedido.folio in folios:
                    raise ValueError(
                        f"Folio duplicado: {pedido.folio}."
                    )

                cliente, ruta = self._validar_relaciones(pedido)
                pedido.cliente = cliente
                pedido.ruta = ruta

                folios.add(pedido.folio)
                pedidos_cargados.append(pedido)

        # Solo reemplazamos la lista si todas las filas son válidas.
        self.pedidos = pedidos_cargados

    def guardar(self) -> None:
        """Guarda los pedidos mediante un archivo temporal.

        Escribe el contenido completo en un archivo temporal de la misma
        carpeta,
        lo sincroniza y después sustituye el archivo principal con
        os.replace().

        Raises:
            PersistenciaError: Si falla la escritura o la sustitución del
            archivo.
                El CSV principal no se publica parcialmente.
        """

        archivo_temporal = None

        try:
            # Crear la carpeta dentro del manejo de errores.
            self.ruta_archivo.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            # Escribir primero en un temporal dentro de la misma carpeta.
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="",
                dir=self.ruta_archivo.parent,
                suffix=".tmp",
                delete=False,
            ) as archivo:
                archivo_temporal = Path(archivo.name)

                escritor = csv.DictWriter(
                    archivo,
                    fieldnames=self.CAMPOS_CSV,
                )
                escritor.writeheader()

                for pedido in self.pedidos:
                    escritor.writerow(pedido.to_dict())

                archivo.flush()
                os.fsync(archivo.fileno())

            # Publicar el archivo completo solo cuando terminó la escritura.
            os.replace(archivo_temporal, self.ruta_archivo)
            archivo_temporal = None

        except Exception as error:
            # Limpiar el temporal sin ocultar el error original.
            if (
                archivo_temporal is not None
                and archivo_temporal.exists()
            ):
                try:
                    archivo_temporal.unlink()
                except OSError:
                    pass

            raise PersistenciaError(
                "No fue posible guardar los pedidos. "
                "El CSV principal no se reemplazó correctamente."
            ) from error

    def listar_pedidos(self) -> list[Pedido]:
        """Devuelve una copia de la lista de pedidos.

        Returns:
            list[Pedido]: Pedidos registrados en el gestor.
        """
        return self.pedidos.copy()

    def buscar_pedido(self, folio: str) -> Pedido | None:
        """Busca un pedido mediante su folio.

        Args:
            folio (str): Identificador del pedido que se desea localizar.

        Returns:
            Pedido | None: Pedido encontrado o None si no existe.
        """

        for pedido in self.pedidos:
            if pedido.folio == folio:
                return pedido

        return None

    def agregar_pedido(self, pedido: Pedido) -> None:
        """Registra un pedido individual que debe iniciar en estado pendiente.

        Args:
            pedido (Pedido): Pedido que se desea incorporar.

        Raises:
            TypeError: Si el objeto recibido no es una instancia de Pedido.
            ValueError: Si el pedido no está pendiente, el folio está duplicado
                o alguna relación no es válida.
            PersistenciaError: Si falla el guardado. El alta se revierte en
            memoria.
        """

        if not isinstance(pedido, Pedido):
            raise TypeError("El elemento debe ser un Pedido.")

        if pedido.situacion != "pendiente":
            raise ValueError(
                "Un pedido nuevo debe comenzar como pendiente."
            )

        if self.buscar_pedido(pedido.folio) is not None:
            raise ValueError(
                f"Ya existe el pedido '{pedido.folio}'."
            )

        cliente, ruta = self._validar_relaciones(pedido)
        pedido.cliente = cliente
        pedido.ruta = ruta

        self.pedidos.append(pedido)

        try:
            self.guardar()
        except Exception:
            self.pedidos.pop()
            raise

    def agregar_pedidos(
        self, pedidos_nuevos: list[Pedido]
    ) -> None:
        """Valida e incorpora varias altas con un solo guardado.

        Args:
            pedidos_nuevos (list[Pedido]): Pedidos que se desean incorporar.

        Raises:
            TypeError: Si no se recibe una lista de pedidos o algún elemento
                no es una instancia de Pedido.
            ValueError: Si hay pedidos en estado distinto de pendiente,
                folios duplicados o relaciones inválidas.
            PersistenciaError: Si falla el guardado. La lista anterior se
            restaura.
        """

        if not isinstance(pedidos_nuevos, list):
            raise TypeError("Se debe proporcionar una lista de pedidos.")

        if not pedidos_nuevos:
            return

        # Registrar los folios existentes para impedir duplicados.
        folios = {
            pedido.folio.strip().upper()
            for pedido in self.pedidos
        }
        pedidos_preparados = []

        # Validar todo el lote antes de modificar la lista del gestor.
        for pedido_nuevo in pedidos_nuevos:
            if not isinstance(pedido_nuevo, Pedido):
                raise TypeError("Cada elemento debe ser un Pedido.")

            if pedido_nuevo.situacion != "pendiente":
                raise ValueError(
                    "Los pedidos nuevos deben estar pendientes."
                )

            folio = pedido_nuevo.folio.strip().upper()

            if folio in folios:
                raise ValueError(
                    f"El pedido '{folio}' ya existe o está duplicado."
                )

            cliente, ruta = self._validar_relaciones(pedido_nuevo)
            pedido_nuevo.cliente = cliente
            pedido_nuevo.ruta = ruta

            pedidos_preparados.append(pedido_nuevo)
            folios.add(folio)

        # Incorporar todos los pedidos y guardar una sola vez.
        pedidos_anteriores = list(self.pedidos)
        self.pedidos.extend(pedidos_preparados)

        try:
            self.guardar()
        except Exception:
            self.pedidos[:] = pedidos_anteriores
            raise

    def actualizar_pedido(
        self,
        folio: str,
        pedido_actualizado: Pedido,
    ) -> None:
        """Actualiza los datos de un pedido sin cambiar su folio ni su estado.

        Args:
            folio (str): Folio del pedido que se actualizará.
            pedido_actualizado (Pedido): Nueva información del pedido.

        Raises:
            TypeError: Si el objeto actualizado no es un Pedido.
            ValueError: Si cambia el folio, se intenta modificar el estado por
                esta operación o las relaciones no son válidas.
            KeyError: Si no existe el pedido solicitado.
            PersistenciaError: Si falla el guardado y se debe restaurar el
            pedido.
        """

        if not isinstance(pedido_actualizado, Pedido):
            raise TypeError("El elemento actualizado debe ser un Pedido.")

        for indice, pedido in enumerate(self.pedidos):
            if pedido.folio == folio:
                if pedido_actualizado.folio != folio:
                    raise ValueError(
                        "El folio debe mantenerse al actualizar."
                    )

                if pedido_actualizado.situacion != pedido.situacion:
                    raise ValueError(
                        "Utiliza cambiar_estado() para modificar "
                        "el estado de un pedido."
                    )

                cliente, ruta = self._validar_relaciones(
                    pedido_actualizado
                )
                pedido_actualizado.cliente = cliente
                pedido_actualizado.ruta = ruta

                self.pedidos[indice] = pedido_actualizado

                try:
                    self.guardar()
                except Exception:
                    self.pedidos[indice] = pedido
                    raise

                return

        raise KeyError(f"No existe el pedido '{folio}'.")

    def eliminar_pedido(self, folio: str) -> None:
        """Elimina un pedido y guarda la lista actualizada.

        Args:
            folio (str): Folio del pedido que se desea eliminar.

        Raises:
            KeyError: Si no existe el pedido solicitado.
            PersistenciaError: Si falla el guardado y se debe restaurar el
            pedido.
        """

        for indice, pedido in enumerate(self.pedidos):
            if pedido.folio == folio:
                self.pedidos.pop(indice)

                try:
                    self.guardar()
                except Exception:
                    self.pedidos.insert(indice, pedido)
                    raise

                return

        raise KeyError(f"No existe el pedido '{folio}'.")

    def asignar_ruta(
        self, folio: str, clave_ruta: str
    ) -> None:
        """Asigna una ruta compatible a un pedido que permanece pendiente.

        Args:
            folio (str): Folio del pedido al que se asignará la ruta.
            clave_ruta (str): Clave de la ruta que se desea asignar.

        Raises:
            KeyError: Si no existe el pedido.
            TransicionInvalidaError: Si el pedido no está pendiente.
            ReferenciaInvalidaError: Si la ruta no existe o no coincide con
                el origen y destino del pedido.
            PersistenciaError: Si falla el guardado; se restaura la ruta
            anterior.
        """

        pedido = self.buscar_pedido(folio)

        if pedido is None:
            raise KeyError(f"No existe el pedido '{folio}'.")

        if pedido.situacion != "pendiente":
            raise TransicionInvalidaError(
                "Solo se puede asignar una ruta a un pedido pendiente."
            )

        ruta = self.gestor_rutas.buscar_ruta(clave_ruta)

        if ruta is None:
            raise ReferenciaInvalidaError(
                f"No existe la ruta '{clave_ruta}'."
            )

        origen_pedido = self._normalizar_ciudad(pedido.origen)
        destino_pedido = self._normalizar_ciudad(pedido.destino)
        origen_ruta = self._normalizar_ciudad(ruta.origen)
        destino_ruta = self._normalizar_ciudad(ruta.destino)

        if (
            origen_pedido != origen_ruta
            or destino_pedido != destino_ruta
        ):
            raise ReferenciaInvalidaError(
                "La ruta no coincide con el origen y destino "
                "del pedido."
            )

        ruta_anterior = pedido.ruta
        pedido.ruta = ruta

        try:
            self.guardar()
        except Exception:
            pedido.ruta = ruta_anterior
            raise

    def cambiar_estado(
        self, folio: str, nuevo_estado: str
    ) -> None:
        """Cambia el estado del pedido y persiste la transición.

        Args:
            folio (str): Folio del pedido que se actualizará.
            nuevo_estado (str): Estado al que se desea cambiar el pedido.

        Raises:
            KeyError: Si no existe el pedido.
            EstadoInvalidoError: Si el estado solicitado no pertenece al
            catálogo.
            TransicionInvalidaError: Si la transición no está permitida.
            ReferenciaInvalidaError: Si falta una referencia requerida.
            PersistenciaError: Si falla el guardado; se restauran el estado y
                las referencias anteriores.
        """

        pedido = self.buscar_pedido(folio)

        if pedido is None:
            raise KeyError(f"No existe el pedido '{folio}'.")

        estado_anterior = pedido.situacion
        cliente_anterior = pedido.cliente
        ruta_anterior = pedido.ruta

        try:
            # Pedido valida que la transición esté permitida.
            pedido.cambiar_estado(nuevo_estado)

            # El gestor valida las relaciones antes de persistir el cambio.
            cliente, ruta = self._validar_relaciones(pedido)
            pedido.cliente = cliente
            pedido.ruta = ruta

            # Se guarda únicamente después de completar las validaciones.
            self.guardar()

        except Exception:
            # Si falla una validación o el guardado, se revierte en memoria.
            pedido._restaurar_estado(estado_anterior)
            pedido.cliente = cliente_anterior
            pedido.ruta = ruta_anterior
            raise

    def cancelar_pedido(self, folio: str) -> None:
        """Cancela un pedido mediante la máquina de estados.

        Args:
            folio (str): Folio del pedido que se desea cancelar.

        Raises:
            KeyError: Si no existe el pedido.
            TransicionInvalidaError: Si el pedido no se encuentra pendiente.
            PersistenciaError: Si falla el guardado del cambio.
        """
        self.cambiar_estado(folio, "cancelado")

    def listar_por_cliente(
        self, clave_cliente: str
    ) -> list[Pedido]:
        """Obtiene los pedidos asociados a un cliente.

        Args:
            clave_cliente (str): Clave del cliente que se desea consultar.

        Returns:
            list[Pedido]: Pedidos cuyo cliente coincide con la clave recibida.
        """

        return [
            pedido
            for pedido in self.pedidos
            if pedido.cliente.clave == clave_cliente
        ]

    def listar_por_transportista(
        self, transportista: str
    ) -> list[Pedido]:
        """Obtiene los pedidos asignados a un transportista.

        Args:
            transportista (str): Nombre del transportista que se desea
            consultar.

        Returns:
            list[Pedido]: Pedidos cuya ruta está asignada al transportista
            indicado.
        """

        transportista_buscado = transportista.strip().casefold()

        return [
            pedido
            for pedido in self.pedidos
            if (
                pedido.ruta is not None
                and pedido.ruta.transportista.strip().casefold()
                == transportista_buscado
            )
        ]
