"""Normaliza y valida filas de pedidos importadas por lote."""

import re
from collections.abc import Callable, Iterable, Mapping
from datetime import date

from .cliente import Cliente
from .ruta import Ruta
from .gestor_clientes import GestorClientes
from .gestor_rutas import GestorRutas
from .excepciones import FilaInvalidaError


def validar_cantidad(valor: object) -> int:
    """Convierte y valida una cantidad entera positiva.

    Args:
        valor (object): Valor original de la cantidad recibida.

    Returns:
        int: Cantidad convertida a entero.

    Raises:
        FilaInvalidaError: Si el valor está vacío, no es entero o no es
        positivo.
    """
    texto = "" if valor is None else str(valor).strip()

    if not re.fullmatch(r"[0-9]+", texto):
        raise FilaInvalidaError(
            "cantidad",
            valor,
            f"Cantidad inválida: {valor}. Use un entero mayor que 0."
        )

    cantidad = int(texto)

    if cantidad <= 0:
        raise FilaInvalidaError(
            "cantidad",
            valor,
            f"Cantidad inválida: {valor}. Use un entero mayor que 0."
        )

    return cantidad


def validar_folio(valor: object) -> str:
    """Normaliza y valida un folio con el formato PED-0001.

    Args:
        valor (object): Folio original recibido en el lote.

    Returns:
        str: Folio sin espacios extremos y en mayúsculas.

    Raises:
        FilaInvalidaError: Si el folio no cumple el patrón requerido.
    """
    folio = "" if valor is None else str(valor).strip().upper()

    if not re.fullmatch(r"PED-[0-9]{4,}", folio):
        raise FilaInvalidaError(
            "folio",
            valor,
            "Folio inválido. Use el formato PED-0001."
        )

    return folio


def validar_situacion(valor: object) -> str:
    """Valida el estado inicial permitido para una nueva alta.

    Args:
        valor (object): Situación original recibida en el lote.

    Returns:
        str: Estado normalizado pendiente.

    Raises:
        FilaInvalidaError: Si se intenta importar un estado distinto de
        pendiente.
    """
    situacion = (
        "" if valor is None else str(valor)
    ).strip().lower()

    if situacion == "" or situacion == "pendiente":
        return "pendiente"

    raise FilaInvalidaError(
        "situacion",
        valor,
        f"Situación inválida: {valor}. "
        "Para una nueva alta use pendiente o deje el campo vacío."
    )


def validar_producto(valor: object) -> str:
    """Normaliza el texto del producto sin alterar sus signos ni acentos.

    Args:
        valor (object): Descripción original del producto.

    Returns:
        str: Descripción con espacios consecutivos compactados.

    Raises:
        FilaInvalidaError: Si la descripción queda vacía.
    """
    producto = "" if valor is None else str(valor)
    producto = " ".join(producto.split())

    if not producto:
        raise FilaInvalidaError(
            "producto",
            valor,
            "El producto es obligatorio."
        )

    return producto


def _normalizar_ciudad(valor: object) -> str:
    """Normaliza el nombre de una ciudad para realizar comparaciones.

    Args:
        valor (object): Nombre de ciudad recibido.

    Returns:
        str: Nombre sin espacios redundantes y normalizado con casefold().
    """
    return " ".join(str(valor).split()).casefold()


def validar_ciudad(
    valor: object,
    campo: str,
    ciudades_catalogo: Iterable[str]
) -> str:
    """Valida una ciudad y devuelve el nombre canónico del catálogo.

    Args:
        valor (object): Ciudad recibida en la fila.
        campo (str): Nombre del campo, origen o destino.
        ciudades_catalogo (Iterable[str]): Ciudades permitidas por el sistema.

    Returns:
        str: Nombre de la ciudad con la escritura del catálogo.

    Raises:
        FilaInvalidaError: Si el campo está vacío o la ciudad no existe.
    """
    texto = "" if valor is None else str(valor)
    texto = " ".join(texto.split())

    if not texto:
        raise FilaInvalidaError(
            campo,
            valor,
            f"El campo {campo} es obligatorio."
        )

    for ciudad in ciudades_catalogo:
        ciudad_canonica = " ".join(str(ciudad).split())

        if _normalizar_ciudad(texto) == _normalizar_ciudad(
            ciudad_canonica
        ):
            return ciudad_canonica

    raise FilaInvalidaError(
        campo,
        valor,
        f"{campo.capitalize()} inválido: {valor}. "
        "Use una ciudad del catálogo."
    )


def validar_fecha(valor: object) -> str:
    """Valida una fecha real con formato AAAA-MM-DD.

    Args:
        valor (object): Fecha original recibida en el lote.

    Returns:
        str: Fecha válida en formato ISO AAAA-MM-DD.

    Raises:
        FilaInvalidaError: Si el formato o la fecha del calendario son
        inválidos.
    """
    fecha = "" if valor is None else str(valor).strip()

    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fecha):
        raise FilaInvalidaError(
            "fecha",
            valor,
            f"Fecha inválida: {valor}. Use el formato AAAA-MM-DD."
        )

    try:
        date.fromisoformat(fecha)
    except ValueError as error:
        raise FilaInvalidaError(
            "fecha",
            valor,
            f"Fecha inválida: {valor}. Ingrese una fecha real."
        ) from error

    return fecha


