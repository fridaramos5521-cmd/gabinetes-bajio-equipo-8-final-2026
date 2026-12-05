"""Define la entidad Cliente y su conversión entre objetos y registros CSV."""


class Cliente:
    """Representa a un cliente registrado en el sistema Rutas del Bajío.

    Attributes:
        clave (str): Identificador único del cliente.
        nombre (str): Nombre de la persona o empresa.
        ciudad (str): Ciudad asociada al cliente.
        telefono (str): Número de contacto del cliente.
    """

    clave: str
    nombre: str
    ciudad: str
    telefono: str

    def __init__(
        self,
        clave: str,
        nombre: str,
        ciudad: str,
        telefono: str
    ) -> None:
        """Inicializa una nueva instancia de Cliente.

        Args:
            clave (str): Identificador único del cliente.
            nombre (str): Nombre de la persona o empresa.
            ciudad (str): Ciudad asociada al cliente.
            telefono (str): Número de contacto del cliente.
        """
        self.clave = clave
        self.nombre = nombre
        self.ciudad = ciudad
        self.telefono = telefono

    def to_dict(self) -> dict[str, str]:
        """Convierte los atributos del cliente en un diccionario.

        Returns:
            dict[str, str]: Datos del cliente con las claves del CSV.
        """
        return {
            "clave": self.clave,
            "nombre": self.nombre,
            "ciudad": self.ciudad,
            "telefono": self.telefono
        }

    @classmethod
    def from_dict(cls, data: dict[str, str]) -> "Cliente":
        """Construye un cliente a partir de un registro de diccionario.

        Args:
            data (dict[str, str]): Registro con los campos del cliente.

        Returns:
            Cliente: Nueva instancia construida con los datos recibidos.

        Raises:
            KeyError: Si falta alguna columna obligatoria.
        """
        return cls(
            clave=data["clave"],
            nombre=data["nombre"],
            ciudad=data["ciudad"],
            telefono=data["telefono"]
        )

    def __str__(self) -> str:
        """Devuelve una representación legible del cliente.

        Returns:
            str: Nombre y clave del cliente.
        """
        return f"{self.nombre} ({self.clave})"
