"""Administra rutas y conserva sus datos en un archivo CSV."""

import csv
from pathlib import Path

from .ruta import Ruta


class GestorRutas:
    """Administra las rutas disponibles y su archivo CSV.

    Attributes:
        CAMPOS_CSV (list[str]): Columnas requeridas en el archivo de rutas.
        ruta_archivo (Path): Ubicación del archivo CSV.
        rutas (list[Ruta]): Rutas cargadas en memoria.
    """

    CAMPOS_CSV: list[str] = [
        "clave",
        "origen",
        "destino",
        "distancia",
        "tiempo",
        "transportista"
    ]
    ruta_archivo: Path
    rutas: list[Ruta]

    def __init__(
        self,
        ruta_archivo: str | Path | None = None
    ) -> None:
        """Inicializa el gestor y carga las rutas existentes.

        Args:
            ruta_archivo (str | Path | None): Ubicación del CSV. Si es None,
                se utiliza el archivo datos/rutas.csv del proyecto.

        Raises:
            ValueError: Si el encabezado, las filas o las claves no son
            válidos.
            OSError: Si ocurre un error al acceder al archivo.
        """

        if ruta_archivo is None:
            ruta_archivo = (
                Path(__file__).resolve().parent.parent
                / "datos"
                / "rutas.csv"
            )

        self.ruta_archivo = Path(ruta_archivo)
        self.rutas: list[Ruta] = []

        self.cargar()

    def cargar(self) -> None:
        """Carga las rutas desde el archivo CSV.

        Valida el encabezado, la estructura de las filas y la unicidad de
        las claves antes de actualizar la lista en memoria.

        Raises:
            ValueError: Si el encabezado es incorrecto, hay filas incompletas
                o existen claves duplicadas.
            OSError: Si ocurre un error de lectura.
        """

        if not self.ruta_archivo.exists():
            self.rutas = []
            return

        with self.ruta_archivo.open(
            "r", encoding="utf-8", newline=""
        ) as archivo:
            lector = csv.DictReader(archivo)

            if lector.fieldnames != self.CAMPOS_CSV:
                raise ValueError(
                    "El encabezado del CSV de rutas no es válido."
                )

            rutas_cargadas = []
            claves = set()

            for numero_linea, fila in enumerate(lector, start=2):
                if None in fila or any(
                    valor is None for valor in fila.values()
                ):
                    raise ValueError(
                        f"Fila incompleta o incorrecta: {numero_linea}."
                    )

                ruta = Ruta.from_dict(fila)

                if ruta.clave in claves:
                    raise ValueError(
                        f"Clave de ruta duplicada: {ruta.clave}."
                    )

                claves.add(ruta.clave)
                rutas_cargadas.append(ruta)

        self.rutas = rutas_cargadas

    def guardar(self) -> None:
        """Guarda todas las rutas actuales en el archivo CSV.

        Crea la carpeta contenedora cuando todavía no existe y escribe
        el encabezado junto con los registros actuales.

        Raises:
            OSError: Si no es posible crear la carpeta o escribir el archivo.
        """

        self.ruta_archivo.parent.mkdir(
            parents=True, exist_ok=True
        )

        with self.ruta_archivo.open(
            "w", encoding="utf-8", newline=""
        ) as archivo:
            escritor = csv.DictWriter(
                archivo,
                fieldnames=self.CAMPOS_CSV
            )

            escritor.writeheader()

            for ruta in self.rutas:
                escritor.writerow(ruta.to_dict())

    def listar_rutas(self) -> list[Ruta]:
        """Devuelve una copia de la lista de rutas.

        Returns:
            list[Ruta]: Rutas registradas en el gestor.
        """
        return self.rutas.copy()

    def buscar_ruta(self, clave: str) -> Ruta | None:
        """Busca una ruta mediante su clave.

        Args:
            clave (str): Identificador de la ruta que se desea localizar.

        Returns:
            Ruta | None: Ruta encontrada o None si no existe.
        """

        for ruta in self.rutas:
            if ruta.clave == clave:
                return ruta

        return None

    def agregar_ruta(self, ruta: Ruta) -> None:
        """Registra una ruta nueva y guarda los cambios.

        Args:
            ruta (Ruta): Ruta que se desea incorporar.

        Raises:
            TypeError: Si el objeto recibido no es una instancia de Ruta.
            ValueError: Si ya existe una ruta con la misma clave.
            OSError: Si falla la escritura del CSV. La lista en memoria se
            revierte.
        """

        if not isinstance(ruta, Ruta):
            raise TypeError(
                "El elemento que se agregará debe ser una Ruta."
            )

        if self.buscar_ruta(ruta.clave) is not None:
            raise ValueError(
                f"Ya existe la ruta con clave '{ruta.clave}'."
            )

        self.rutas.append(ruta)

        try:
            self.guardar()
        except Exception:
            self.rutas.pop()
            raise

    def actualizar_ruta(
        self,
        clave: str,
        ruta_actualizada: Ruta
    ) -> None:
        """Actualiza una ruta existente sin modificar su clave.

        Args:
            clave (str): Clave de la ruta que se actualizará.
            ruta_actualizada (Ruta): Nueva información del recorrido.

        Raises:
            TypeError: Si el objeto recibido no es una instancia de Ruta.
            ValueError: Si la clave del objeto actualizado no coincide con la
            recibida.
            KeyError: Si no existe la ruta solicitada.
            OSError: Si falla el guardado. Se restaura la ruta anterior.
        """

        if not isinstance(ruta_actualizada, Ruta):
            raise TypeError(
                "El elemento actualizado debe ser una Ruta."
            )

        if ruta_actualizada.clave != clave:
            raise ValueError(
                "La clave de la ruta debe mantenerse al actualizarla."
            )

        for indice, ruta in enumerate(self.rutas):
            if ruta.clave == clave:
                self.rutas[indice] = ruta_actualizada

                try:
                    self.guardar()
                except Exception:
                    self.rutas[indice] = ruta
                    raise

                return

        raise KeyError(f"No existe la ruta '{clave}'.")

    def eliminar_ruta(self, clave: str) -> None:
        """Elimina una ruta y guarda la lista actualizada.

        Args:
            clave (str): Clave de la ruta que se desea eliminar.

        Raises:
            KeyError: Si no existe la ruta solicitada.
            OSError: Si falla el guardado. Se reinserta la ruta en su posición
            original.
        """

        for indice, ruta in enumerate(self.rutas):
            if ruta.clave == clave:
                eliminada = self.rutas.pop(indice)

                try:
                    self.guardar()
                except Exception:
                    self.rutas.insert(indice, eliminada)
                    raise

                return

        raise KeyError(f"No existe la ruta '{clave}'.")