def validar_datos(
    fila: Mapping[str, object],
    ciudades_catalogo: Iterable[str]
) -> dict[str, str]:
    """Valida y normaliza el producto, las ciudades y la fecha de una fila.

    Args:
        fila (Mapping[str, object]): Datos originales de un pedido.
        ciudades_catalogo (Iterable[str]): Ciudades permitidas por el sistema.

    Returns:
        dict[str, str]: Campos de producto, origen, destino y fecha
        normalizados.

    Raises:
        FilaInvalidaError: Si algún campo obligatorio no supera la validación.
    """
    ciudades = list(ciudades_catalogo)

    producto = validar_producto(fila.get("producto", ""))
    origen = validar_ciudad(
        fila.get("origen", ""), "origen", ciudades
    )
    destino = validar_ciudad(
        fila.get("destino", ""), "destino", ciudades
    )

    if _normalizar_ciudad(origen) == _normalizar_ciudad(destino):
        raise FilaInvalidaError(
            "destino",
            fila.get("destino", ""),
            "El origen y el destino deben ser diferentes."
        )

    fecha = validar_fecha(fila.get("fecha", ""))

    return {
        "producto": producto,
        "origen": origen,
        "destino": destino,
        "fecha": fecha
    }


def validar_relaciones(
    fila: Mapping[str, object],
    gestor_clientes: GestorClientes,
    gestor_rutas: GestorRutas
) -> tuple[Cliente, Ruta | None]:
    """Comprueba las referencias del pedido con los catálogos de clientes y
        rutas.

    Args:
        fila (Mapping[str, object]): Fila del lote que se desea validar.
        gestor_clientes (GestorClientes): Gestor que permite consultar
        clientes.
        gestor_rutas (GestorRutas): Gestor que permite consultar rutas.

    Returns:
        tuple[Cliente, Ruta | None]: Cliente existente y ruta compatible,
            o None cuando la ruta no fue especificada.

    Raises:
        FilaInvalidaError: Si el cliente o la ruta no existen o si el recorrido
            de la ruta no coincide con el del pedido.
    """
    valor_cliente = fila.get("cliente", "")
    clave_cliente = (
        "" if valor_cliente is None
        else str(valor_cliente).strip().upper()
    )

    if not clave_cliente:
        raise FilaInvalidaError(
            "cliente",
            valor_cliente,
            "El cliente es obligatorio."
        )

    cliente = gestor_clientes.buscar_cliente(clave_cliente)

    if cliente is None:
        raise FilaInvalidaError(
            "cliente",
            valor_cliente,
            f"Cliente inexistente: {clave_cliente}."
        )

    valor_ruta = fila.get("ruta", "")
    clave_ruta = (
        "" if valor_ruta is None
        else str(valor_ruta).strip().upper()
    )

    if not clave_ruta:
        return cliente, None

    ruta = gestor_rutas.buscar_ruta(clave_ruta)

    if ruta is None:
        raise FilaInvalidaError(
            "ruta",
            valor_ruta,
            f"Ruta inexistente: {clave_ruta}."
        )

    if (
        _normalizar_ciudad(fila.get("origen", ""))
        != _normalizar_ciudad(ruta.origen)
        or
        _normalizar_ciudad(fila.get("destino", ""))
        != _normalizar_ciudad(ruta.destino)
    ):
        raise FilaInvalidaError(
            "ruta",
            valor_ruta,
            f"La ruta {clave_ruta} no coincide con "
            "el origen y destino del pedido."
        )

    return cliente, ruta


