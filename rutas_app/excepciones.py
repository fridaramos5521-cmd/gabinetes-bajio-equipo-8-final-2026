"""Define excepciones específicas del sistema Rutas del Bajío."""


class EstadoInvalidoError(ValueError):
    """Indica que el estado solicitado no pertenece al catálogo permitido."""


class TransicionInvalidaError(ValueError):
    """Indica que el cambio solicitado no está permitido por la máquina de
        estados.
    """


class ReferenciaInvalidaError(ValueError):
    """Indica que una operación utiliza una referencia inexistente o
        incompatible.
    """


class FilaInvalidaError(ValueError):
    """Representa un error de validación asociado con un campo de una fila.

    Attributes:
        campo (str): Nombre del campo que presenta el error.
        valor_original (object): Valor recibido antes de la validación.
        motivo (str): Explicación del rechazo.
    """

    campo: str
    valor_original: object
    motivo: str

    def __init__(
        self,
        campo: str,
        valor_original: object,
        motivo: str
    ) -> None:
        """Inicializa el error con los datos del campo rechazado.

        Args:
            campo (str): Nombre del campo que presenta el error.
            valor_original (object): Valor original recibido en la fila.
            motivo (str): Explicación del motivo de rechazo.
        """
        self.campo = campo
        self.valor_original = valor_original
        self.motivo = motivo

        super().__init__(motivo)


class ArchivoLoteInvalidoError(ValueError):
    """Indica que el archivo de importación no cumple la estructura CSV
        acordada.
    """


class PersistenciaError(OSError):
    """Indica que no fue posible guardar de forma correcta la información."""


# Nombre alternativo utilizado en el criterio C-16 del Act03.
ArchivoLoteError = ArchivoLoteInvalidoError
