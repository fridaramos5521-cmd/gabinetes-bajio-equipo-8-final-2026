# API de `fabrica.Fabrica`

## Preparación

```python
from fabrica import Fabrica
sistema = Fabrica("datos")
```

La carpeta debe contener los CSV de [DATOS_CSV.md](DATOS_CSV.md). Esta instancia se usa para **consultas**. Para cambiar datos sin alterar el caso, usa una copia de `datos/`; `python -m fabrica demo` ya lo hace.

## Consultas

| Método | Entrada | Retorno |
| --- | --- | --- |
| `disponibilidad(producto, cantidad)` | Producto en BOM; entero positivo. | Lista por material con `requerido`, `disponible`, `suficiente`, `remanente` y `bajo_minimo`. No descuenta. |
| `capacidad(cantidad, turno_min=450)` | Cantidad y turno positivos. | Primera unidad, lote ideal, cuello, takt e inspecciones basados en `estaciones.csv`. |
| `avance(orden_id)` | Orden existente. | Estado, cantidad y número de unidades aprobadas en EST-06. |

`bajo_minimo` es una alerta; `suficiente` decide si puede retirarse el material. Las cantidades se calculan con `Decimal` para conservar, por ejemplo, `0.5 L × 20 = 10 L`.

## Cambios de orden e inventario

| Método | Precondición | Efecto |
| --- | --- | --- |
| `crear_orden(orden_id, pedido_id, producto, cantidad)` | ID único, BOM válida; si hay pedido debe existir, seguir pendiente y coincidir en producto y cantidad. | Guarda `creada` y devuelve copia del registro. `pedido_id=None` permite producir a inventario. |
| `validar_orden(orden_id)` | `creada` o `espera_material`. | Devuelve `validada` o `espera_material` según suficiencia. |
| `liberar_orden(orden_id)` | `validada` y materiales suficientes al revalidar. | Retira todo el lote, añade movimientos y guarda `liberada`. Devuelve el cálculo de materiales. |
| `cancelar_orden(orden_id)` | Estado anterior al retiro. | Guarda `cancelada`. |

Ejemplo seguro que modifica solo una copia temporal:

```python
from pathlib import Path
from shutil import copy2
from tempfile import TemporaryDirectory

with TemporaryDirectory() as temporal:
    for archivo in Path("datos").glob("*.csv"):
        copy2(archivo, Path(temporal) / archivo.name)
    copia = Fabrica(temporal)
    copia.crear_orden("OP-0101", "PED-0101", "GAB-400", 20)
    if copia.validar_orden("OP-0101") == "validada":
        copia.liberar_orden("OP-0101")
```

`MaterialInsuficienteError` indica un faltante detectado al revalidar. `TransicionOrdenError` indica estado no autorizado. Datos mal formados producen `ValueError`; orden o estación inexistente pueden producir `KeyError`.

## Avance, calidad y despacho

| Método | Condición | Efecto |
| --- | --- | --- |
| `procesar_unidad(orden_id, unidad, estacion_id, aprobado=True, observaciones="")` | Orden procesable, unidad en el lote y estación siguiente. | Añade avance. Rechazo solo en estación de inspección, con observación; retiene orden. |
| `retrabajar(orden_id)` | `retenida_calidad`. | Pasa a `retrabajo`; se repite la inspección pendiente. |
| `terminar_orden(orden_id)` | Todas las unidades aprobaron EST-06. | Guarda `terminada`. |
| `despachar(orden_id, ruta_id)` | Orden terminada y vinculada a pedido. | P2 asigna ruta compatible y cambia pedido a `en_transito`. |

Un rechazo no cuenta como etapa aprobada. `despachar` puede propagar errores P2 de referencia, ruta o transición.

## Consola

```powershell
python -m fabrica verificar
python -m fabrica demo
python -m fabrica verificar --datos C:\ruta\a\una\copia\de\datos
```

`verificar` solo consulta. `demo` modifica una copia temporal de los CSV indicados en `--datos` y la elimina al terminar.