def _limpiar_campos(
    fila: Mapping[str, object],
    ciudades_catalogo: Iterable[str]
) -> tuple[dict[str, object], list[FilaInvalidaError], bool]:
    """Normaliza los campos de una fila y reúne los errores encontrados.

    Args:
        fila (Mapping[str, object]): Datos originales del pedido.
        ciudades_catalogo (Iterable[str]): Ciudades válidas del sistema.

    Returns:
        tuple[dict[str, object], list[FilaInvalidaError], bool]: Fila limpia,
            lista de errores y marca que indica si el trayecto es válido.
    """
    fila_limpia = dict(fila)
    errores: list[FilaInvalidaError] = []
    ciudades = list(ciudades_catalogo)

    def aplicar(
        campo: str,
        validador: Callable[[object], object],
        valor: object,
    ) -> bool:
        """Aplica un validador a un campo y registra su error si falla.

        Args:
            campo (str): Nombre de la columna que se está procesando.
            validador (Callable[[object], object]): Función que valida y
            normaliza
                el valor recibido.
            valor (object): Valor original de la columna.

        Returns:
            bool: True si la validación termina correctamente; False si se
            captura
                un FilaInvalidaError.
        """
        try:
            fila_limpia[campo] = validador(valor)
            return True
        except FilaInvalidaError as error:
            errores.append(error)
            fila_limpia[campo] = valor
            return False

    aplicar("folio", validar_folio, fila.get("folio", ""))

    # El cliente se normaliza aquí; su existencia se verifica aparte.
    valor_cliente = fila.get("cliente", "")
    clave_cliente = (
        "" if valor_cliente is None
        else str(valor_cliente).strip().upper()
    )
    fila_limpia["cliente"] = clave_cliente

    if not clave_cliente:
        errores.append(
            FilaInvalidaError(
                "cliente",
                valor_cliente,
                "El cliente es obligatorio."
            )
        )

    aplicar(
        "producto", validar_producto, fila.get("producto", "")
    )
    aplicar(
        "cantidad", validar_cantidad, fila.get("cantidad", "")
    )

    origen_valido = aplicar(
        "origen",
        lambda valor: validar_ciudad(valor, "origen", ciudades),
        fila.get("origen", "")
    )
    destino_valido = aplicar(
        "destino",
        lambda valor: validar_ciudad(valor, "destino", ciudades),
        fila.get("destino", "")
    )

    ciudades_distintas = False

    if origen_valido and destino_valido:
        ciudades_distintas = (
            _normalizar_ciudad(fila_limpia["origen"])
            != _normalizar_ciudad(fila_limpia["destino"])
        )

        if not ciudades_distintas:
            errores.append(
                FilaInvalidaError(
                    "destino",
                    fila.get("destino", ""),
                    "El origen y el destino deben ser diferentes."
                )
            )

    aplicar("fecha", validar_fecha, fila.get("fecha", ""))
    aplicar(
        "situacion",
        validar_situacion,
        fila.get("situacion", "")
    )

    # La ruta es opcional. Aquí solamente normalizamos su clave.
    valor_ruta = fila.get("ruta", "")
    fila_limpia["ruta"] = (
        "" if valor_ruta is None
        else str(valor_ruta).strip().upper()
    )

    trayecto_valido = (
        origen_valido and destino_valido and ciudades_distintas
    )

    return fila_limpia, errores, trayecto_valido


def limpiar_fila(
    fila: Mapping[str, object],
    ciudades_catalogo: Iterable[str]
) -> dict[str, object]:
    """Limpia y valida una fila sin modificar la entrada original.

    Args:
        fila (Mapping[str, object]): Datos originales del pedido.
        ciudades_catalogo (Iterable[str]): Ciudades válidas del sistema.

    Returns:
        dict[str, object]: Nueva fila con los campos normalizados.

    Raises:
        FilaInvalidaError: Si se encuentra al menos un campo inválido;
            se propaga el primer error detectado.
    """
    fila_limpia, errores, _ = _limpiar_campos(
        fila, ciudades_catalogo
    )

    if errores:
        raise errores[0]

    return fila_limpia


def limpiar_fila_con_errores(
    fila: Mapping[str, object],
    ciudades_catalogo: Iterable[str],
    gestor_clientes: GestorClientes,
    gestor_rutas: GestorRutas
) -> tuple[dict[str, object], list[FilaInvalidaError]]:
    """Limpia una fila y reúne errores de campos y relaciones.

    Args:
        fila (Mapping[str, object]): Datos originales del pedido.
        ciudades_catalogo (Iterable[str]): Ciudades válidas del sistema.
        gestor_clientes (GestorClientes): Gestor para verificar el cliente.
        gestor_rutas (GestorRutas): Gestor para verificar la ruta.

    Returns:
        tuple[dict[str, object], list[FilaInvalidaError]]: Fila normalizada
            y errores encontrados, sin detener la revisión por el primer fallo.
    """
    fila_limpia, errores, trayecto_valido = _limpiar_campos(
        fila, ciudades_catalogo
    )

    # Validar cliente sin duplicar un error de campo obligatorio.
    clave_cliente = fila_limpia["cliente"]

    if clave_cliente and not any(
        error.campo == "cliente" for error in errores
    ):
        if gestor_clientes.buscar_cliente(clave_cliente) is None:
            errores.append(
                FilaInvalidaError(
                    "cliente",
                    fila.get("cliente", ""),
                    f"Cliente inexistente: {clave_cliente}."
                )
            )

    # La ruta puede estar vacía, pero si se proporciona debe existir.
    clave_ruta = fila_limpia["ruta"]

    if clave_ruta:
        ruta = gestor_rutas.buscar_ruta(clave_ruta)

        if ruta is None:
            errores.append(
                FilaInvalidaError(
                    "ruta",
                    fila.get("ruta", ""),
                    f"Ruta inexistente: {clave_ruta}."
                )
            )
        elif trayecto_valido:
            if (
                _normalizar_ciudad(fila_limpia["origen"])
                != _normalizar_ciudad(ruta.origen)
                or
                _normalizar_ciudad(fila_limpia["destino"])
                != _normalizar_ciudad(ruta.destino)
            ):
                errores.append(
                    FilaInvalidaError(
                        "ruta",
                        fila.get("ruta", ""),
                        f"La ruta {clave_ruta} no coincide con "
                        "el origen y destino del pedido."
                    )
                )

    return fila_limpia, errores
