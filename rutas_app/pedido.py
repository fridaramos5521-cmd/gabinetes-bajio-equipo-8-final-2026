"""Define la entidad Pedido y las reglas de su máquina de estados."""

from typing import Optional

from .cliente import Cliente
from .ruta import Ruta
from .excepciones import (
    EstadoInvalidoError,
    TransicionInvalidaError,
    ReferenciaInvalidaError,
)


class Pedido:
    """Representa un pedido y controla las transiciones de su ciclo de vida.

    Attributes:
        folio (str): Identificador único del pedido.
        cliente (Cliente): Cliente asociado al pedido.
        producto (str): Descripción de la mercancía solicitada.
        cantidad (int): Cantidad solicitada, expresada como entero positivo.
        origen (str): Ciudad donde comienza el recorrido.
        destino (str): Ciudad donde termina el recorrido.
        fecha (str): Fecha registrada para el pedido.
        situacion (str): Estado actual, consultado mediante una propiedad.
        ruta (Optional[Ruta]): Ruta asignada, cuando existe.
    """

    folio: str
    cliente: Cliente
    producto: str
    cantidad: int
    origen: str
    destino: str
    fecha: str
    _situacion: str
    ruta: Optional[Ruta]

    ESTADOS_VALIDOS: set[str] = {
        "pendiente",
        "en_transito",
        "entregado",
        "cancelado",
    }

    TRANSICIONES_PERMITIDAS: dict[str, set[str]] = {
        "pendiente": {"en_transito", "cancelado"},
        "en_transito": {"entregado"},
        "entregado": set(),
        "cancelado": set(),
    }

    def __init__(
        self,
        folio: str,
        cliente: Cliente,
        producto: str,
        cantidad: int,
        origen: str,
        destino: str,
        fecha: str,
        ruta: Optional[Ruta] = None,
    ) -> None:
        """Inicializa un pedido nuevo en estado pendiente.

        Args:
            folio (str): Identificador único del pedido.
            cliente (Cliente): Cliente asociado al pedido.
            producto (str): Descripción de la mercancía solicitada.
            cantidad (int): Cantidad solicitada; debe ser un entero positivo.
            origen (str): Ciudad donde comienza el recorrido.
            destino (str): Ciudad donde termina el recorrido.
            fecha (str): Fecha registrada para el pedido.
            ruta (Optional[Ruta]): Ruta asignada, si existe; por defecto es
            None.

        Raises:
            ValueError: Si la cantidad no es un entero positivo.
        """

        if (
            isinstance(cantidad, bool)
            or not isinstance(cantidad, int)
            or cantidad <= 0
        ):
            raise ValueError(
                "La cantidad debe ser un entero positivo."
            )

        self.folio = folio
        self.cliente = cliente
        self.producto = producto
        self.cantidad = cantidad
        self.origen = origen
        self.destino = destino
        self.fecha = fecha
        self._situacion = "pendiente"
        self.ruta = ruta

    @property
    def situacion(self) -> str:
        """Devuelve el estado actual del pedido sin permitir asignación
            directa.

        Returns:
            str: Estado actual del pedido.
        """
        return self._situacion

    def cambiar_estado(self, nuevo_estado: str) -> None:
        """Cambia el estado cuando la transición está permitida.

        Args:
            nuevo_estado (str): Estado al que se desea cambiar el pedido.

        Raises:
            EstadoInvalidoError: Si el estado solicitado no pertenece al
            catálogo.
            TransicionInvalidaError: Si el cambio no está permitido.
            ReferenciaInvalidaError: Si se intenta iniciar el tránsito sin
            ruta.
        """

        if (
            not isinstance(nuevo_estado, str)
            or nuevo_estado not in self.ESTADOS_VALIDOS
        ):
            raise EstadoInvalidoError(
                f"El estado '{nuevo_estado}' no es válido."
            )

        destinos_permitidos = self.TRANSICIONES_PERMITIDAS.get(
            self.situacion, set()
        )

        if nuevo_estado not in destinos_permitidos:
            raise TransicionInvalidaError(
                f"No se permite cambiar de '{self.situacion}' "
                f"a '{nuevo_estado}'."
            )

        if nuevo_estado == "en_transito" and self.ruta is None:
            raise ReferenciaInvalidaError(
                "No se puede iniciar el tránsito sin una ruta."
            )

        # El estado cambia únicamente después de todas las validaciones.
        self._situacion = nuevo_estado

    def _restaurar_estado(self, estado: str) -> None:
        """Restaura un estado válido durante la carga o una reversión.

        Args:
            estado (str): Estado que se debe restaurar.

        Raises:
            EstadoInvalidoError: Si el estado no pertenece al catálogo
            permitido.
        """

        if estado not in self.ESTADOS_VALIDOS:
            raise EstadoInvalidoError(
                f"El estado '{estado}' no es válido."
            )

        self._situacion = estado

    def to_dict(self) -> dict[str, str]:
        """Convierte el pedido en un diccionario preparado para CSV.

        Returns:
            dict[str, str]: Datos del pedido. Las relaciones se representan
                mediante las claves del cliente y de la ruta.
        """
        return {
            "folio": self.folio,
            "cliente": self.cliente.clave,
            "producto": self.producto,
            "cantidad": str(self.cantidad),
            "origen": self.origen,
            "destino": self.destino,
            "fecha": self.fecha,
            "situacion": self.situacion,
            "ruta": (
                self.ruta.clave
                if self.ruta is not None
                else ""
            ),
        }

    @classmethod
    def from_dict(
        cls,
        data: dict[str, str],
        clientes: dict[str, Cliente],
        rutas: dict[str, Ruta],
    ) -> "Pedido":
        """Reconstruye un pedido y sus relaciones a partir de un registro CSV.

        Args:
            data (dict[str, str]): Registro con las columnas del pedido.
            clientes (dict[str, Cliente]): Clientes disponibles, indexados por
            clave.
            rutas (dict[str, Ruta]): Rutas disponibles, indexadas por clave.

        Returns:
            Pedido: Pedido reconstruido con referencias a objetos existentes.

        Raises:
            KeyError: Si falta un campo obligatorio.
            ValueError: Si la cantidad no tiene formato entero válido.
            EstadoInvalidoError: Si la situación no pertenece al catálogo.
            ReferenciaInvalidaError: Si el cliente o la ruta no existen.
        """

        clave_cliente = data.get("cliente", "").strip()

        if clave_cliente not in clientes:
            raise ReferenciaInvalidaError(
                f"No existe el cliente '{clave_cliente}'."
            )

        cliente = clientes[clave_cliente]
        clave_ruta = data.get("ruta", "").strip()

        if clave_ruta:
            if clave_ruta not in rutas:
                raise ReferenciaInvalidaError(
                    f"No existe la ruta '{clave_ruta}'."
                )
            ruta = rutas[clave_ruta]
        else:
            ruta = None

        try:
            cantidad = int(data["cantidad"])
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(
                "La cantidad debe ser un entero positivo."
            ) from error

        situacion = data.get("situacion", "").strip().lower()

        if situacion not in cls.ESTADOS_VALIDOS:
            raise EstadoInvalidoError(
                f"El estado '{situacion}' no es válido."
            )

        pedido = cls(
            folio=data["folio"],
            cliente=cliente,
            producto=data["producto"],
            cantidad=cantidad,
            origen=data["origen"],
            destino=data["destino"],
            fecha=data["fecha"],
            ruta=ruta,
        )

        # Al recuperar un pedido existente, conservamos su estado.
        # No representa una transición nueva.
        pedido._restaurar_estado(situacion)

        return pedido

    def __str__(self) -> str:
        """Devuelve una representación legible del pedido.

        Returns:
            str: Resumen del folio, producto, recorrido, cliente, estado y
            ruta.
        """

        ruta_texto = (
            self.ruta.clave
            if self.ruta is not None
            else "Sin ruta asignada"
        )

        return (
            f"Pedido {self.folio}: {self.producto} "
            f"(cantidad: {self.cantidad}) | "
            f"{self.origen} → {self.destino} | "
            f"cliente: {self.cliente.clave} | "
            f"estado: {self.situacion} | "
            f"ruta: {ruta_texto}"
        )
