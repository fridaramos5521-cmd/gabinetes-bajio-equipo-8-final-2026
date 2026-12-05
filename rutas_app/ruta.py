"""Define la entidad Ruta y su conversión entre objetos y registros CSV."""


class Ruta:
    """Representa un recorrido disponible para transportar pedidos.

    Attributes:
        clave (str): Identificador único de la ruta.
        origen (str): Ciudad donde comienza el recorrido.
        destino (str): Ciudad donde termina el recorrido.
        distancia (float): Distancia estimada en kilómetros.
        tiempo (int): Tiempo estimado del recorrido en minutos.
        transportista (str): Nombre del transportista responsable.
    """

    clave: str
    origen: str
    destino: str
    distancia: float
    tiempo: int
    transportista: str

    def __init__(
        self,
        clave: str,
        origen: str,
        destino: str,
        distancia: float,
        tiempo: int,
        transportista: str
    ) -> None:
        """Inicializa una nueva instancia de Ruta.

        Args:
            clave (str): Identificador único de la ruta.
            origen (str): Ciudad donde comienza el recorrido.
            destino (str): Ciudad donde termina el recorrido.
            distancia (float): Distancia estimada en kilómetros.
            tiempo (int): Tiempo estimado del recorrido en minutos.
            transportista (str): Nombre del transportista responsable.
        """
        self.clave = clave
        self.origen = origen
        self.destino = destino
        self.distancia = distancia
        self.tiempo = tiempo
        self.transportista = transportista

    def to_dict(self) -> dict[str, str]:
        """Convierte los atributos de la ruta en un diccionario.

        Returns:
            dict[str, str]: Datos de la ruta preparados para almacenarse en
            CSV.
        """
        return {
            "clave": self.clave,
            "origen": self.origen,
            "destino": self.destino,
            "distancia": str(self.distancia),
            "tiempo": str(self.tiempo),
            "transportista": self.transportista
        }

    @classmethod
    def from_dict(cls, data: dict[str, str]) -> "Ruta":
        """Construye una ruta a partir de un registro de diccionario.

        Args:
            data (dict[str, str]): Registro con los campos de la ruta.

        Returns:
            Ruta: Nueva instancia construida con los datos recibidos.

        Raises:
            KeyError: Si falta una columna obligatoria.
            ValueError: Si la distancia o el tiempo no tienen formato numérico.
        """
        return cls(
            clave=data["clave"],
            origen=data["origen"],
            destino=data["destino"],
            distancia=float(data["distancia"]),
            tiempo=int(data["tiempo"]),
            transportista=data["transportista"]
        )

    def __str__(self) -> str:
        """Devuelve una representación legible del recorrido.

        Returns:
            str: Clave, ciudades, distancia, tiempo y transportista.
        """
        return (
            f"{self.clave}: {self.origen} → {self.destino} "
            f"({self.distancia:g} km, {self.tiempo} min) - "
            f"{self.transportista}"
        )
